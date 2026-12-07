#!/usr/bin/env python3
"""Build a persistent DuckDB from the CSV dump. Explicit schemas; no PII output."""
import duckdb
from pathlib import Path

DB = "./analysis.duckdb"
DBROOT = "./db"

# table -> (csv filename(s), [columns], has_header, skip_header_regex)
TABLES = {
    "users": ("users.csv", ["id","name","email","password","is_verified","created_at","updated_at","deleted_at","logout_at","trial_used_at","remna_id","remna_short_id","referrer_user_id","referal_balance","role","referral_config_id","dashamail_id","segment_id","ga4_client_id","is_was_guest","beta_tester","appmetrica_device_id","appmetrica_profile_id"]),
    "devices": ("devices.csv", ["id","user_id","device_identifier","device_name","client_type","os","last_seen","in_sub","brand","fcm_push_token","hms_push_token","push_tokens_updated_at"]),
    "sessions": ("sessions.csv", ["id","user_id","device_id","created_at","last_accessed_at","revoked_at","ip_address","user_agent","expired_at"]),
    "orders": ("orders.csv", ["id","user_id","product_id","amount","status","created_at","updated_at","pre_payment","trial","period_id","provider_id"]),
    "transactions": ("transactions.csv", ["id","order_id","amount","payment_link","status","raw_response_payment","created_at","updated_at"]),
    "subscribe": ("subscribe.csv", ["id","user_id","product_id","expired_time","created_at","order_id","disabled_at","next_product_id","pre_payment","pre_payment_notification","next_period_id"]),
    "product": ("product.csv", ["id","name","gradient_color","limit_id","image_url","tap_url","created_at","amount","currency"]),
    "product_periods": ("product_periods.csv", ["id","name","duration_months"]),
    "product_period_discounts": ("product_period_discounts.csv", ["id","product_id","period_id","discount_percent"]),
    "product_trial": ("product_trial.csv", ["id","product_id","amount","currency","duration","enabled","duration_days"]),
    "payment_providers": ("payment_providers.csv", ["id","name","base_currency","description","created_at","provider_type","is_active","category_id","weight","settings","updated_at","redirect_url_template"]),
    "payment_categories": ("payment_categories.csv", ["id","name","short_description","info","image_url","is_active","created_at","index"]),
    "currency_rates": ("currency_rates.csv", ["country_code","currency_code","rate_per_usd","updated_at"]),
    "metric_values": ("metric_values.csv", ["id","metric_name","value","source","status","error_message","started_at","ended_at","created_at"]),
    "task_history": ("task_history.csv", ["id","name","stage_msg","error_msg","created_at"]),
    "nodes": ("nodes.csv", ["id","remna_node_id","location_id","free_pool","auto_select","created_at","ip","category_id"]),
    "proxy_user_connection_logs": ("proxy_user_connection_logs.csv", ["id","user_id","node_id","subscribe_id","created_at"]),
    "adv_view_history": ("adv_view_history.csv", ["id","user_id","created_at"]),
    "device_code": ("device_code.csv", ["id","accepted_at","accepted_by_user_id","used_at","device_id","expires_at","created_at"]),
    "external_accounts": ("external_accounts.csv", ["id","account_id","service_name","user_id","created_at","raw_info"]),
    "referral_code_used": ("referral_code_used.csv", ["id","referal_user_id","referer_user_id","created_at"]),
    "referral_history": ("referral_history.csv", ["id","referrer_id","referal_id","transaction_id","accrual","percentage","created_at"]),
    "referral_config": ("referral_config.csv", ["id","name","percentage"]),
    "user_blocks": ("user_blocks.csv", ["id","user_id","block_start","block_end","block_reason","type"]),
    "locations": ("locations.csv", ["id","name","location","icon_url","country_code","beta"]),
    "mobile_version": ("mobile_version.csv", ["id","version","platform","created_at","global_settings","ru_settings"]),
    "save_location": ("save_location.csv", ["id","user_id","location_id","session_id"]),
    "saved_payment_methods": ("saved_payment_methods.csv", ["id","user_id","payment_method_id","disabled_at","created_at","updated_at","card_info","provider_id"]),
    "advertising_ids": ("advertising_ids.csv", ["id","created_at"]),
}

UCL_COLS = ["id","user_id","node_id","subscribe_id","created_at"]

def main():
    if Path(DB).exists():
        Path(DB).unlink()
    con = duckdb.connect(DB)

    for tbl, (fname, cols) in TABLES.items():
        path = f"{DBROOT}/{fname}"
        if not Path(path).exists():
            print("SKIP missing", path); continue
        n = len(cols)
        names = ", ".join(f"'{c}'" for c in cols)
        # read all as varchar, no header, tolerate ragged rows
        sql = f"""
        CREATE TABLE {tbl} AS
        SELECT * FROM read_csv('{path}', delim=';', header=false, all_varchar=true,
               nullstr=[''], quote='\"', escape='\"', strict_mode=false, columns={{{','.join(f"'c{i}':'VARCHAR'" for i in range(n))}}})
        """
        # simpler: use columns list name mapping after read
        sql = f"""
        CREATE TABLE {tbl} AS
        SELECT * FROM read_csv('{path}', delim=';', header=false, all_varchar=true,
               nullstr=[''], quote='\"', escape='\"', strict_mode=false, filename=false)
        """
        con.execute(sql)
        # rename positionally
        cur_cols = [r[0] for r in con.execute(f"DESCRIBE {tbl}").fetchall()]
        for i, c in enumerate(cols):
            if i < len(cur_cols):
                con.execute(f'ALTER TABLE {tbl} RENAME COLUMN "{cur_cols[i]}" TO {c}')
        # drop extra cols
        cur_cols = [r[0] for r in con.execute(f"DESCRIBE {tbl}").fetchall()]
        for c in cur_cols[n:]:
            con.execute(f'ALTER TABLE {tbl} DROP COLUMN "{c}"')
        # drop a stray header row if present
        con.execute(f"DELETE FROM {tbl} WHERE {cols[0]} = '{cols[0]}'")
        cnt = con.execute(f"SELECT count(*) FROM {tbl}").fetchone()[0]
        print(f"{tbl:28s} {cnt:>10,} rows")

    # unify user_connection_logs from 7 monthly CSVs
    files = sorted(Path(DBROOT).glob("user_connection_logs_*.csv"))
    union = " UNION ALL ".join(
        f"SELECT * FROM read_csv('{f}', delim=';', header=true, all_varchar=true, nullstr=[''], strict_mode=false)"
        for f in files
    )
    con.execute(f"CREATE TABLE user_connection_logs AS {union}")
    cnt = con.execute("SELECT count(*) FROM user_connection_logs").fetchone()[0]
    print(f"{'user_connection_logs':28s} {cnt:>10,} rows  (from {len(files)} files)")

    con.close()

if __name__ == "__main__":
    main()
