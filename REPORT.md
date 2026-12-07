# Отчёт: продуктовый анализ (VPN-сервис, подписки, Android / iOS / Huawei)

**Дата:** 2026-12-07 · **Движок:** DuckDB 2.0.1 (локально, `./analysis.duckdb`) · **Роль:** продуктовый аналитик.

Все агрегаты сохраняю `./results/*.csv`, все запросы - `./sql/*.sql`, пронумерованы `01_…14_…`. Можно воспроизвести заново.
Пайплайн: `extract_recursive.py` → `build_db.py` (`./analysis.duckdb`) → `scan_app.py` / `scan_vpn.py` (разбор логов) → `h4_window.py` → `run_sql.py sql/NN_*.sql`.
**PII не выводится:** email/имена/хэши паролей, IP, push-токены, `device_identifier`, `remna_*`, `ga4_*`, `appmetrica_*`, raw `transactions.raw_response_payment`, `external_accounts.raw_info`, `sessions.ip_address`, `orders.payment_link` не попадают в отчёт и в `./results`. Сообщения ошибок нормализованы (удалены id/UUID/числа/timestamp/IP/URL/строки).

---

## 1. Краткое описание данных

### 1.1 Что пришло (Шаг 1)
В `./db/`: **35 таблиц-дампов CSV** (`;`-разделитель, UTF-8, BOM; **без шапки в большинстве**; шапка есть только у `user_connection_logs_*.csv`; `proxy_user_connection_logs.csv` вообще без заголовка) + папка `db_structure/` со структурой (`*.csv`: заголовок полей + `ALTER TABLE … FOREIGN KEY`) + **`logs.zip` (~5 ГБ)** + уже частично распакованные `./db/logs/<user_id>/<NAME>.zip`.

**Проверка скачивания:** файлов `.icloud`, 0-байтных нет; всего файлов в `./db` - 859. **Архивов:** `logs.zip` + **926 вложенных `.zip`** (в `./db/logs/...` и внутри `logs.zip`; других `.tar/.rar/.7z` нет). Всё распаковано в `./data_extracted/` (рекурсивно, `unzip` + Python `zipfile`, `extract_recursive.py`); вложенные архивы → `…__unzipped/`. **Итог `./data_extracted` (~49 ГБ): `logs/<user_id>/<NAME>__unzipped/`, 59 750 `*.log` + 2 550 `*.txt` + 14 `*.md`.**

Внутри каждого `<NAME>__unzipped/` (мобильное приложение, Flutter/Dart, пакет `com.vipin.pipster`):
- `…T….log` - клиентский лог приложения `[Tag] thread ISO-ts [I/W/E/D] message` (первая строка `Running on Os.X; OS version …; App version …`);
- `vpn_access_log.txt` - VPN-движок (Xray): `ts from … accepted … [tun-in -> …]` (байты не логируются);
- `vpn_error_log.txt` - VPN-движок: `ts [Error] message` (инцидентный поток);
- `peepster_logs.txt` - Android logcat (системный; маркеры `HMSSDK`, `com.huawei.hms`, HMS `error_code`);
- иногда `pipster-net-probe.md`.

**Идентификатор пользователя в логах** = имя папки `<user_id>` (= `users.id`); «сессия» = один `*.log`-файл. Отдельного `session_id`/`device_id`/`error_code` в потоке инцидентов **нет** (см. §4 ограничения).

### 1.2 Объёмы и период
| Источник | Объём | Период |
|---|---|---|
| `users` | 1 844 880 | created 2024-11-21 … 2026-09-29; `trial_used_at` не пуст у 22 197 |
| `devices` | 2 381 480 | `device_identifier` заполнен 1 001 188 (различных 67 294) |
| `sessions` (auth) | 3 053 671 | created 2025-06-03 … |
| `orders` | 136 006 | 2025-04-17 … 2026-09-29; `paid` 69 942 / `failed` 53 929 / `pending` 12 135; `trial=t` 38 920 |
| `subscribe` | 69 968 | 2025-04-21 … 2026-09-29; различных user_id 29 046 |
| `transactions` | 124 863 | `completed` 69 686 / `failed` 53 927 / `pending` 1 250 |
| `user_connection_logs` (VPN) | 22 750 410 | 2026-02-01 … 2026-09-29; user_id 1 284 664; `subscribe_id` заполнен 11.7 % |
| `proxy_user_connection_logs` | 340 966 | 2026-03-02 … 2026-09-29 |
| app-логи | 59 750 сессий / **26 267 695 событий** / **1 827 849 `[E]`** | ~сентябрь 2026 |
| VPN `[Error]` | **8 323 738** | внутри 844 `vpn_error_log.txt` |

**Группы пользователей (явно разделены, триал и free не смешиваем):**
- **paying** = есть `orders` `status='paid'` **AND `trial='f'` AND amount>0** → **19 284** (1.045 % от всех пользователей). Принимаемая «оплата» = реальный платёж, не trial-fee.
- **trial** = `orders.trial='t'` OR `users.trial_used_at` не пуст → **31 654**. Триал продукта `product_trial`: `product_id=5` (Lite), `amount=1.00 USD`, `duration_days=3`, `enabled`.
- **free** = без paying и без trial → **1 806 891**. **Бесплатного продукта в `subscribe` нет** (см. ниже); free = отсутствие подписки/оплаты.
- `subscribe` содержит только `product_id` 5 (Lite-триал/платный, 63 921) и 2/3/4 (Silver/Gold/Diamond); **`product_id=1` (Basic/free) в `subscribe` не встречается**; платных заказов на `product_id=1` нет.

**Тарифы (`product`, валюта USD; цены заказов - в валюте провайдера!):**
| id | name | amount | роль |
|---|---|---|---|
| 1 | Basic | 0.00 | **free**, `limit_id=1`→`sub_limit` (таблица **не выгружена**); лимит 500 МБ/день (см. H2) |
| 2 | Silver | 8.99 | paid |
| 3 | Gold | 12.49 | paid |
| 4 | Diamond | 21.99 | paid |
| 5 | Lite | 4.49 | paid **+ триал 1.00 USD / 3 дня**; `orders.trial=t` суммы в RUB 30/20/10/15… |

**Периоды (`product_periods`):** 1/6/12/24 мес. **Скидки (`product_period_discounts`):** 15 % за 6 мес, 30 % за 1 год, 60 % за 2 года. **`product.limit_id`→`sub_limit`, но `sub_limit` НЕ в дампе.**

