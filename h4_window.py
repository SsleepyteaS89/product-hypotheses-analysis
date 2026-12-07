#!/usr/bin/env python3
"""H4 30s-window action analysis, pure DuckDB SQL. Top-3 app [E] errors."""
import duckdb, csv
from scipy.stats import fisher_exact
from pathlib import Path

OUT=Path("./results"); OUT.mkdir(exist_ok=True)
con=duckdb.connect("./analysis.duckdb")
CSV_OPTS="header=true,all_varchar=true,nullstr=[''],strict_mode=false,null_padding=true,ignore_errors=true"

con.execute(f"""CREATE OR REPLACE TABLE events AS
  SELECT user_id, session, platform, ts::timestamp ts, level, tag, message, message_norm
  FROM read_csv('./work/app_events.csv', {CSV_OPTS})""")
con.execute(f"""CREATE OR REPLACE TABLE incidents AS
  SELECT user_id, session, platform, ts::timestamp ts, level, tag, message, message_norm
  FROM read_csv('./work/app_incidents.csv', {CSV_OPTS})""")
con.execute(f"""CREATE OR REPLACE TABLE sessions_logs AS
  SELECT user_id, session, platform, first_ts::timestamp first_ts, last_ts::timestamp last_ts
  FROM read_csv('./work/sessions_logs.csv', {CSV_OPTS})""")
con.execute("""CREATE OR REPLACE TABLE huawei_users AS
  SELECT DISTINCT user_id FROM read_csv('./db/devices.csv', delim=';', header=false, all_varchar=true, nullstr=[''], strict_mode=false,
         columns={'id':'VARCHAR','user_id':'VARCHAR','device_identifier':'VARCHAR','device_name':'VARCHAR','client_type':'VARCHAR','os':'VARCHAR','last_seen':'VARCHAR','in_sub':'VARCHAR','brand':'VARCHAR','fcm_push_token':'VARCHAR','hms_push_token':'VARCHAR','push_tokens_updated_at':'VARCHAR'})
  WHERE lower(brand) IN ('huawei','honor') AND user_id IS NOT NULL AND user_id<>''""")
def reclassify(tbl):
    con.execute(f"""UPDATE {tbl} SET platform='android' WHERE platform='huawei'""")
    con.execute(f"""UPDATE {tbl} SET platform='huawei' WHERE platform='android'
                     AND user_id IN (SELECT user_id FROM huawei_users)""")
reclassify('events'); reclassify('incidents'); reclassify('sessions_logs')

def w(name,header,rows):
    with (OUT/name).open("w",newline="",encoding="utf-8") as fh:
        wr=csv.writer(fh); wr.writerow(header); wr.writerows(rows)
    print("---",name,len(rows),"---")
    for r in rows[:15]: print(r)

n_sessions=con.execute("SELECT count(*) FROM sessions_logs").fetchone()[0]
n_events=con.execute("SELECT count(*) FROM events").fetchone()[0]
n_inc=con.execute("SELECT count(*) FROM incidents").fetchone()[0]
print("sessions",n_sessions,"events",n_events,"incidents",n_inc)

con.execute("""CREATE OR REPLACE TABLE span AS
  SELECT user_id||'|'||session skey, greatest(epoch(last_ts-first_ts),1.0) span FROM sessions_logs""")
total_span=con.execute("SELECT sum(span) FROM span").fetchone()[0] or 1.0

top_app=con.execute("""
  SELECT message_norm, count(*) freq, count(DISTINCT user_id) n_users, count(DISTINCT session) n_sessions
  FROM incidents WHERE message_norm IS NOT NULL AND message_norm<>'' GROUP BY 1 ORDER BY freq DESC LIMIT 25""").fetchall()
w("h4_top_app_errors.csv",["message_norm","freq","n_users","n_sessions"],top_app)

def plat(names,k=3):
    out=[]
    for name in names[:k]:
        for r in con.execute("SELECT platform,count(*) c,count(DISTINCT user_id) u,count(DISTINCT session) s FROM incidents WHERE message_norm=? GROUP BY 1 ORDER BY c DESC",[name]).fetchall():
            out.append((name,)+r)
    return out
w("h4_top3_app_platform.csv",["message_norm","platform","freq","n_users","n_sessions"],plat([r[0] for r in top_app],3))
w("h4_app_incidents_by_platform.csv",["platform","n_incidents"],con.execute("SELECT platform,count(*) FROM incidents GROUP BY 1 ORDER BY 2 DESC").fetchall())
w("h4_sessions_by_platform.csv",["platform","n_sessions"],con.execute("SELECT platform,count(*) FROM sessions_logs GROUP BY 1 ORDER BY 2 DESC").fetchall())

# baseline per-30s per tag (non-error)
base=con.execute("SELECT tag, count(*) c FROM events WHERE level<>'E' GROUP BY tag").fetchall()
base_rate={t:(c*30.0/total_span) for t,c in base}

SECS=30
def window_analysis(topnames,k=3):
    results=[]
    for name in topnames[:k]:
        N=con.execute("SELECT count(*) FROM incidents WHERE message_norm=?",[name]).fetchone()[0]
        win=con.execute(f"""
          WITH inc AS (SELECT user_id,session,ts, row_number() OVER () inc_id
                       FROM incidents WHERE message_norm=?),
          ev  AS (SELECT user_id,session,ts,tag FROM events WHERE level<>'E'),
          hits AS (
            SELECT i.inc_id, e.tag action
            FROM inc i JOIN ev e
              ON e.user_id=i.user_id AND e.session=i.session
             AND e.ts >= i.ts - INTERVAL {SECS} SECOND AND e.ts < i.ts
          )
          SELECT action, count(*) total_occurrences, count(DISTINCT inc_id) windows
          FROM hits GROUP BY action ORDER BY windows DESC LIMIT 12""",[name]).fetchall()
        for action,total_occ,win_windows in win:
            baseline=base_rate.get(action,0.0); a=win_windows; b=max(N-win_windows,0); c=baseline*N; d=max(N-c,0)
            try: _,p=fisher_exact([[a,b],[max(round(c),0),max(round(d),0)]])
            except Exception: p=float('nan')
            lift=round((win_windows/N)/baseline,3) if baseline>0 and N>0 else None
            results.append((name,action,N,win_windows,total_occ,round(100.0*win_windows/max(N,1),3),round(baseline,5),lift,round(float(p),6)))
    return results

wa=window_analysis([r[0] for r in top_app],k=3)
w("h4_top3_app_window_actions.csv",
  ["message_norm","action_tag","n_incidents","windows_with_action","total_occurrences","pct_incidents_with_action","baseline_per_30s","lift","fisher_p"],wa)
print("done")
