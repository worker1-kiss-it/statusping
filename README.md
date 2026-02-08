# StatusPing ⚡

Uptime monitoring & status page platform built with FastAPI, HTMX, and SQLite.

## Features

- **Multiple monitor types**: HTTP/HTTPS, keyword check, JSON field validation, TCP port, SSL certificate, status code
- **Configurable intervals**: 30s, 1m, 5m checks with retry support
- **Alerting**: Email (SMTP), Telegram bot, Webhook notifications
- **Public status pages**: 90-day uptime bars, response time charts, incident history
- **Dashboard**: Real-time monitor overview with HTMX auto-refresh
- **Billing**: Stripe integration with Free/Starter/Pro plans
- **REST API**: Full API access for Pro users

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Copy and configure environment
cp .env.example .env
# Edit .env with your settings

# Run
uvicorn app.main:app --reload
```

## Docker

```bash
cp .env.example .env
docker-compose up -d
```

## Testing

```bash
pytest tests/ -v
```

## Plans

| Feature | Free | Starter ($5/mo) | Pro ($15/mo) |
|---------|------|-----------------|-------------|
| Monitors | 3 | 15 | 50 |
| Interval | 5 min | 1 min | 30 sec |
| Status Page | Basic | Custom domain | Custom domain |
| API Access | ❌ | ❌ | ✅ |

## Tech Stack

- **Backend**: Python FastAPI
- **Database**: SQLite (async via aiosqlite)
- **Frontend**: HTMX + Jinja2 templates
- **Monitoring**: Async httpx + custom scheduler
- **Billing**: Stripe

## License

MIT