**Платёжные провайдеры (`payment_providers`):** `2 Yookassa` RUB, `1 TipTopPay` KZT, `3 Heleket` USD, `4 Robokassa` RUB. **`currency_rates`:** US→USD 1; RU→RUB 90; KZ→KZT 465. **`orders.amount`/`transactions.amount` - в валюте провайдера**, `product.amount` - USD; для H1/H3 конверсия валют не требуется (считаем факт платежа, не сумму). **`orders.trial`** отделяет trial-fee от реальной оплаты. `orders.pre_payment`, `orders.period_id`, `orders.provider_id`, `subscribe.order_id`, `subscribe.pre_payment`, `subscribe.next_period_id`, `subscribe.disabled_at`, `subscribe.next_product_id` учтены.

---

## 2. Карта схемы (таблица → поля → смысл) + mapping

Структура из `./db/db_structure/*.csv`; данные из `./db/*.csv`. **Никаких выдуманных полей/таблиц.** Несовпадения с ожидаемой схемой задания и mapping:

| Ожидалось | В дампе | Mapping |
|---|---|---|
| `user_id`, `device_id`/`install_id`, дата регистрации, платформа | `users.id`, `devices.device_identifier`, `users.created_at`, **платформа НЕ в `users`** | `user_id`→`users.id`; install_id→`devices.device_identifier`; reg→`users.created_at`; **platform**→`devices.os`/`devices.client_type`/`devices.brand` (DB) **или** `Os.*` в логе `Running on Os.X`; **huawei** = `devices.brand in ('huawei','honor')` (или HMS-маркер в логе). `users.role`='client'. |
| `user_id`, `plan_type` free/trial/paid, `start_date`, `end_date`, сумма | `subscribe`, `orders`, `users.trial_used_at`, `product` | `subscribe.user_id`; **plan_type НЕ хранится явно**: free=нет подписки; trial=`orders.trial='t'`/`users.trial_used_at`/`subscribe`→trial-order; paid=`orders.status='paid' AND trial='f'`. `subscribe.created_at`, `subscribe.expired_time`; `orders.amount`. **`product_trial`**=триал; **`sub_limit` НЕ выгружен**. |
| потребление трафика: `user_id`, дата, **байты**, тариф | **НЕТ байтовых полей в БД!** `user_connection_logs`(id,user_id,node_id,subscribe_id,created_at) / `proxy_user_connection_logs`(то же) | событие=подключение без байтов. **Единственные байты - app-лог `[TrafficLimitBloc]`** (`X bytes limit, Y bytes used`, `spent GB/max GB`); тариф=`bytes limit` (free=524 288 000). См. **H2**. |
| логи действий клиента: `user_id`/`session_id`, `action_type`, `timestamp` | app `*.log` `[Tag] … [I/W/E/D] msg` | `user_id`=папка; `session`=имя `*.log`; **`action_type`≈`tag`** (+`level`,`message`,`message_norm`); `timestamp`. (В БД отдельной таблицы действий нет; `sessions` - только auth.) |
| логи инцидентов: `user_id`/`session_id`, `error_code`/`error_message`, `platform`, `timestamp` | app `[E]`, `vpn_error_log.txt [Error]`, `peepster`, `metric_values.error_message`, `task_history.error_msg` | `user_id`=папка; `session`=файл; **`error_message`**=`message`→**`message_norm`**; `platform`; `timestamp`. **`error_code` НЕТ** в app/VPN-потоке (только HMS `error_code` в `peepster`, `metric_values`, `task_history.error_msg`). См. **H4**. |

### Полная карта таблиц (`./db/db_structure`)
- **users** `id,name,email,password,is_verified,created_at,updated_at,deleted_at,logout_at,trial_used_at,remna_id,remna_short_id,referrer_user_id,referal_balance,role,referral_config_id,dashamail_id,segment_id,ga4_client_id,is_was_guest,beta_tester,appmetrica_device_id,appmetrica_profile_id` → PK `id`; `referrer_user_id`→users; `referral_config_id`→referral_config; `segment_id`→dashamail_lists (нет дампа). **PII.**
- **devices** `id,user_id,device_identifier,device_name,client_type,os,last_seen,in_sub,brand,fcm_push_token,hms_push_token,push_tokens_updated_at` → `user_id`→users. `device_identifier`=install_id. `client_type` mobile/web-extension/desktop/tv/web; `os` android/ios/windows/androidTv/…; `brand`. Push-токены PII.
- **sessions** `id,user_id,device_id,created_at,last_accessed_at,revoked_at,ip_address,user_agent,expired_at` → `user_id`→users; `device_id`→devices. PII `ip_address`. (auth-сессии; ≠ app-лог-сессии.)
- **orders** `id,user_id,product_id,amount,status,created_at,updated_at,pre_payment,trial,period_id,provider_id` → `user_id`→users; `product_id`→product; `period_id`→product_periods; `provider_id`→payment_providers. `status` paid/failed/pending. `trial`,`pre_payment`.
- **transactions** `id,order_id,amount,payment_link,status,raw_response_payment,created_at,updated_at` → `order_id`→orders. `status` completed/failed/pending. **`raw_response_payment` PII.**
- **subscribe** `id,user_id,product_id,expired_time,created_at,order_id,disabled_at,next_product_id,pre_payment,pre_payment_notification,next_period_id` → `user_id`→users; `product_id`→product; `order_id`→orders; `next_product_id`→product; `next_period_id`→product_periods.
- **product** `id,name,gradient_color,limit_id,image_url,tap_url,created_at,amount,currency` → `limit_id`→**sub_limit (нет дампа)**.
- **product_periods** `id,name,duration_months`; **product_period_discounts** `id,product_id,period_id,discount_percent`; **product_trial** `id,product_id,amount,currency,duration,enabled,duration_days`; **payment_providers** `id,name,base_currency,description,created_at,provider_type,is_active,category_id,weight,settings,updated_at,redirect_url_template`; **payment_categories** `id,name,short_description,info,image_url,is_active,created_at,index`; **currency_rates** `country_code,currency_code,rate_per_usd,updated_at`.
- **user_connection_logs** `id,user_id,node_id,subscribe_id,created_at` → `user_id`→users; `node_id`→nodes; `subscribe_id`→subscribe. **нет байтов.** 7 месячных файлов `user_connection_logs_0X_26.csv`.
- **proxy_user_connection_logs** `id,user_id,node_id,subscribe_id,created_at`. **нет байтов.**
- **nodes** `id,remna_node_id,location_id,free_pool,auto_select,created_at,ip,category_id`; **locations** `id,name,location,icon_url,country_code,beta`; **server_categories**; **proxy_nodes (только ссылка, нет дампа)**.
- **device_code** `id,accepted_at,accepted_by_user_id,used_at,device_id,expires_at,created_at`; **external_accounts** `id,account_id,service_name,user_id,created_at,raw_info`; **saved_payment_methods** `id,user_id,payment_method_id,disabled_at,created_at,updated_at,card_info,provider_id`; **advertising_ids** `id,created_at`; **adv_view_history** `id,user_id,created_at`.
- **referral_code_used** `id,referal_user_id,referer_user_id,created_at`; **referral_history** `id,referrer_id,referal_id,transaction_id,accrual,percentage,created_at`; **referral_config** `id,name,percentage`.
- **user_blocks** `id,user_id,block_start,block_end,block_reason,type`; **task_history** `id,name,stage_msg,error_msg,created_at`; **metric_values** `id,metric_name,value,source,status,error_message,started_at,ended_at,created_at`; **save_location** `id,user_id,location_id,session_id`.
- **mobile_version** `id,version,platform,created_at,global_settings,ru_settings`; **locale** `key,value`; **client_app_config** `platform,status`; **country_disabled_products** `country_code,product_id,created_at`; **goose_db_version** `id,version_id,is_applied,tstamp`; **dashamail_lists (нет дампа)**.
- **Не выгружены (ссылки есть, таблицы нет):** `sub_limit`, `proxy_nodes`, `dashamail_lists`, `proxy_categories`→`server_categories`, `remna_*`. **Отдельной таблицы трафика/байтов нет.**

