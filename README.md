# AI Email Secretary

Automated incoming email processing system for B2B industrial equipment import.

## What it Does

- Monitors a Yandex mailbox for new emails
- Analyzes text, photos (OCR on equipment nameplates), Excel and PDF attachments
- Extracts structured data: sender, company, part numbers, quantities, request type
- Classifies each email into one of 31 response templates with 3 escalation levels
- Level 1: Auto-replies to routine inquiries
- Level 2: Sends acknowledgment to client + notifies the manager
- Level 3: Forwards critical emails (complaints, pricing, Chinese) directly to the manager
- Syncs all data to Bitrix24 CRM (creates/updates leads, adds comments and files)
- Provides a web dashboard for monitoring, template editing, and statistics

## Quick Start

```bash
# 1. Clone and configure
cp .env.example .env
# Edit .env with real credentials (Yandex, OpenAI, Bitrix24)

# 2. Build and start
make fresh
# This runs: docker compose build → migrate → up → seed

# 3. Open dashboard
open http://localhost:8000
# Login: admin / admin (change in .env)
```

## Architecture

```
┌──────────┐     ┌───────────┐     ┌──────────┐
│  Yandex  │────▶│  Celery   │────▶│ GPT-4o   │
│  IMAP    │     │  Worker   │     │ (AI)     │
└──────────┘     └─────┬─────┘     └──────────┘
                       │
              ┌────────┼────────┐
              ▼        ▼        ▼
         ┌────────┐ ┌───────┐ ┌──────────┐
         │ SMTP   │ │Bitrix │ │PostgreSQL│
         │(reply) │ │  24   │ │  (log)   │
         └────────┘ └───────┘ └──────────┘
                                    │
                              ┌─────┴─────┐
                              │ Dashboard  │
                              │ (FastAPI   │
                              │  + React)  │
                              └───────────┘
```

## Services (Docker Compose)

| Service    | Purpose                              | Port |
|------------|--------------------------------------|------|
| worker     | Celery worker + beat scheduler       | -    |
| dashboard  | FastAPI API + React SPA              | 8000 |
| postgres   | Processing log, templates, settings  | 5432 |
| redis      | Celery message broker                | 6379 |
| nginx      | Reverse proxy (production profile)   | 80   |

## Configuration

All settings via `.env` file. Key variables:

| Variable                  | Description                          |
|---------------------------|--------------------------------------|
| `YANDEX_EMAIL`            | Yandex mailbox address               |
| `YANDEX_PASSWORD`         | Yandex app password                  |
| `OPENAI_API_KEY`          | OpenAI API key                       |
| `BITRIX24_WEBHOOK_URL`    | Bitrix24 incoming webhook URL        |
| `MANAGER_EMAIL`           | Manager's email for escalations      |
| `PILOT_MODE`              | `true` = review mode, no auto-sends  |
| `POLL_INTERVAL_SECONDS`   | How often to check inbox (default 120)|
| `CONFIDENCE_THRESHOLD`    | Below this, escalation bumps up (0.7)|

## Development

```bash
# Local Python setup
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run tests
make test

# Run dashboard locally
uvicorn dashboard.backend.main:app --reload --port 8000

# Run frontend dev server
cd dashboard/frontend && npm install && npm run dev
```

## Testing Classification Accuracy

```bash
# Place labeled .json files in tests/fixtures/labeled_emails/
python scripts/test_classify.py tests/fixtures/labeled_emails/
```

## Deployment Checklist

1. Set `PILOT_MODE=true` initially
2. Run `make fresh` on the VPS
3. Monitor the dashboard for 1-2 weeks
4. Review auto-responses sent to the manager's inbox
5. Tune prompts in `src/ai/prompts.py` based on misclassifications
6. Set `PILOT_MODE=false` when accuracy exceeds 90%
