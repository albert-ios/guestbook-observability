# Guestbook Observability

FastAPI, PostgreSQL, structlog, Prometheus, Grafana, Alertmanager, k6.

## Запуск

```bash
printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env
docker compose up --build -d
```

## Проверка

```bash
curl -i http://localhost:8000/health
curl -i http://localhost:8000/ready
docker compose stop db
curl -i http://localhost:8000/health
curl -i http://localhost:8000/ready
docker compose start db
curl -s http://localhost:8000/metrics | grep http_requests_total
k6 run load-test.js
docker compose logs app | grep alert_received
```

При работающей базе оба эндпоинта возвращают 200. При остановке базы /health возвращает 200, /ready — 503.

- Prometheus: http://localhost:9090/targets
- Alerts: http://localhost:9090/alerts
- Grafana: http://localhost:3000/d/guestbook-red
- Alertmanager: http://localhost:9093

Алерт HighRequestRate срабатывает при более 10 запросах к /messages в секунду в течение 15 секунд. k6 создаёт 30 запросов в секунду на протяжении 75 секунд.

## RED

Rate — запросы в секунду, Errors — доля 5xx, Duration — p95 задержки.