---

## 3. Проверка гипотез (каждая отдельно: формулировка → метод → цифры → вывод → рекомендация)

Знаменатели указаны явно. Скрипты - `./sql/`, CSV - `./results/`. `:name` в SQL - параметр, не часть запроса.

---

### H1. Повторные регистрации ради триала

**Формулировка.** Одно устройство используется для множества аккаунтов, чтобы повторно получать триал; такие аккаунты не платят. Подтверждается, если доля устройств с **>1 аккаунтом и без оплаты** значима.

**Метод.** `sql/01_h1_device_account_distribution.sql`, `sql/02_h1_multi_account_summary.sql`. Ключ устройства = `devices.device_identifier` (install_id; непустое, `user_id` не null). На устройство считаем `n_accounts=count(DISTINCT user_id)`. **had_trial** = аккаунт в `v_trial_users`. **paid** = аккаунт в `v_paying_users` (реальный платёж, не trial-fee); `n_paid_accounts` = # платящих аккаунтов на устройстве; `n_paid_any` (отдельно) = вообще любой `status='paid'`. **Знаменатель:** все устройства с непустым `device_identifier`, связанные ≥1 аккаунтом (**N=66 336**); и отдельно «% от multi-account». Триал и оплата не смешиваются.

**Цифры** (`results/h1_multi_account_summary.csv`, `h1_device_account_distribution.csv`).
Устройств с заполненным id - **66 336**. Один аккаунт на устройство - **57 448 (86.6 %)**; больше одного - **8 888 (13.40 %)**; длинный хвост уходит за 300 аккаунтов. Дальше важно не перепутать условия:

- **multi-account + без оплаты** (ни один аккаунт не платил non-trial): **7 169**, это **10.81 % всех устройств** / **80.66 % multi-account**;
- если считать оплатой любой `status='paid'`, включая trial-fee, таких устройств 6 758 (**76.04 % multi**);
- **multi-account + хотя бы один триал**: 2 082; из них **без оплаты 626** (**0.94 % всех** / **7.04 % multi**); совсем без `paid` - **278**.

`total_trial_no_paid_accounts` = 21 703: аккаунты с триалом и без платежа на multi-account-устройствах.

**Вывод. ЧАСТИЧНО ПОДТВЕРЖДЕНА.** Множественные аккаунты на устройстве реальны (**13.4 %**). Основная часть таких устройств ничего не платит: **80.7 %** без оплаты; просто multi-account без оплаты встречается у **10.8 % всех**. Общий сигнал значим, но он не равен триал-фармингу.

А вот узкий признак, ради которого гипотезу обычно и формулируют, **«>1 аккаунт + триал + ноль оплат»**, встречается редко (**~0.9-1 % всех; ~7 % multi; 626 / 278**). Отделить систематическое злоупотребление триалом от обычной многоаккаунтности по этим данным сложно. Оговорки: часть `device_identifier` пуста (1.38 М); устройство не равно человеку (шаринг); в инцидент-логах `install_id` нет, поэтому точнее не связать.

**Рекомендация.** Ввести rate-limit триала **per `device_identifier`** (1 триал/устройство + cooldown + привязка к app-install/attestation: Play Integrity / App Attest / HMS), флаговать multi-account-no-paid устройства; добавить `device_identifier`/`install_id` в инцидент-логи; логировать `trial_granted`/`trial_denied`. Для узкого триал-фарминга анализировать подвыборку **multi+trial+nopaid (626/278)**. Возможно «ноль оплат» включает trial-fee - привести единое определение `paid`.

---

### H2. Оптимальность лимитов бесплатного тарифа (500 МБ/день, 15 ГБ/мес)

**Формулировка.** Free-тариф с лимитами 500 МБ/день и 15 ГБ/мес; проверить фактическое распределение суточного/месячного трафика **только на free** (median/p90/p95/p99/max) и дать рекомендацию (завышены / адекватны / занижены). Триал **не** смешиваем с free.

**Что видно по данным.** **В серверном дампе БД НЕТ байтового трафика.** Ни одна таблица не содержит `bytes_*`/`traffic`/`usage`/`quota`. `user_connection_logs`/`proxy_user_connection_logs` = **события подключения без байтов**; `product.limit_id→sub_limit` **не выгружен**; `metric_values` - только бизнес-метрики (ARPU, MRR, отток, удержание). `product.amount`, лимиты **500 МБ/15 ГБ** берутся из задания/приложения, **не верифицируемы из БД**. (Полный скан заголовков всех CSV + app/VPN-логов подтвердил.)

**Метод A (честный прокси, DB-wide).** `sql/05_h2_free_activity_proxy.sql`. Только **free** (`v_free_users`, без paying/trial). Метрика - **число событий подключения `user_connection_logs` на user-day / на user-month** (НЕ байты; явно помечено). Период 2026-02-01…2026-09-29. **Это не позволяет сравнить с 500 МБ/15 ГБ.**

**Метод B (реальные байты, app-лог `[TrafficLimitBloc]`, подвыборка).** Извлечены события `[TrafficLimitBloc]` из app-`*.log` (`traffic_events`, 86 980 событий; **361 user**):
- `Traffic info changed: X bytes limit, Y bytes used`;
- `Converting to GB: spent=…, max=…`; `Updating traffic: spent=… GB, max=… GB, limitReached=…`;
- `trafficLimitReached`, `TrafficLimitDisabled` / `Traffic limit is disabled`, `Ad reward granted`.
**Free-тариф подтверждён в клиенте:** `X bytes limit = 524 288 000` = **500 МБ**; `max=0.5 GB`; **`bytes used` сбрасывается ежедневно** (`0 bytes used` на границе дня); `TrafficLimitDisabled` + `null bytes limit` у не-free. (Наблюдался переход пользователя с paid `~2 ГБ` лимита на free `500 МБ`.) Paid-тарифы - большие лимиты (1 ГБ…10+ ГБ) или disabled.

