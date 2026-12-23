# Favor's Kitchen – WhatsApp Cloud API backend

A standalone FastAPI service that connects Favor's Kitchen to the Meta WhatsApp
Cloud API. It has its **own GitHub repo, its own Render service and its own
Supabase project**, separate from the original Favor's Kitchen app.

**Phase 1 (this release)**
- Verifies Meta's webhook (`GET /webhook/whatsapp`)
- Receives messages (`POST /webhook/whatsapp`) with `X-Hub-Signature-256` verification
- Drops duplicate webhook deliveries (idempotent on the WhatsApp message id)
- Creates or updates a customer record in Supabase, keyed by WhatsApp number
- Sends an automated welcome reply
- JSON logs with secrets redacted and phone numbers masked

Not included yet: the action menu (Phase 4), templates/interactive messages and
send retries (Phase 2), addresses (Phase 3), Square (Phase 5) and referrals (Phase 6).

> ⚠️ Only use Meta's **test phone number** for now. Do not add, migrate or
> disconnect the existing WhatsApp Business App number without explicit approval.

---

## Contents

1. [Project structure](#1-project-structure)
2. [How a message flows](#2-how-a-message-flows)
3. [Run locally and run tests](#3-run-locally-and-run-tests)
4. [Supabase setup](#4-supabase-setup)
5. [Environment variables](#5-environment-variables)
6. [GitHub setup](#6-github-setup)
7. [Deploy to Render](#7-deploy-to-render)
8. [Meta dashboard configuration](#8-meta-dashboard-configuration)
9. [Test procedure (Phase 1 acceptance)](#9-test-procedure-phase-1-acceptance)
10. [API reference](#10-api-reference)
11. [Troubleshooting](#11-troubleshooting)
12. [Known limitations](#12-known-limitations)

---

## 1. Project structure

```text
app/
  main.py                  App factory, startup/shutdown, wiring of services
  config.py                Settings loaded from environment variables
  dependencies.py          FastAPI dependencies (settings, services)

  routes/                  HTTP layer only: parse, authenticate, delegate
    health.py              GET /health
    webhook.py             GET + POST /webhook/whatsapp

  services/                Business logic
    webhook_service.py     Pipeline: extract -> dedupe -> customer -> reply -> record
    message_handler.py     Conversation logic (what to say). Extend this for new features.
    customer_service.py    Identify/create customers by WhatsApp number
    whatsapp_service.py    Cloud API client (send_text_message)

  models/                  Pydantic models
    webhook.py             Meta webhook payload + extraction into InboundMessage
    message.py             InboundMessage, statuses, directions
    customer.py            Customer

  repositories/            Supabase data access (one class per table)
    customer_repository.py
    message_repository.py

  database/supabase.py     Supabase client factory
  utils/
    security.py            HMAC signature + verify token checks (constant time)
    logging.py             JSON logging, secret redaction, phone masking

migrations/001_initial_schema.sql   Supabase schema for Phase 1
scripts/send_test_webhook.py        Send a signed test webhook to a running server
tests/                              Unit + endpoint tests (no network, no database)
render.yaml                         Render Blueprint
```

Layering rule: **routes → services → repositories**. Routes don't talk to
Supabase, repositories don't make business decisions, and conversation logic
(`message_handler.py`) doesn't know about HTTP or Meta's payload format.

## 2. How a message flows

```text
Customer -> WhatsApp -> Meta -> POST /webhook/whatsapp
  1. Check X-Hub-Signature-256 (HMAC-SHA256 of raw body with App Secret)  -> 403 if invalid
  2. Validate payload with Pydantic                                        -> 200 "ignored" if malformed
  3. Keep only messages for OUR phone number id
  4. Claim messages: INSERT ... ON CONFLICT (wa_message_id) DO NOTHING     -> duplicates dropped here
     (if the database is down: 500, so Meta redelivers later)
  5. Return 200 to Meta
  ---- background ----
  6. Upsert customer (create if new, update last_interaction_at)
  7. MessageHandler decides the reply (text messages only for now)
  8. Send reply via Cloud API, record outbound message id
  9. Mark inbound message processed / ignored / failed
```

## 3. Run locally and run tests

Requires Python 3.12+ (3.13 recommended).

```bash
cd whatsapp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

# Tests: no credentials, network or database needed
pytest

# Run the server (needs a filled-in .env, see section 5)
cp .env.example .env
uvicorn app.main:create_app --factory --reload
# -> http://localhost:8000/health and http://localhost:8000/docs
```

To receive real webhooks on your laptop you'd need a public HTTPS tunnel
(e.g. ngrok). It's simpler to test against Render (section 9).

## 4. Supabase setup

1. Create a **new** Supabase project, e.g. `favors-kitchen-whatsapp`.
2. Open **SQL Editor → New query**, paste the contents of
   [`migrations/001_initial_schema.sql`](migrations/001_initial_schema.sql) and run it.
3. Go to **Project Settings → API** and copy:
   - Project URL → `SUPABASE_URL`
   - `service_role` secret key → `SUPABASE_SERVICE_ROLE_KEY`

**What the migration creates**

| Object | Purpose |
|---|---|
| `customers` | One row per WhatsApp number (`wa_id` UNIQUE). Display name, first name, status (`active`/`blocked`), created and last-interaction timestamps. No passwords. |
| `whatsapp_messages` | Every inbound and outbound message. `wa_message_id` UNIQUE is what makes webhook processing idempotent. `status` tracks `received → processed / ignored / failed`; outbound rows are `sent`. |
| `upsert_whatsapp_customer()` | Atomic create-or-update of a customer, which also reports whether the customer is new (used for "Welcome" vs "Welcome back"). |
| RLS enabled, no policies | Only the backend's service-role key can read/write. The public `anon` key can't. |

Addresses (Phase 3) will add a `customer_addresses` table plus a
`customers.default_address_id` column in a later migration.

## 5. Environment variables

| Variable | Where to find it |
|---|---|
| `WHATSAPP_ACCESS_TOKEN` | Meta App Dashboard → WhatsApp → API Setup → access token (temporary, ~24 h). For production use a System User token (see §11). |
| `WHATSAPP_PHONE_NUMBER_ID` | API Setup → "Phone number ID" under the **test** number |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | API Setup → "WhatsApp Business Account ID" |
| `WHATSAPP_VERIFY_TOKEN` | You make this up. Generate one with `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `WHATSAPP_APP_SECRET` | App Dashboard → App settings → Basic → App secret → Show |
| `WHATSAPP_API_VERSION` | Graph API version shown in the dashboard, e.g. `v23.0` |
| `SUPABASE_URL` | Supabase → Project Settings → API |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase → Project Settings → API → `service_role` |
| `ENVIRONMENT` | `production` on Render (also turns off `/docs`), `development` locally |
| `LOG_LEVEL` | `INFO` (use `DEBUG` temporarily when troubleshooting) |
| `SQUARE_ACCESS_TOKEN`, `SQUARE_ENVIRONMENT` | Future, not used yet |

Never commit `.env`. `.gitignore` already excludes it. Only `.env.example`
(placeholders) belongs in git.

## 6. GitHub setup

This folder is meant to be its **own** repository. It currently sits inside the
original `Favors_Kitchen` repo folder, so either move it out first (cleanest):

```bash
mv "$HOME/Documents/Programming Projects/Favors_Kitchen/whatsapp" \
   "$HOME/Documents/Programming Projects/favors-kitchen-whatsapp"
cd "$HOME/Documents/Programming Projects/favors-kitchen-whatsapp"
rm -rf .venv && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt  # venvs don't survive a move
```

…or keep it there and add `whatsapp/` to the parent repo's `.gitignore`.

Then:

```bash
git init -b main
git add .
git status            # confirm .env and .venv are NOT listed
git commit -m "Phase 1: WhatsApp webhook integration"
gh repo create favors-kitchen-whatsapp --private --source . --push
# (or create an empty private repo on github.com and `git remote add origin ... && git push -u origin main`)
```

## 7. Deploy to Render

**Option A: Blueprint (uses `render.yaml`)**
1. Render Dashboard → **New → Blueprint** → connect the `favors-kitchen-whatsapp` repo.
2. Render will prompt for every `sync: false` variable. Paste the values from §5.
3. **Apply**. When the deploy finishes, open `https://<service-name>.onrender.com/health`.
   You should get `{"status":"ok",...}`.

**Option B: Manual web service**
- New → Web Service → the repo
- Runtime: Python 3 · Build: `pip install -r requirements.txt`
- Start: `uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT`
- Health check path: `/health`
- Environment: all variables from §5, plus `PYTHON_VERSION=3.13` and `ENVIRONMENT=production`

If Render rejects `PYTHON_VERSION=3.13`, set a full version such as `3.13.1`.

**Free vs paid plan:** free instances sleep after ~15 minutes idle. The first
message after that waits for a cold start (up to about a minute), and Meta may
time out and resend it. Duplicate protection handles the resend safely, but use
the paid **Starter** plan before real customers depend on it.

## 8. Meta dashboard configuration

Do these in order, in the **Send Payment Link** app. Menu names move around
between dashboard versions. In newer dashboards WhatsApp settings live under
**Use cases → Connect with customers through WhatsApp → Customize**.

### 8.1 Collect credentials
1. **WhatsApp → API Setup**: note the test number's **Phone number ID**, the
   **WhatsApp Business Account ID**, and generate an **access token**.
2. **App settings → Basic**: reveal and copy the **App secret**.
3. Put all of these in Render's Environment tab and redeploy (Render redeploys automatically when env vars change).

### 8.2 Allow your phone as a recipient
The test number can only message numbers on its allowed list (up to 5).
**API Setup → "To" → Manage phone number list → Add** your personal number and
enter the code WhatsApp sends you.

### 8.3 Configure and verify the callback URL
1. Make sure the service is awake: open `https://<service>.onrender.com/health`.
2. **WhatsApp → Configuration → Webhook → Edit**
   - Callback URL: `https://<service>.onrender.com/webhook/whatsapp`
   - Verify token: exactly the value of `WHATSAPP_VERIFY_TOKEN`
3. Click **Verify and save**. Meta sends `GET /webhook/whatsapp?hub.mode=subscribe&...`.
   Render logs show `webhook_verified`.

### 8.4 Subscribe to the `messages` field
Same page → **Webhook fields → Manage** → turn on **Subscribe** for `messages`.

### 8.5 Subscribe the WhatsApp Business Account to the app
A successful Meta webhook **Test** button result does **not** prove real
messages will arrive. The WABA itself must be subscribed to the app:

```bash
# Subscribe
curl -X POST \
  "https://graph.facebook.com/v23.0/$WHATSAPP_BUSINESS_ACCOUNT_ID/subscribed_apps" \
  -H "Authorization: Bearer $WHATSAPP_ACCESS_TOKEN"
# -> {"success":true}

# Check: the response should list the "Send Payment Link" app
curl "https://graph.facebook.com/v23.0/$WHATSAPP_BUSINESS_ACCOUNT_ID/subscribed_apps" \
  -H "Authorization: Bearer $WHATSAPP_ACCESS_TOKEN"
```

(Run these in your own terminal with the variables exported. Don't paste tokens into shared docs or chats.)

## 9. Test procedure (Phase 1 acceptance)

Keep **Render → Logs** open, and have Supabase's **Table Editor** ready.

| # | Check | How | Expected |
|---|---|---|---|
| 1 | Deploys on Render | Render dashboard | Deploy "Live" |
| 2 | Health | `curl https://<service>.onrender.com/health` | HTTP 200 `{"status":"ok"}` |
| 3 | Meta verifies callback | §8.3 | "Verify and save" succeeds; log `webhook_verified` |
| 4 | Real message reaches Render | From your phone, send **Hi** to the test number (easiest: reply in the chat where Meta's `hello_world` test arrived) | Log `webhook_received` with `new_messages: 1` |
| 5 | Signature verified | Same request | No `webhook_signature_invalid` log. Run `python scripts/send_test_webhook.py --url ... --to <you> --bad-signature` → HTTP 403 |
| 6 | Sender + text extracted | Supabase → `whatsapp_messages` | Inbound row with your `wa_id`, `message_type = text`, `body = Hi`, `status = processed` |
| 7 | Customer created/updated | Supabase → `customers` | One row with your `wa_id` and WhatsApp name. A second message updates `last_interaction_at`, no new row |
| 8 | Automated reply | Your phone | "Hi <name>! 👋 Welcome to Favor's Kitchen…" (second time: "welcome back"). Outbound row `status = sent` |
| 9 | Duplicates ignored | `python scripts/send_test_webhook.py --url https://<service>.onrender.com --to <your number> --repeat 3` | Three HTTP 200s, but only **one** reply on your phone, one inbound row for that message id, and logs show `webhook_duplicate_message_skipped` twice |
| 10 | No secrets in logs | Search Render logs for your access token / app secret / verify token | Not found. The verify token shows as `[REDACTED]` and phone numbers as `***1234` |

Running the script locally:

```bash
export WHATSAPP_APP_SECRET=...           # same as on Render
export WHATSAPP_PHONE_NUMBER_ID=...      # same as on Render
python scripts/send_test_webhook.py --url https://<service>.onrender.com --to 1XXXXXXXXXX --repeat 3
```

Useful SQL (Supabase SQL editor):

```sql
select wa_id, display_name, first_name, status, created_at, last_interaction_at
from customers order by last_interaction_at desc;

select direction, wa_message_id, message_type, body, status, error, created_at
from whatsapp_messages order by created_at desc limit 20;

-- anything that failed or never finished
select * from whatsapp_messages where status in ('received', 'failed') order by created_at desc;
```

## 10. API reference

Interactive docs are at `/docs` when `ENVIRONMENT` is not `production`.

### `GET /health`
`200 {"status": "ok", "version": "0.1.0"}`. Used by Render's health check.

### `GET /webhook/whatsapp`
Meta's verification handshake.

| Query param | Value |
|---|---|
| `hub.mode` | `subscribe` |
| `hub.verify_token` | must equal `WHATSAPP_VERIFY_TOKEN` |
| `hub.challenge` | echoed back |

- `200 text/plain`: the `hub.challenge` value
- `403`: wrong mode or token, or missing parameters

### `POST /webhook/whatsapp`
Meta event delivery. Requires header `X-Hub-Signature-256: sha256=<hex HMAC of raw body>`.

| Response | When |
|---|---|
| `200 {"status":"received"}` | Valid event (including duplicates and status updates) |
| `200 {"status":"ignored"}` | Signed but malformed payload, or not a WhatsApp object (retrying wouldn't help) |
| `403` | Missing/invalid signature |
| `413` | Body over 1 MB |
| `500` | Database unavailable. Meta retries automatically |

## 11. Troubleshooting

**"Callback URL or verify token couldn't be validated"**
- `WHATSAPP_VERIFY_TOKEN` on Render ≠ token typed in Meta (watch for spaces)
- Service was asleep (free plan). Open `/health` first, then retry
- URL must be `https://…/webhook/whatsapp` exactly

**Meta's "Test" button works but real messages don't arrive**
- `messages` field not subscribed (§8.4)
- WABA not subscribed to the app (§8.5)
- You messaged a different number than the test number
- Dashboard "Test" samples use a dummy phone number id, so the log shows
  `webhook_message_other_phone_number_ignored` and nothing is stored. That's expected.

**Message arrives but no reply** (`message_reply_failed` in logs, row `status = failed`)

| `error_code` | Meaning | Fix |
|---|---|---|
| `190` | Access token expired/invalid | Temporary tokens last ~24 h. Generate a new one and update Render, or set up a permanent token (below) |
| `131030` | Recipient not in allowed list | Add your number (§8.2) |
| `100` | Bad parameter, often wrong `WHATSAPP_PHONE_NUMBER_ID` | Re-copy from API Setup |
| `130429` / HTTP 429 | Rate limited | Wait. Retries arrive in Phase 2 |

**`webhook_signature_invalid` on real traffic.** `WHATSAPP_APP_SECRET` is wrong
(it must be the App secret, not the access token). If you reset the App secret in
Meta, update Render.

**Permanent access token (recommended before going live).**
Meta Business Settings → Users → **System users** → Add (Admin) → **Assign assets**:
the app and the WhatsApp account (full control) → **Generate token** → select the
app, permissions `whatsapp_business_messaging` and `whatsapp_business_management`,
expiry "Never". Put it in `WHATSAPP_ACCESS_TOKEN` on Render.

## 12. Known limitations

- **Processing runs in-process after the 200.** If the Render instance restarts
  in the moment between claiming a message and replying, that message stays at
  `status = received` and gets no reply (the SQL above finds these). A durable
  job queue can replace FastAPI background tasks later if needed.
- **A failed reply is not retried** (Meta already got its 200). Phase 2 adds
  retry with backoff for temporary failures (`WhatsAppAPIError.retryable`).
- Delivery/read **status webhooks** are acknowledged but not stored yet (Phase 2).
- The repository/SQL layer is exercised by the Render test procedure, not by
  the unit tests, which use in-memory fakes.
