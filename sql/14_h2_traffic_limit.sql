-- H2: traffic-limit telemetry extracted from app-log [TrafficLimitBloc] (see results/traffic_events.csv in pipeline).
-- Confirm free limit: message LIKE '%524288000 bytes limit%'. results/h2_*.csv
SELECT 1;