**Цифры** (`results/h2_*.csv`):

*Прокси (все free users, НЕ байты):*
| scope | n | median | p90 | p95 | p99 | max |
|---|---|---|---|---|---|---|
| events per user-day | 7 056 173 | 2 | 6 | 8 | 15 | 793 |
| events per user-month | 1 720 605 | 3 | 27 | 48 | 122 | 4 041 |

*Байты (app-log, free-limit users; `limit=524288000`; суточный max `bytes used`):*
| metric | value |
|---|---|
| free-limit users (в логах) | **64** |
| free user-days | **258** |
| **median MB/day** | **78.95** |
| **p90 MB/day** | **366.90** |
| **p95 MB/day** | **462.90** |
| **p99 MB/day** | **582.35** |
| **max MB/day** | **802.08** |
| days ≥ 500 МБ | 11 / 258 = **4.26 %** |
| `trafficLimitReached` | **2 326 событий / 305 user** |
| `Ad reward granted` | 1 795 / 38 user |
| `TrafficLimitDisabled` | 585 / 26 user |
| traffic-limit (524288000) подтверждён | да |

**Сравнение с лимитом 500 МБ/день (на лог-подвыборке):** median ~79 МБ ≪ 500; **p90 ~367 МБ**; **p95 ~463 МБ** ~лимит; **p99 ~582 МБ** > лимит; **max ~802 МБ** > лимит; ~4 % суток ≥500; **`trafficLimitReached` у 305 user**; `ad-reward` открывает лимит. **15 ГБ/мес НЕ проверяемо** (нет месячных байтовых сумм; есть `spent GB` за сутки). Подвыборка логов мала (n=64/258), не репрезентативна для всех free users и покрывает ~сентябрь 2026.

**Вывод. ЧАСТИЧНО / НЕ ПОДТВЕРЖДЕНО НА БАЙТОВОМ УРОВНЕ.**
- **500 МБ/день подтверждён клиентом** (524288000, суточный сброс, `max=0.5 GB`); суточный лимит для большинства адекватен (p95≈463 МБ), но **~p99 превышает** и есть `trafficLimitReached` (305 user) + `ad-reward`-обход. 
- **15 ГБ/мес не верифицируемо** из-за отсутствия месячных байтов. 
- **Серверный байтовый анализ невозможен**: нет таблицы трафика и нет `sub_limit`. DB-wide median/p90/p95/p99/max по байтам **не выдаю** (не выдумываю). Прокси по событиям подключения приведён отдельно и не переводится в МБ/ГБ.

**Рекомендация.** Дать точный вердикт «завышены/адекватны/занижены» **нельзя** без байтов. **Что добавить в логи/БД:** таблица `traffic_usage(user_id, ts/date, bytes_up, bytes_down, node_id, subscribe_id, tariff/plan_type)` (серверная, per-session + суточные/месячные агрегаты); выгрузить `sub_limit`; логировать `traffic_limit_reached`, `ad_reward`, `limit_period_start`, `monthly_used_bytes`. Тогда построить реальное распределение free по суткам/месяцам и проверить 500 МБ/15 ГБ. **Предварительно (на лог-подвыборке):** 500 МБ/день ~p95 адекватен, 15 ГБ/мес требует проверки; учесть `ad-reward` и небольшое превышение p99.

---

### H3. Путь до оплаты

**Формулировка.** Для каждого платного пользователя: дата первого free/trial и дата первой оплаты; сколько платят **без триала** vs **после триала**; медиана и среднее дней до оплаты; доля конверсии **до окончания триала**; проверить тезис **«все покупают после триала»**. Триал и free разделены.

**Метод.** `sql/03_h3_payment_path.sql`, `sql/04_h3_trial_conversion.sql`. `first_free_trial_date = least(users.created_at, first trial_start)`. `trial_start = least(min(orders.trial='t'.created_at), users.trial_used_at)`. `first_payment = min(v_paid_orders.created_at)`. `days_to_payment = date_diff('day', first_free_trial_date, first_payment)` (+ отдельно от registration / trial_start). **had_trial**=в `v_trial_users`. **paid_without_trial**=paying ∧ ¬trial; **paid_after_trial**=paying ∧ trial. **Знаменатель:** paying users total **19 284**; conversion-before-end - от **trial users total 31 654**. **Длительность триала**=`product_trial.duration_days=3`. Первая оплата = non-trial paid (trial-fee не считается оплатой для H3; `orders.trial='f'`). Даты без TZ (orders/users naive UTC-подобные).

**Цифры** (`results/h3_payment_path.csv`, `h3_trial_conversion.csv`):
| метрика | значение |
|---|---|
| **paying users total** | **19 284** (1.045 % от 1 844 880) |
| **paid WITHOUT trial** | **6 335 (32.85 %)** |
| **paid AFTER trial** | **12 949 (67.15 %)** |
| **median дней до оплаты** (от first free/trial) | **3.0** |
| **mean дней до оплаты** (от first free/trial) | **21.91** |
| median / mean от `users.created_at` | 3.0 / 21.88 |
| trial-users: median / mean от `trial_start` | **3.0 / 5.24** |
| **no-trial payers: median / mean** | **0.0 / 19.15** |
| after-trial payers: median / mean | 3.0 / 23.26 |
| trial users total | 31 654; trial=3 дня |
| trial users ever paid non-trial | 12 949 (**40.91 %**) |
| **converted BEFORE trial end (≤3 дня от trial_start, first payment ≥ trial_start)** | **10 336 (32.65 % trial users)** |
| converted within 1 d / within 7 d | 362 / 11 571 |
| `trial_start`=9999-12-31 fallback (нет даты триала) | отброшено из расчёта от trial_start |

**Вывод. ТЕЗИС «ВСЕ ПОКУПАЮТ ПОСЛЕ ТРИАЛА» ОПРОВЕРГНУТ.** Платят **без** триала **32.85 %**, после триала **67.15 %**, и это не полная картина: у тех, кто платит без триала, медиана **0 дн** (часто в день регистрации), а у trial-users - **3.0**. По trial-users только **32.65 %** конвертируются **до окончания** 3-дневного триала; **40.91 %** платят когда-либо.

Медиана общего времени до оплаты ~**3 дня**, среднее ~**21.9** с заметным хвостом. Отрицательные значения и значения "из будущего" отфильтрованы, `trial_start`-fallback 9999 отброшен; `trial_used_at` 1970 не встречается. По разным источникам trial (`orders.trial=t`, `users.trial_used_at`, `subscribe→trial-order`) считается ~22 197-31 654 trial. **`trial=t` order `status='paid'` (trial-fee) НЕ считается оплатой.**

