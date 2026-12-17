# Local-only configuration defaults

[`.env.example`](../.env.example) is tuned for a single developer machine. The values
below are convenient locally but unsafe or broken in any shared environment
(staging, demo, production). Replace them before deploying.

| Variable | Local default | Why it is local-only | Shared environments |
|---|---|---|---|
| `DATABASE_URL` | `postgresql://username:[STRONG_PASSWORD]@localhost:5432/nociq` | Placeholder credentials on localhost | Managed database URL with a strong, unique password |
| `SECRET_KEY`, `JWT_SECRET_KEY` | `[GENERATE_SECURE_RANDOM_STRING]` | Placeholders; a leaked JWT key allows token forgery | `openssl rand -hex 32`, different per environment, kept in a secrets manager |
| `CELERY_TASK_ALWAYS_EAGER` | `true` | Runs tasks in-process with no broker, retries or dead-letter queue | `false` |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | `redis://localhost:6379/0` | Points at a Redis on your machine | Real broker URLs (required when eager mode is off) |
| `FLOWER_USER`, `FLOWER_PASSWORD` | `admin` / `changeme` | Well-known dashboard credentials | Unique credentials, or keep Flower off the public network |
| `ALLOWED_ORIGINS` | `http://localhost:3000`, `http://localhost:3001` | Only allows local frontends | The deployed frontend origin(s) only |
| `STELLAR_NETWORK`, `STELLAR_FRIENDBOT_ENABLED` | `testnet`, `true` | Friendbot funds test accounts; testnet assets are worthless | `mainnet` with Friendbot disabled for real payouts |

## Checklist before deploying

1. Copy `.env.example` and replace every value in the table above.
2. Never reuse local secrets in another environment, and never commit `.env`.
3. Start the API once: startup validation fails fast on malformed settings
   (for example, missing Celery URLs when `CELERY_TASK_ALWAYS_EAGER=false`).

See also the security guidance at the top of `.env.example` and
[docs/env.md](env.md).
