# product-hypotheses-analysis

**VPN-сервис · продуктовые гипотезы на основе серверного дампа (~11.4 ГБ) + клиентских/VPN-логов (~60 ГБ).**
Анализ 11 ГБ исходных данных через **DuckDB** + воспроизводимые SQL/Python-скрипты и ИИ-генерация гипотез. Каждая гипотеза проверяется отдельно: **формулировка → метод → цифры → вывод → рекомендация**; знаменатели указаны явно; триал и free не смешиваются; **PII не выводится**.

**Полный отчёт:** [`REPORT.md`](./REPORT.md)

---

## Executive Summary (5 главных инсайтов)

1. **H1 · Мультиаккаунтинг, но не массовый триал-фарминг.** На 66 336 устройствах с `install_id` **13.4 %** имеют **>1 аккаунт**; **80.7 %** multi-account-устройств **без оплаты** (~10.8 % всех); но **multi + триал + ноль оплат** — лишь **~0.9 % всех / ~7 % multi (626)**. Нужен rate-limit триала per-device + app-attestation.

2. **H2 · Free-лимиты: 500 МБ/день подтверждён, 15 ГБ/мес не верифицируемо.** Клиентский `[TrafficLimitBloc]`: **524 288 000 байт = 500 МБ**, `max=0.5 GB`, **суточный сброс**; `trafficLimitReached` **305 user / 2 326**; `Ad reward granted` **38 / 1 795**. Но **в БД нет байтового трафика**, `sub_limit` не выгружен. На app-лог-подвыборке (n=64/258 дней) суточные МБ: **median ~79, p90 ~367, p95 ~463, p99 ~582, max ~802**; ~4 % дней ≥500. Прокси по событиям подключения — отдельно, не в МБ. **Нужна серверная `traffic_usage`.**

3. **H3 · «Все покупают после триала» — опровергнуто.** Платящих **19 284**: **32.85 % без триала**, **67.15 % после**; **median 3.0 / mean ~21.9** дней; trial **31 654** (3 дня); **32.65 %** trial-users конвертируются **до конца триала** (**40.9 %** когда-либо); платящие без триала — медиана **0 дн**. Trial-fee `trial=t` не считается оплатой.

4. **H4 · Топ ошибок = сетевые; перед ними — авто-ретраи.** Сессий **59 750**; событий **26.3 М**; app-`[E]` **1.83 М**; VPN-`[Error]` **8.32 М**. Топ-3: **`network exception` (1 156 012)**, `connect failed…host lookup`, `handshake failed…host lookup`; + `timeout`, DNS `app/dns`, `proxy/tun`, `reality` cert-MITM. **Платформы:** android ≫ huawei ≫ windows > macos ≫ ios. **В окне 30 с до топ-3** значимо чаще (`lift`, `fisher_p`): `WebSocket*`, `Dio Retry` / `Dio App Request`, **`WhitelistCheck` ~11–12**, **`VpnDisconnectEventsService` ~15**, `ApiDomainProvider`, `CyclicConnectionConfigManager`, `RemoteConfig`. `error_message` нормализован (id/числа/timestamp/IP/URL/строки); **`error_code` отсутствует**.

5. **H5+ · Referral, платформа, провайдер, retry.** Referral: **581 → 122 (20.998 %)** vs **1.045 %** baseline (~20×). Конверсия: **iOS > Huawei > Android** (5.13 / 3.39 / 2.70 %). Провайдеры: **Yookassa 51.86 %** vs TipTopPay 5.12 % / Heleket 6.25 %. С `failed`-заказом **35.28 %** позже платят (**28 080 → 9 907**). Free-тариф 500 МБ + `ad-reward`, `trafficLimitReached`.

---

## Структура репозитория

```
REPORT.md                 Полный отчёт (данные, схема + mapping, H1…H5+, ограничения, итог)
results/                  CSV-агрегаты по всем гипотезам (results/*.csv) + деревья
sql/                      Пронумерованные запросы 01_…14_*.sql
build_db.py               Сборка ./analysis.duckdb из CSV-дампа (явные схемы, all_varchar→касты)
extract_recursive.py      Рекурсивная распаковка всех .zip в ./data_extracted/
scan_app.py               Разбор app *.log → events / incidents / sessions + нормализация error_message
scan_vpn.py               Стрим vpn_error_log.txt → топ VPN-ошибок + платформы
h4_window.py              H4: DuckDB SQL + Fisher-тест, окно 30 с до инцидента, huawei-классификация
run_sql.py                Запуск SQL-файла → results/*.csv + консоль
```

**Нормализация ошибок** `message_norm`: lower; удалить timestamps / UUID / IP / URL / `host:port` / quoted strings / hex / **числа**; `<n>/<uuid>/<ip>/<url>/<str>/<hex>/<ts>`. **Платформы:** `Os.android/ios/windows/macos` + `huawei` (`devices.brand in ('huawei','honor')`, HMS); android/ios/huawei выделены. **Сегменты:** `v_paying_users` / `v_trial_users` / `v_free_users`; paying=`orders status='paid' AND trial='f' AND amount>0`.

---

## Воспроизведение

```bash
# 1. сырые данные в ./db/   (в репозиторий НЕ коммитятся)
python3 extract_recursive.py ./db        # + unzip logs.zip …  → ./data_extracted/  (см. шаги REPORT)
python3 build_db.py                      # → ./analysis.duckdb
python3 scan_app.py                      # → work/app_events.csv, work/app_incidents.csv, work/sessions_logs.csv
python3 scan_vpn.py                      # → results/h4_top_vpn_errors.csv
python3 h4_window.py                     # → results/h4_*.csv
python3 run_sql.py sql/01_h1_device_account_distribution.sql h1_device_account_distribution
# … sql/02…14
```

## Ограничения данных (кратко; полностью — `REPORT.md §4`)
Нет байтового трафика в БД · `sub_limit`,`proxy_nodes`,`dashamail_lists`,`remna_*` не выгружены · нет `error_code`,`session_id`,`device_id`,`action_type`,`plan_type` · `users.trial_used_at` NULL/дата · частично пустые `device_identifier`/`devices` · huawei vs android · ios мало · валюты провайдеров (RUB/KZT/USD) · `trial=t` paid vs real-paid · `pending`/`failed` · TZ. Что добавить в логи — в отчёте.

---

**Сырые данные исключены из репозитория** (`.gitignore`: `db/`, `data_extracted/`, `work/`, `*.duckdb`, `*.log`, `*.zip`, `*.tar.gz`, `.DS_Store`, `__pycache__/`) **из-за объёма (11.4 ГБ → ~60 ГБ)** и PII. Коммит содержит только **отчёт, SQL, скрипты и агрегаты без PII**.