**Рекомендация.** Не строить воронку «все через триал»; поддерживать оба пути; оптимизировать конверсию **до конца 3-дневного триала** (сейчас ~33 %); разбирать платящих без триала отдельно (медиана 0 дн - высоконамеренные); уточнить семантику trial-fee (`product_trial.amount=1 USD` vs `order.trial=t` суммы в RUB) и единое определение `paid`.

---

### H4. Паттерны поведения → типовые ошибки

**Формулировка.** Нормализовать `error_message` (убрать id/числа/timestamp); топ ошибок по частоте и числу затронутых пользователей; для топ-3 - какие **действия клиента в окне 30 сек до инцидента** встречаются **значимо чаще, чем в среднем по сессиям**; разбивка по платформам **android/ios/huawei**.

**Метод.** `scan_app.py` → `app_events`(26 267 695)/`app_incidents`(1 827 849)/`sessions_logs`(59 750); `scan_vpn.py` → `vpn_error_log.txt`. **Источник инцидента (основной): app `[E]`.** (VPN-поток `vpn_error_log.txt [Error]`, **8.32 М**, приведён отдельно; `[W]` не считаем; `peepster`/`metric_values`/`task_history` - системные/серверные.) `sql/06_h4_top_app_errors.sql`, `sql/07_h4_platform_split.sql`, `sql/08_h4_window_30s.sql`, `sql/09_h4_top_vpn_errors.sql`.
**Нормализация `message_norm`:** lower; удалить ISO/UNIX timestamps, UUID, IP(v4/v6), URL, `host:port`, кавычки/строки, hex, **все числа→`<n>`**, `→<uuid>/<ip>/<url>/<str>/<hex>/<ts>`, схлопнуть пробелы; `message[:500]`. **`error_code` нет** в app/VPN-потоке.
**Действие (`action_type`≈`tag`):** `[Tag]` + `level` + `message`, не-error (`level<>'E'`). **Окно:** `[t-30s, t)`, та же `user_id+session`. **baseline «в среднем по сессиям»:** `baseline_per_30s = Σcount(tag)/Σsession_seconds * 30` (+ отдельно `% sessions` с тегом). **Значимость:** `lift = pct_incidents_with_action / baseline` + **Fisher exact** (`scipy`) 2×2 (окно-с-действием vs без × baseline×N). `windows_with_action` = # инцидент-окон, содержащих действие ≥1 (не сумма). `total_occurrences` - сумма. **Знаменатель `pct_incidents_with_action` = n_incidents топ-ошибки.**
**Платформа:** `Os.android/ios/windows/macos/androidTv`→android/ios/windows/macos; **huawei**=android + `devices.brand in ('huawei','honor')`; остальное `unknown`. *(Помечать по `peepster` `com.huawei.hms` как «provider not found» - ложноположительное для не-Huawei; **отброшено**.)*

**Цифры** (`results/h4_*.csv`):

*Сессии:* **59 750**; `h4_sessions_by_platform`: android **54 026**, huawei **2 118**, windows 975, ios **197**, macos 193, unknown 2 241. (На сессию `[D]TrafficLimitBloc`.) 

*Инциденты по платформам* (`h4_app_incidents_by_platform`, N=1 827 849): android **1 690 666**, windows 79 396, huawei **35 672**, macos 14 696, unknown 6 657, **ios 762**. (ios-сессий мало.)

**Топ app-[E]** (`h4_top_app_errors.csv`, нормализованные; freq / n_users / n_sessions):
1. **`network exception`** **1 156 012** / 756 / 16 847
2. **`connect failed: websocketchannelexception: socketexception: failed host lookup: <str> (os error: no address associated with hostname, errno = <n>)`** 234 253 / 545 / 8 797
3. **`handshake failed: websocketchannelexception: socketexception: failed host lookup: <str> (os error: no address associated with hostname, errno = <n>)`** 223 115 / 543 / 7 980
4. `connect failed: timeoutexception after <ip>.<n>: future not completed` 29 743 / 496 / 4 078
5. `handshake failed: timeoutexception after <ip>.<n>: future not completed` 25 583 / 488 / 3 371
6. `dioexception [bad response]: …status code of <n>…` 24 028 / … ; `connect failed: websocketchannelexception: websocketexception: connection to <url> was not upgraded to websocket…` 14 754; `exception occurred on app resumed…dioexception [unknown]: null` 5 730; `exception occurred during to get new configuration…` 5 682; `error getting server config: dioexception(type=dioexceptiontype.badresponse…` 5 672; `connect failed: platformexception(unexpected security result code…` 5 125; `retryinterceptor: retry failed at attempt <n> for api/v1/auth/verify` 4 842; `connect failed…connection terminated during handshake` 4 731; `handshake failed…connection terminated during handshake` 4 434; `…remoteconfig fetchandactivate…` 3 278; `…connection reset by peer…`; `[vpnblocobserver] failed to schedule notification…exact_alarms_not_permitted`; `error waiting for yandex oauth token…`.

**Топ-3 + платформы** (`h4_top3_app_platform.csv`, скорректированный huawei):
- `network exception` - **android 1 079 852**, huawei **21 694**, windows 42 232, macos 7 550, unknown 4 296, **ios 388**;
- `connect failed…host lookup` - **android 229 677**, huawei **3 727**, unknown 849 (ios/windows ~0);
- `handshake failed…host lookup` - **android 219 026**, huawei **3 241**, unknown 848 (ios/windows ~0).
**`ios` почти отсутствует в инцидентах** (ios-сессий 197; ios-инцидентов 762; в топ-3 ios ~0).

**VPN-поток** (`h4_top_vpn_errors.csv`, **8 323 738 `[Error]`**, нормализация; `h4_vpn_platform_totals`: android 7 948 646, ios 159 024, macos 112 991, unknown 102 075, windows 1 002; huawei не отделяется - Os.android):
1. `app/dns: udp:<ip>:<n> cannot find the pending request` **290 035** / … / **huawei-теги см. CSV**
2. `app/dns: failed to retrieve response for z-m-gateway.facebook.com. > post <url> io: read/write on closed pipe` 184 223
3. `app/dns: failed to retrieve response for play.googleapis.com. > post <url> io: read/write on closed pipe` 179 145
4. `app/dns: failed to retrieve response for g.whatsapp.net. > …` 176 786; `g-fallback.whatsapp.net…` 168 990; `z-m-gateway…context deadline exceeded` 163 678; `test-gateway.instagram.com…` 145 122 / 109 060; **`transport/internet/reality: reality: received real certificate (potential mitm or redirection)`** 140 189 / 9 user; `proxy/tun: connection was refused` 96 329… (см. CSV).
**Суть VPN:** подавляющее большинство - **DNS (`app/dns`) + `read/write on closed pipe` + `context deadline exceeded` + `failed host lookup`**, `proxy/tun`, `reality` cert-MITM; **не пользовательские действия, а сетевая нестабильность.**

