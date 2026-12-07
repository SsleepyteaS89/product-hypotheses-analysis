# product-hypotheses-analysis

Курсовой анализ: VPN-сервис, подписка, мобильные клиенты Android / iOS / Huawei.
Исходные данные - серверный дамп (~11.4 ГБ) + клиентские и VPN-логи (~60 ГБ после распаковки). Всё крутилось локально в **DuckDB**, запросы и скрипты лежат в `sql/` и `*.py`. Каждая гипотеза разбирается отдельно: формулировка, метод, цифры, вывод, рекомендация. Знаменатели указаны явно, триал и free не смешиваю, PII не вывожу.

**Полный отчёт:** [`REPORT.md`](./REPORT.md)

---

## Основные результаты

**H1, мультиаккаунтинг.** На 66 336 устройствах с `install_id` у **13.4 %** есть больше одного аккаунта; среди них **80.7 %** никто не платил (~10.8 % всех устройств). Но отдельный признак "несколько аккаунтов + был триал + ни одной оплаты" встречается заметно реже: примерно **~0.9 % всех устройств, ~7 % multi (626)**. Огульно считать это триал-фармингом не получится. Если защита нужна, первым делом стоит ограничить триал per-device и добавить app-attestation.

**H2, лимиты бесплатного тарифа.** В клиенте (`[TrafficLimitBloc]`) лимит free подтверждён: **524 288 000 байт = 500 МБ** в день, `max=0.5 GB`, суточный сброс. `trafficLimitReached` был у **305** пользователей (**2 326** событий); `Ad reward granted` у **38** (**1 795**); `TrafficLimitDisabled` у **26**. В базе при этом **нет байтового трафика**, `sub_limit` не выгружен, а `15 ГБ/мес` проверить нечем. На небольшой app-лог-подвыборке (n=64, 258 user-days) суточный трафик в МБ: median ~79, p90 ~367, p95 ~463, p99 ~582, max ~802; ~4 % дней выше 500. Это не репрезентативная оценка "завышено/занижено", а честный частичный результат.

**H3, путь до оплаты.** Тезис "все покупают после триала" не подтверждается. Из **19 284** платящих **32.85 %** платят без триала, **67.15 %** после триала. Медиана ~**3** дня, среднее ~**21.9**; триал 3-дневный, участников **31 654**; конверсия до конца триала **32.65 %**, когда-либо после триала **40.9 %**. Платящие без триала часто оплачивают в день регистрации (медиана 0 дней).

**H4, что происходит перед ошибками.** Разобраны **59 750** сессий, **26.3 М** app-событий, **1.83 М** app-ошибок `[E]`, **8.32 М** VPN `[Error]`. Самые частые проблемы - сетевые: `network exception`, `connect failed…host lookup`, `handshake failed…host lookup`, `timeout`, DNS `app/dns`, `proxy/tun`, `reality` cert-MITM. Больше всего инцидентов на Android, затем Huawei / Windows / macOS, iOS мало. В 30 секундах перед топ-3 чаще, чем обычно в сессии, встречаются `WebSocket*`, `Dio Retry` / `Dio App Request`, `WhitelistCheck`, `VpnDisconnectEventsService`, `ApiDomainProvider`, `CyclicConnectionConfigManager`, `RemoteConfig`. То есть ошибки в основном сопровождаются автоматическими ретраими и переподключениями, а не конкретным действием пользователя. Сообщения нормализованы (id, числа, timestamp, IP, URL, строки); `error_code` в потоке инцидентов нет.

Свободные гипотезы, что показали цифры. Referral-пользователи платят заметно чаще: **581 → 122**, то есть **20.998 %** против **1.045 %** в целом (~20×). По платформам конверсия: **iOS > Huawei > Android** (5.13 / 3.39 / 2.70 %). Среди платёжных шлюзов **Yookassa** лучший (**51.86 %** paid), TipTopPay 5.12 %, Heleket 6.25 %. После `failed`-заказа **35.28 %** пользователей позже платят (**28 080 → 9 907**).

---

## Артефакты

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

**Нормализация ошибок** `message_norm`: lower; удалить timestamps / UUID / IP / URL / `host:port` / quoted strings / hex / числа; `<n>/<uuid>/<ip>/<url>/<str>/<hex>/<ts>`. **Платформы:** `Os.android/ios/windows/macos` + `huawei` (`devices.brand in ('huawei','honor')`, HMS). **Сегменты:** `v_paying_users` / `v_trial_users` / `v_free_users`; paying=`orders status='paid' AND trial='f' AND amount>0`.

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

## Ограничения данных (кратко; полностью - `REPORT.md §4`)

Не всё, что хотелось бы проверить, есть в дампе. Часть выводов приходится оставлять частичными, а часть гипотез формулировать как "нужно собрать ещё данные".

**Чего не хватает по данным.**

- **Байтовый трафик.** В БД нет `bytes_*`; `user_connection_logs` и `proxy_user_connection_logs` фиксируют события подключения, но не объём. Не выгружен `sub_limit`; 15 ГБ/мес по байтам проверить нечем.
- **Не выгружены таблицы.** `sub_limit`, `proxy_nodes`, `dashamail_lists`, `remna_*`.
- **В потоке инцидентов нет.** `error_code`, `session_id`, `device_id`, `action_type`, `plan_type`; отдельных таблиц `incidents` и `actions` тоже нет.

**Что заполнено не полностью.**

- `users.trial_used_at` может быть NULL; `device_identifier` и `devices` частично пустые.
- Huawei отделяется от Android через `brand` (`huawei` / `honor`) или HMS-маркеры, но далеко не везде; ios-сессий в логах мало.
- `trial=t paid` не всегда равно реальной оплате; `pending` / `failed` не всегда финализированы.
- Валюты провайдеров (RUB / KZT / USD) нельзя смешивать без конверсии; TZ в таблицах и логах различаются.

**Что добавить.** Серверная `traffic_usage` с `bytes_up` / `bytes_down`, суточные и месячные агрегаты, `error_code`, `session_id`, `device_id`, `action_type`, `platform=huawei`, `app_version`, `screen`, `network_state`, `dns_server`, `trafficLimitReached`, отдельный `limit_period_start`, `monthly_used_bytes`. Подробности - в `REPORT.md §4`.

---

**Сырые данные исключены из репозитория** (`.gitignore`: `db/`, `data_extracted/`, `work/`, `*.duckdb`, `*.log`, `*.zip`, `*.tar.gz`, `.DS_Store`, `__pycache__/`); объём 11.4 ГБ → ~60 ГБ + PII. Коммит содержит только отчёт, SQL, скрипты и агрегаты без PII.
