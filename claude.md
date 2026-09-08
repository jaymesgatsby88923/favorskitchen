Backend layering
Keep new endpoints in this shape:

routes/*.py — thin: path, query/body, Depends, call a service, return
services/*.py — business logic and all Supabase access
models/*.py — Pydantic request/response models
dependencies/dependencies.py — auth guards
Do not put table calls in route handlers or invent a new layer unless the existing one is clearly insufficient.

Routers are registered in backend/main.py.

Schema conventions
Canonical schema: backend/migrations/. Apply in Supabase SQL editor; this repo does not run migrations itself.

UUID primary keys named <entity>_id (recipe_id, curriculum_id, user_id, …). Junction curriculum_week_recipes uses composite (week_id, recipe_id).
Status is text (plus Pydantic Literals), not Postgres enums. Examples: recipes/curricula draft | published; enrollments active; class sessions scheduled.
Soft-delete: active boolean on recipes and curricula (default true). Prefer setting active=false over DELETE. Recipe DELETE still exists but returns 409 if the recipe is attached to any curriculum week.

Frontend gotchas
Pages live at frontend/ root (login.html, …) or exactly one level down (admin/, student/).
frontend/js/common.js resolvePath / requireAuth detect /admin/ or /student/ and prefix ../. A deeper nest (admin/foo/bar.html) will break relative links to login, tokens, and shared pages silently.
Shared JS: js/config.js (must load first), then js/common.js. Page scripts under js/admin/ and js/student/.

## Run / dev

**Production API:** `https://favors-kitchen.onrender.com` (Render). Production frontend uses this automatically.

**Local API** (only needed when developing the backend, or when serving the frontend from localhost without a meta override):

```bash
cd backend
source .venv/bin/activate
uvicorn main:app --reload

Local API: http://127.0.0.1:8000 — docs at /docs.

Frontend is static — no build. Serve frontend/ over HTTP (e.g. Live Server on 5500), not file://.

frontend/js/config.js branches on hostname:

localhost / 127.0.0.1 → http://127.0.0.1:8000 (does not use Render)
anything else → https://favors-kitchen.onrender.com