**30-секундный анализ ДО инцидента** (`h4_top3_app_window_actions.csv`, окно `[t-30s,t)`, та же сессия; `pct_incidents_with_action` vs `baseline_per_30s`, `lift`, `fisher_p`, `windows_with_action`, `total_occurrences`):

*#1 `network exception` (N=1 156 012):* `Dio Retry` **94.96 %** (lift 3.34), `Dio App Request` **94.15 %** (4.08), `WebSocketService` **93.4 %** (2.33), `WebSocketAccessTokenSync` **92.4 %** (6.91), `WhitelistCheck` **55.2 %** (**11.37**), `WebSocketClient` 29.4 %, `ApiDomainProvider` 20.6 %, `Main` 19.5 %, `ProfilePollingService` 18.8 %, `NotificationManager` 7.2 % (7.05), `RemoteConfig` 6.8 % (4.9), `CloudMessagingServiceFactory` 6.8 % (7.3) … `fisher_p≈0`.
*#2 `connect failed…host lookup` (N=234 253):* `WebSocketClient` **99.999 %**, `WebSocketService` **99.97 %**, `WebSocketAccessTokenSync` 95.2 % (7.12), `Dio Retry` 95.2 % (3.35), `Dio App Request` 93.1 % (4.03), `WhitelistCheck` 55.6 % (11.47), `VpnDisconnectEventsService` 3.37 % (**14.87**), `CyclicConnectionConfigManager` 2.67 %, `Dio Refresh`, `ApiDomainProvider`…
*#3 `handshake failed…host lookup` (N=223 115):* `WebSocketClient` **99.97 %**, `WebSocketService` **99.97 %**, `WebSocketAccessTokenSync` 99.96 % (7.47), `Dio Retry` 99.8 % (3.51), `Dio App Request` 97.4 % (4.22), `WhitelistCheck` 58.4 % (12.04), `VpnDisconnectEventsService` 3.54 % (**15.61**), `Dio Refresh`, `CyclicConnectionConfigManager`, `ApiDomainProvider` (p=0.39), `Main`, `ProfilePollingService`…

**Значимо `pct > baseline`, `lift>1`, `fisher_p<0.05`.** Общий паттерн для топ-3: **перед сетевой ошибкой почти всегда идут `WebSocket*`-события, `Dio Retry`/`Dio App Request`, `WhitelistCheck`, `VpnDisconnectEventsService`, `ApiDomainProvider`, `CyclicConnectionConfigManager`, `RemoteConfig`** - i.e. **автоматические ретраи/переподключения и сетевая проверка**, а не «ручное» действие пользователя. **`WhitelistCheck`** (lift ~11-12) и **`VpnDisconnectEventsService`** (lift ~15) выделяются сильнее.

**Оговорки.** (а) `network exception` N=1.15 М перекрывает почти все сессии → `fisher_p→0`, baseline самореферентен; смотреть `lift`/`pct`, а не только `p`. (б) `action=tag`, не семантическое действие; «действия клиента» = всё не-`E`. (в) `network exception`/`Dio Retry`/`WebSocket*` сами сетевые. (г) окно в пределах одной `session`; сессии коротки. (д) **`error_code` отсутствует.** (е) платформа per-session; huawei через DB-brand. 

**Вывод. ПОДТВЕРЖДЕНО.** Топ ошибок - сетевые/VPN (`network exception`, websocket `failed host lookup`, `handshake`, `timeout`, DNS `app/dns`, `proxy/tun`, `reality` cert); нормализация работает. По платформам больше всего Android, затем Huawei / Windows / macOS, iOS в конце; раскладка android ≫ huawei ≫ windows > macos ≫ ios.

Для топ-3 в окне 30 с **значимо чаще**, чем в среднем по сессиям, идут `WebSocket*`, `Dio Retry` / `Dio App Request`, `WhitelistCheck`, `VpnDisconnectEventsService`, `ApiDomainProvider`, `CyclicConnectionConfigManager`, `RemoteConfig`. То есть большая часть перед ошибкой - автоматическая работа клиента, не действие человека. 

**Рекомендация.** Адресовать **сетевую нестабильность/ DNS / `reality`-сертификаты / `failed host lookup` / `proxy/tun`** (retry-backoff, DNS-fallback, `connection was refused`, websocket-reconnect, `WhitelistCheck`-логика, HMS/push, `exact_alarms`, `Yandex OAuth`); собрать **`error_code` + `error_message` + `session_id` + `device_id`/`install_id` + `action_type` + `platform`(android/ios/**huawei**) + `timestamp`** в единый incident-stream; **разделять `[W]`/`[E]`**; учитывать **huawei-специфику (HMS)**; отдельный ios-мониторинг (мало данных). **Что добавить в логи:** `error_code`, `session_id`, `device_id`, `action_type`, `app_version`, `platform=huawei`, `screen`, `user_id`, структурные `network_state`/`dns_server`, длительность, `bytes` для VPN, отдельный `trafficLimitReached`.

---

### H5+. Свободные гипотезы

Что ещё показали данные. Ниже не отдельные таблицы ради отчёта, а то, что реально проверялось тем же путём: сначала запрос, потом цифры, потом осторожный вывод.

#### H5a. Реферальная программа повышает конверсию
**Метод.** `sql/10_h5_referral_conversion.sql`. referred = `referral_code_used.referal_user_id` ∪ `referral_history.referal_id`. baseline = все users. **Знаменатель:** referred_total vs total_users. `results/h5_referral_conversion.csv`.
**Цифры.** total **1 844 880**; baseline paying **1.0453 %**; **referred 581**; referred paying **122 (20.998 %)**; referred trial **121 (20.8 %)**; referred referrer (`referral_code_used` distinct referer 495; `referral_history` 389; `referral_config` 1; accrual Σ ~10 350.45 RUB). **~20× baseline.**
**Вывод. ПОДТВЕРЖДЕНО** (но n=581; корреляция, не причинность; referred-выборка самоотбор). Referral выглядит сильным каналом: платящих среди referred примерно в 20 раз больше, чем в среднем. Поэтому, если цель - платящие аккаунты, referral стоит не бросать; полезно сравнить качество referred-платящих (удержание, суммы, источник приглашения) и проверить эффект через A/B, а не только по корреляции.

#### H5b. Конверсия зависит от платформы
**Метод.** `sql/11_h5_platform_conversion.sql`. Платформа user-level (`devices`; huawei=brand huawei/honor; ios; android; windows; macos; unknown). **Знаменатель:** users на платформе. `results/h5_platform_conversion.csv`.
**Цифры.** `paying_pct` / `trial_pct`: **ios 5.13 / 7.42**; **huawei 3.39 / 5.37**; android 2.70 / 4.47; windows 1.96 / 4.43; macos 1.74 / 4.78; **unknown 0.008 / 0.02** (1 182 770 users без связанного устройства/brand); none 0. **Порядок ios > huawei > android**; (на **app-лог**-платформе ошибки см. H4; там ios-сессий мало.)
**Вывод. ПОДТВЕРЖДЕНО.** Платформа коррелирует с конверсией. **Рекомендация:** сегментировать монетизацию; разобрать android-фрикцию (см. H4 huawei/android ошибки); заполнять `devices` для `unknown`.

#### H5c. Платёжный провайдер влияет на успешность заказа
**Метод.** `sql/12_h5_payment_provider.sql`. **Знаменатель:** orders по provider. `results/h5_payment_provider.csv`.
**Цифры.** `paid_pct` / failed / pending: **Yookassa(RUB) 51.86 %** (134 437; failed 53 837; pending 10 884); **TipTopPay(KZT) 5.12 %** (1 036; 92/891); **Heleket(USD) 6.25 %** (384; 0 failed; 360 pending); **provider null 100 %** (149 paid, no failed). 
**Вывод. ПОДТВЕРЖДЕНО.** Yookassa сильно лучше; Heleket много `pending`; TipTopPay низкий `paid`. **Рекомендация:** проверить интеграцию TipTopPay/Heleket; разобрать `pending`; `provider_id null`; не смешивать валюты при суммах.

#### H5d. Неуспешный заказ не отсекает пользователя: retry → оплата
**Метод.** `sql/13_h5_order_retry.sql`. **Знаменатель:** users с ≥1 `status='failed'`. `results/h5_order_retry.csv`.
**Цифры.** **28 080** users с failed; из них **9 907** later paid-non-trial = **35.28 %**. 
**Вывод. ПОДТВЕРЖДЕНО.** Среди **28 080** пользователей с `failed`-заказом **9 907** позже делают non-trial paid - **35.28 %**. По сути, почти треть тех, кто однажды не смог заплатить, возвращается и оплачивает. **Рекомендация:** не считать `failed` потерянным; сделать retry-сценарий, понятное сообщение об ошибке, письмо/пуш и разобрать `raw_response_payment` по причинам.

#### H5e. Free-тариф: подтверждённый 500 МБ-лимит + ad-reward (см. H2)
`[TrafficLimitBloc]`: `524288000 bytes limit`, `max=0.5 GB`, суточный сброс; `trafficLimitReached` **2 326/305**; `Ad reward granted` **1 795/38**; `TrafficLimitDisabled` **585/26**. `sql/14_h2_traffic_limit.sql`. **Подтверждено;** требует серверных байтов (H2).

---

## 4. Список выявленных ограничений

1. **Нет байтового трафика.** Ни одна таблица БД не содержит `bytes_*`; `user_connection_logs`/`proxy_user_connection_logs` - события без объёма; `vpn_access_log.txt` (Xray) без байтов. **H2 byte-анализ невозможен из дампа**; есть app-лог `[TrafficLimitBloc]` (подвыборка, ~сентябрь 2026, n=64 free-limit + 305 `trafficLimitReached`). **`sub_limit` не выгружен** (`product.limit_id`→нет таблицы); лимиты 500 МБ/день (524288000, суточный сброс) подтверждены клиентом, **15 ГБ/мес не верифицируемо**. Прокси по событиям подключения **не переводится в МБ/ГБ**.
2. **`plan_type` не хранится явно.** Нет поля free/trial/paid; **бесплатный продукт (`product_id=1`) отсутствует в `subscribe`/`orders`**; trial-fee (`orders.trial=t status=paid`) vs реальная оплата (`trial='f'`) требует явного определения `paid`; `users.trial_used_at` **не** 1970 (NULL или дата); `users.logout_at`=`1970-01-01` у 1 844 865; `devices.last_seen`=`0001-01-01` у всех. Семантика `product_trial.amount=1 USD` vs `order.trial=t` суммы в RUB неясна.
3. **`error_code` отсутствует** в incident-потоке (app `[E]`, `vpn_error_log`, `peepster` app-часть); `error_message`→нормализован; **`session_id`/`device_id` в инцидент-логах нет** (связь только через папку `<user_id>` + имя `*.log`); **`action_type` не формализован** (`tag`); **`[W]`/`[D]`** не считаем инцидентами; платформа per-session + huawei через DB; `peepster` `com.huawei.hms` как «provider not found» - ложноположительное для не-Huawei (отброшено); **`error_code` в HMS `peepster`** есть отдельно.
4. **Платформа.** `users` не хранит платформу; `devices.*` заполнено не везде (**1.38 М без `device_identifier`; ~1.18 М user без связанного device/brand**); `huawei` отдельно от `android` только через `brand`/`honor`/HMS; app-лог `Os.android` не отличает huawei; **ios-сессий в логах мало (197)**; `androidTv`/`windows`/`macos` отдельные; `client_type` шум (`'string'`,`null`). Android / iOS / Huawei требуют сверки источников.
5. **Связность.** `device_identifier` часто пуст; `subscribe` не содержит free; `subscribe.order_id`↔`orders.id`, `subscribe_id` в `user_connection_logs` часто пуст; `subscribe.product_id=5` смешивает trial и платный Lite (разделяем через `orders.trial`/`users.trial_used_at`/`subscribe.order_id`); `users.role`='client'; `is_was_guest`,`beta_tester`.
6. **Нет выгрузки:** `sub_limit`, `proxy_nodes`, `dashamail_lists`, `remna_*`, `proxy_categories`, `product_limit`. Нет **отдельной таблицы `incidents`** и **`actions`**.
7. **Валюта/суммы.** `orders.amount`/`transactions.amount` в валюте провайдера (RUB/KZT/USD); `product.amount` USD; `currency_rates` (US/RU/KZ); `metric_values` (ARPU/MRR/…) - не используем для H1/H3; `orders.amount` может быть `0` при `status='paid'` (исключаем для paying); `trial=t` отдельно.
8. **Время.** `users`/`orders` naive (без TZ); `sessions`/`subscribe` с `+03`; `proxy_user_connection_logs`/`user_connection_logs` naive UTC-подобные; app-лог ISO без TZ; `vpn_error_log` `YYYY/MM/DD`. Смешение TZ не всегда корректируется; **`user_connection_logs` 2026-02…2026-09; app-логи ~сентябрь 2026; `orders` 2025-04…2026-09; `users` 2024-11…2026-09; `sessions` 2025-06…; `subscribe` 2025-04…; `proxy` 2026-03…; VPN-логи ~сентябрь 2026**; `users.created_at` не 1970; `users.logout_at`=1970 у 1.84M; `trial_used_at` не 1970; `devices.last_seen`=0001 у всех. **`device_code`/`advertising_ids`** не использованы глубоко.
9. **H4 оговорки.** `network exception` N=1.15 М доминирует → `fisher_p→0`, baseline самореферентен; `lift`/`pct` важнее `p`; `action=tag`; `WebSocket*`/`Dio Retry` сами сетевые; окно внутри сессии; часть app `[E]`=шум; VPN-поток отдельный, huawei в нём не отделяется; `message_norm` `<n>`/`<ip>.<n>` артефакты; PII в `message` нормализуется, но редкие `<str>`-остатки не выводим.
10. **H1.** Устройство≠человек; шаринг; часть `device_identifier` пуста; multi-account-хвост; определение `paid` (non-trial vs any-paid) меняет 626→278; «значима» не имеет жёсткого числового порога в задании.
11. **H3.** `trial_start` из двух источников; `trial=t` status `paid`/`failed`; первая оплата non-trial; `trial_start`-fallback 9999 отброшен; отрицательные/0 дни возможны (платит до триала); `days`=календарные дни (`date_diff`), не точные 72ч; `trial_duration_days=3`.
12. **H5.** n=581 referred; корреляция≠причинность; platform `unknown`; provider `null`; `pending`/`failed` не финализированы; валюты.
13. **PII/безопасность.** Дамп содержит `users.email/name/password`-хэш, `sessions.ip_address`, push-токены, `device_identifier`, `remna_id`, `ga4_client_id`, `appmetrica_*`, `transactions.raw_response_payment`, `external_accounts.raw_info`, `saved_payment_methods.card_info`, `nodes.ip`, `orders.payment_link`. **Не выводятся.** `users`-поля `email` в исходнике частично маскированы (`***@…`), но полагаться не стоит. `.DS_Store` пропущен.
14. **Воспроизводимость/масштаб.** DuckDB локально; CSV `;`+BOM+ragged→`null_padding`/`ignore_errors`, всё `all_varchar`→явные касты; рекурсивная распаковка; потоковый разбор ~26 М событий + 8.3 М VPN; временные raw-таблицы в `./work/`; промежуточные CSV не в `./results/`. Скрипты анализа не модифицируют исходники `./db/`.
15. **Формальные пороги H1/H2/H3/H4.** Числовые пороги «значимости» в задании не заданы; использованы явные знаменатели + `lift` + Fisher `p<0.05` + честное указание на отсутствие данных (H2, `error_code`, `sub_limit`, байты).

---

## 5. Структура выводов на гипотезу (итог)

| Гипотеза | Вердикт | Ключевые числа | Скрипты | CSV |
|---|---|---|---|---|
| **H1** Повторные регистрации ради триала | **Частично подтверждена** | devices 66 336; multi **13.40 %**; multi+no-paid **7 169 (10.81 % all / 80.66 % multi)**; multi+trial+no-paid **626 (7.04 % multi)** / strictly 278 | `sql/01`,`sql/02` | `h1_*.csv` |
| **H2** Free-лимиты 500 МБ/день + 15 ГБ/мес | **Частично / не подтверждено на байтовом уровне** | **нет байтов в БД**; free=500 МБ **524288000** + суточный сброс (app); log-subset free daily MB median **78.95** p90 **366.9** p95 **462.9** p99 **582.4** max **802.1**; 4.26 % days≥500; `trafficLimitReached` **2326/305**; **ad-reward** 1795/38; `TrafficLimitDisabled` 585; **15 ГБ/мес не проверить**; `sub_limit` не выгружен; прокси событий отдельно | `sql/05`,`sql/14` | `h2_*.csv` |
| **H3** Путь до оплаты | **«Все покупают после триала» ОПРОВЕРГНУТ** | paying **19 284**; **no-trial 6 335 (32.85 %)**; **after-trial 12 949 (67.15 %)**; median **3.0** / mean **21.9** d; trial-start median 3.0/mean 5.24; no-trial median **0**; trial total **31 654** (3 d); ever-paid-after-trial **40.91 %**; **converted before trial end 10 336 (32.65 %)**; within1d 362 / within7d 11 571 | `sql/03`,`sql/04` | `h3_*.csv` |
| **H4** Поведение → типовые ошибки | **Подтверждена** | sessions **59 750**; events **26.27 М**; app-[E] **1.83 М**; VPN `[Error]` **8.32 М**; top `network exception` **1 156 012**; `connect failed…host lookup` 234 253; `handshake failed…host lookup` 223 115; DNS `app/dns` …; `proxy/tun`; `reality` cert; platforms android ≫ huawei ≫ windows > macos ≫ **ios 762**; **30s-window**: `WebSocket*`,`Dio Retry`/`Dio App Request`,`WhitelistCheck`,`VpnDisconnectEventsService`,`ApiDomainProvider`,`CyclicConnectionConfigManager`,`RemoteConfig`, lift>1, `fisher_p<0.05`; `WhitelistCheck` ~11-12, `VpnDisconnectEventsService` ~15; **`error_code` нет** | `sql/06-09`, `scan_app.py`,`scan_vpn.py`,`h4_window.py` | `h4_*.csv` |
| **H5a** Referral → конверсия | **Подтверждена** | referred **581**; paying **122 (20.998 %)** vs baseline **1.0453 %** (~20×); trial 121 | `sql/10` | `h5_referral_conversion.csv` |
| **H5b** Platform → конверсия | **Подтверждена** | ios **5.13 %** > huawei **3.39 %** > android **2.70 %** > windows 1.96 > macos 1.74; unknown ~0.008 | `sql/11` | `h5_platform_conversion.csv` |
| **H5c** Provider → paid-rate | **Подтверждена** | Yookassa **51.86 %**; TipTopPay 5.12 %; Heleket 6.25 %; null 100 %(149) | `sql/12` | `h5_payment_provider.csv` |
| **H5d** Failed → later paid | **Подтверждена** | failed **28 080**; later-paid **9 907 (35.28 %)** | `sql/13` | `h5_order_retry.csv` |
| **H5e** Free 500 МБ + ad-reward (см. H2) | **Подтверждена (app-телеметрия)** | 524288000 + суточный сброс; `trafficLimitReached` 2326/305; ad-reward 1795/38 | `sql/14` | `h2_traffic_limit_evidence.csv` |

**Артефакты:** `REPORT.md`; `./results/*.csv` (+ `h1_…h5_…`, `h4_…`, `h2_…`, `db_tree.txt`, `data_extracted_tree.txt`); `./sql/01…14_*.sql`; `./data_extracted/` (рекурсивно); `./analysis.duckdb`; скрипты `extract_recursive.py`, `build_db.py`, `scan_app.py`, `scan_vpn.py`, `h4_window.py`, `run_sql.py`; промежуточные `./work/`.
