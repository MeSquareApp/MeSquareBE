# Testing Guide

This document explains how the MeSquareBE test suite works and collects all
the commands you need to run it.

## Overview

The tests are **HTTP-level integration tests**: each test calls the real
FastAPI application through `TestClient`, hits the real PostgreSQL database
(a dedicated test database, never your dev data), and runs the full request
pipeline — routing, Pydantic validation, dependencies, SQLAlchemy queries —
against every endpoint.

The only thing that is faked is **Auth0**: the JWT signature verification is
swapped out for canned claims, so no network calls to Auth0 are made and no
real tokens are needed.

## Test files

| File | What it covers |
|---|---|
| `conftest.py` | Shared fixtures: test database bootstrap, table cleanup, auth faking (see below) |
| `test_m2_account.py` | `POST /users/me/create-m2-account` and `GET /users/me`: signup happy paths, role validation (`sex`/`dob` required for patient, rejected otherwise), admin 403, duplicate identity/email 409, unverified/missing email 403, 401 without token, 404 for unmapped identity |
| `test_patient_onboarding.py` | `PUT/GET /patients/me/profile`: onboarding form fills deferred attributes, partial updates leave other fields alone, validation errors, patient↔physician cross-role 403s |
| `test_physician_onboarding.py` | `PUT/GET /physicians/me/profile`: license/specialty fill, resubmitting own license allowed, blank license 422, duplicate license across physicians 409 |
| `test_chat.py` | Conversation CRUD + SSE message streaming with a mocked assistant bot: ownership scoping (404), message/citation persistence, server-built bot payload, history, guardrail events, rate limiting, idempotency (409), pagination |
| `test_config.py` | `Settings` helpers: CORS origin parsing/defaults and the `INTERNAL_API_KEY` → assistant bot header alias |
| `test_ml_engine_client.py` | ML Engine settings defaults/env overrides and `MLEngineClient` initialization (base URL slash stripping, injected values) |
| `test_twin_context.py` | `build_digital_twin_context` recognizes uppercase biomarker abbreviations (`HDL`, `GLU`, `RHR`) |
| `test_twin_endpoints.py` | `GET /patients/me/twin` and `POST /patients/me/twin/sync` with a faked ML Engine: auth 401/403, full state persistence, profile/record translation, compute-on-miss + cache, age gate 422, engine error mapping 504/503/502 |

## How the infrastructure works (`conftest.py`)

### 1. Test database isolation

Before any application module is imported, `conftest.py` reads
`DATABASE_URL` (from the environment or `.env`), appends `_test` to the
database name (e.g. `postgres` → `postgres_test`), and sets it back as the
`DATABASE_URL` environment variable. Because pydantic-settings gives
environment variables precedence over `.env`, the entire application
transparently runs against the test database. **Your development database
is never touched by the tests.**

On session start (once per `pytest` run), the `database` fixture:

1. Connects to the server's `postgres` maintenance database and runs
   `CREATE DATABASE` if the test database doesn't exist yet.
2. Runs `alembic upgrade head` against it — the full migration chain
   (this also acts as a replayability check: if a fresh database can't be
   built from the migrations, the test session fails).

Between every test, the `clean_tables` fixture truncates all tables
(`TRUNCATE ... RESTART IDENTITY CASCADE`), so tests are order-independent
and each one starts from an empty database.

### 2. Faking authentication

The `verify_auth0_token` dependency (the one every protected endpoint uses)
is overridden via `app.dependency_overrides` with a dictionary of canned
claims. The `auth` fixture returns a factory so each test can pick its
identity:

```python
def test_something(auth):
    c = auth()                          # default verified user (janedoe@test.com)
    c = auth(sub="auth0|doc-1", email="doc@test.com")   # a different identity
    c = auth(email_verified=False)      # unverified email -> 403 on signup
    c = auth(email=None)                # missing email claim -> 403 on signup
```

The fake claims include everything the endpoints read:

- `iss` / `sub` — the Auth0 issuer and subject (identity)
- `https://mesquared.app/claims/email` — the verified email
- `https://mesquared.app/claims/email_verified` — the verification flag

Because the override happens at the `verify_auth0_token` level, everything
*downstream* is still fully exercised: `verified_identity`,
`get_current_user`, `get_current_patient`, `get_current_physician`, and all
the role checks.

The plain `client` fixture (no override) produces genuinely unauthenticated
requests, which is how the 401 "Not authenticated" path is tested.

### 3. Reusable flow fixtures

`test_patient_onboarding.py` and `test_physician_onboarding.py` each define
a fixture (`patient_client` / `physician_client`) that creates an account
first and returns an authenticated client — the state a user is in right
after signup, before completing onboarding. Copy this pattern when testing
endpoints that require an account to exist.

## Running the tests

All commands are run from the project root. The only prerequisite is that
your PostgreSQL server (Docker) is running.

### Basic commands

```bash
uv run pytest                     # run the whole suite
uv run pytest -v                  # verbose: one line per test
uv run pytest -q                  # quiet: dots only
uv run pytest tests/test_m2_account.py          # one file
uv run pytest tests/test_m2_account.py::test_duplicate_email_conflict   # one test
```

### Selecting tests

```bash
uv run pytest -k duplicate                        # keyword match on test names
uv run pytest -k "duplicate and not license"      # boolean expressions
uv run pytest -k onboarding                      # matches file names too
uv run pytest tests/test_m2_account.py tests/test_physician_onboarding.py   # multiple files
```

### Debugging failures

```bash
uv run pytest -x                     # stop at the first failure
uv run pytest --lf                   # re-run only what failed last time
uv run pytest --ff                   # run failures first, then the rest
uv run pytest -s                     # show print() output (disable capture)
uv run pytest --pdb                  # drop into the debugger on failure
uv run pytest -v -s tests/test_m2_account.py::test_duplicate_email_conflict
```

On failure, pytest prints the assertion, the values that differed, and the
HTTP response body when a test uses the `resp.text` idiom in its assertion
message (e.g. `assert resp.status_code == 201, resp.text`).

### Speed

The first run of a session pays for the database bootstrap and migrations
(~10–40s). Subsequent runs only truncate tables between tests, which is
fast.

Do **not** install `pytest-xdist` for parallel execution without changes:
all tests share one database and truncate it between tests, so parallel
workers would destroy each other's state.


## Test catalog: execution steps and expected behavior

This section lists, for every current test file, how to run it and what each
test asserts. Prerequisites:

- PostgreSQL is reachable via `DATABASE_URL` (see `.env`).
- Commands are run from the project root (`MeSquareBE/`).
- Your shell must be using **this project's** virtual environment. If another
  project's venv is active (`VIRTUAL_ENV` points elsewhere, e.g.
  `MeSquareAssistantBot`), invoke the interpreter directly:
  `.venv/bin/python -m pytest ...`.

Run the entire suite (54 tests; ~3 minutes including the database bootstrap
and migrations on the first run):

```bash
uv run pytest tests/ -v
```

Expected final line:

```
================== 54 passed, 3 warnings in ...s ==================
```

Run one file or one test:

```bash
uv run pytest tests/test_chat.py -v
uv run pytest "tests/test_chat.py::test_create_and_list_conversations"
```

Every test is order-independent: `clean_tables` truncates all tables around
each test.

### `tests/test_chat.py` — conversations and SSE message streaming

Run: `uv run pytest tests/test_chat.py -v` (14 tests, all pass).

The assistant-bot HTTP call is replaced with canned SSE events (the
`fake_bot` fixture), so no live bot is needed. Base path: `/api/v1/conversations`.

| Test | Expected behavior |
|---|---|
| `test_chat_requires_authentication` | `GET /api/v1/conversations` without a token → **401**. |
| `test_create_and_list_conversations` | `POST` with empty body → **201**, title defaults to `"New conversation"`; `POST` with a title → **201**; `GET` list → **200** containing exactly both conversation ids. |
| `test_conversations_are_scoped_to_their_owner` | A second user who creates their own account sees `[]` — never another user's conversations. |
| `test_messages_reject_other_users_conversation` | Another user reading or streaming into someone else's conversation gets **404** (not 403, to prevent id probing). |
| `test_stream_persists_messages_and_citations` | `POST .../messages/stream` → **200**, `text/event-stream`; SSE events are `token, token, citations, done`; the bot payload is built server-side (query, conversation_id, empty history, twin context with normalized `sex: "female"`); both the user and assistant messages are persisted, with the assistant's citation (guideline source + section). |
| `test_history_is_loaded_server_side` | On the second message, the payload's `history` contains the first user + assistant messages in order. |
| `test_guardrail_events_are_recorded` | A `medication_prohibited` status event records a `guardrail_events` row `(medication_prohibited, query)` and still persists the early-exit reply as the assistant message. |
| `test_emergency_status_records_guardrail_event` | An `emergency` status records the guardrail event and persists the emergency notice text. |
| `test_bot_failure_emits_error_event` | When the bot raises `httpx.ConnectError`, the stream emits a single `error` event ("The assistant is unavailable...") and **no** assistant message is persisted. |
| `test_message_history_pagination` | After 3 streamed messages (6 rows): `limit=4` returns 4 messages plus `next_before_id`; the next page returns the remaining 2 with `next_before_id: null`; no id overlap. |
| `test_client_message_id_is_idempotent` | Reusing the same `client_message_id` → first request **200**, second **409**. |
| `test_stream_is_rate_limited` | 10 requests in a minute → **200** each; the 11th → **429**. |
| `test_rename_and_delete_conversation` | Blank title → **422**; renaming strips whitespace (`"  Lipid Plan  "` → `"Lipid Plan"`) → **200**; delete → **204** and the listing is empty (child messages/citations cleaned up). |
| `test_rename_and_delete_respect_ownership` | Another user patching/deleting someone else's conversation → **404** for both. |

### `tests/test_config.py` — configuration helpers

Run: `uv run pytest tests/test_config.py -v` (3 tests, all pass). Pure unit
tests — no database needed.

| Test | Expected behavior |
|---|---|
| `test_cors_origins_list_parses_comma_separated_origins` | `CORS_ORIGINS="http://localhost:8081, https://app.mesquared.com/ "` parses to `["http://localhost:8081", "https://app.mesquared.com"]` — whitespace stripped, trailing slash removed, empty entries dropped. |
| `test_cors_origins_list_defaults_to_local_dev` | With `CORS_ORIGINS` unset, `cors_origins_list` falls back to `["http://localhost:8081"]`. |
| `test_internal_api_key_alias_and_bot_header` | Setting `INTERNAL_API_KEY` also populates `settings.assistant_bot_api_key`, and `assistant_bot._bot_headers()` returns both `Accept: text/event-stream` and `X-Internal-API-Key`. |

### `tests/test_m2_account.py` — account creation and current user

Run: `uv run pytest tests/test_m2_account.py -v` (12 tests, all pass).

| Test | Expected behavior |
|---|---|
| `test_requires_bearer_token` | `GET /users/me` without a token → **401** with detail "Not authenticated". |
| `test_creates_patient_account_with_seeded_profile` | Patient signup → **201** with email/first/last/role; the patient row exists immediately with dob + sex seeded and every deferred onboarding field still null. |
| `test_creates_physician_account_with_empty_profile` | Physician signup → **201**; the physician profile row exists with null license and specialty. |
| `test_admin_self_registration_is_forbidden` | `role: "admin"` → **403** ("cannot be self-registered"). |
| `test_patient_requires_sex_and_dob` | Patient signup missing `sex` and/or `dob` → **422**. |
| `test_physician_rejects_sex_and_dob` | Physician signup that includes `sex` → **422**. |
| `test_duplicate_identity_conflict` | A second signup for the same Auth0 identity → **409** ("already linked"). |
| `test_duplicate_email_conflict` | The same email under a different Auth0 identity → **409** ("email already exists"). |
| `test_unverified_email_is_forbidden` | `email_verified=False` claim → **403**. |
| `test_missing_email_claim_is_forbidden` | No email claim in the token → **403**. |
| `test_get_me_returns_created_account` | `GET /users/me` after signup → **200** with the account's email. |
| `test_get_me_404_for_unmapped_identity` | A valid token whose identity has no account → **404**. |

### `tests/test_ml_engine_client.py` — ML Engine client and settings

Run: `uv run pytest tests/test_ml_engine_client.py -v` (4 tests, all pass).
Pure unit tests — no database needed.

| Test | Expected behavior |
|---|---|
| `test_settings_ml_engine_defaults` | Defaults: `ml_engine_url == "http://localhost:8000"` and `ml_engine_timeout_seconds == 15.0`. |
| `test_settings_ml_engine_env_overrides` | `ML_ENGINE_URL` / `ML_ENGINE_TIMEOUT_SECONDS` environment variables override the settings values. |
| `test_ml_engine_client_initializes_from_settings` | `MLEngineClient()` picks up the settings base URL (trailing slash stripped) and timeout. |
| `test_ml_engine_client_strips_trailing_slashes_on_base_url` | Explicit `base_url`/`timeout_seconds` win over settings; `"https://ml.example.com///"` normalizes to `"https://ml.example.com"`. |

### `tests/test_patient_onboarding.py` — patient profile onboarding

Run: `uv run pytest tests/test_patient_onboarding.py -v` (6 tests, all pass).

| Test | Expected behavior |
|---|---|
| `test_onboarding_form_fills_deferred_attributes` | `PUT /patients/me/profile` with onboarding fields → **200**; race, allergies, height, weight and smoking are saved; the seeded dob + sex are untouched. |
| `test_partial_update_leaves_other_fields_alone` | A second `PUT` that omits `race` keeps the previously saved race. |
| `test_get_profile_reflects_onboarding` | `GET /patients/me/profile` returns the saved race and region. |
| `test_negative_measurements_rejected` | `baseline_height_cm: -5` → **422**. |
| `test_patient_cannot_access_physician_endpoints` | A patient calling `PUT /physicians/me/profile` → **403** ("physician account is required"). |
| `test_physician_cannot_access_patient_endpoints` | A physician calling `PUT /patients/me/profile` → **403** ("patient account is required"). |

### `tests/test_physician_onboarding.py` — physician profile onboarding

Run: `uv run pytest tests/test_physician_onboarding.py -v` (4 tests, all pass).

| Test | Expected behavior |
|---|---|
| `test_onboarding_fills_license_and_specialty` | `PUT /physicians/me/profile` → **200**; license and specialty are saved and returned by `GET`. |
| `test_resubmitting_own_license_is_allowed` | Submitting the same license twice → **200** both times (no self-conflict). |
| `test_blank_license_rejected` | `medical_license_number: ""` → **422**. |
| `test_duplicate_license_across_physicians_conflict` | Two different physicians claiming the same license → **409** ("license number"). |

### `tests/test_twin_context.py` — twin context abbreviation matching

Run: `uv run pytest tests/test_twin_context.py -v` (1 test, passes).

| Test | Expected behavior |
|---|---|
| `test_twin_context_matches_uppercase_biomarker_abbreviations` | Seeds logs with uppercase abbreviations (`HDL`, `GLU`, `RHR`); `build_digital_twin_context` still maps them to the right fields: lab anchors `hdl == 58.0`, `fasting_glucose == 92.0`, and wearable `resting_heart_rate_avg_14d == 61.0`. |


### `tests/test_twin_endpoints.py` — twin endpoints and the sync pipeline

Run: `uv run pytest tests/test_twin_endpoints.py -v` (10 tests, all pass).

The ML Engine call is faked (`FakeClient` captures the outgoing payload and
returns a canned full twin state), so no live engine is needed.

| Test | Expected behavior |
|---|---|
| `test_twin_requires_authentication` | `GET /patients/me/twin` and `POST /patients/me/twin/sync` without a token → **401**. |
| `test_physician_cannot_access_twin` | A physician-role account gets **403** on both twin endpoints. |
| `test_sync_returns_full_state_including_risk` | `POST /patients/me/twin/sync` → **200**; the persisted state includes the risk block (`status: "generated"`, `total_cvd` result), predictions, `lab_prompt` and `input_hash`. |
| `test_sync_translates_profile_correctly` | The engine payload's profile is translated: `sex: "Male"`, `height_cm: 192`, `smoking: "never"`, `told_high_bp: 1`, `bp_meds: 0`, and race mapped to the required NHANES label `"Non-Hispanic Black"`. |
| `test_sync_normalizes_records` | `measurement_method: "visit_summary_upload"` → `"clinic_measurement"`; unit `"mL/min/1.73m^2"` → `"mL/min/1.73m2"` (caret dropped) so the engine accepts them. |
| `test_get_twin_computes_on_miss_then_reads_cache` | First `GET /patients/me/twin` (no cached row) computes and persists; a second `GET` returns the cached state without calling the engine. |
| `test_twin_rejects_unsupported_age` | A 10-year-old patient → **422** (forecasts are supported for ages 20–79). |
| `test_sync_maps_engine_errors[error0-504]` | `MLEngineTimeout` → **504**. |
| `test_sync_maps_engine_errors[error1-503]` | `MLEngineUnavailable` → **503**. |
| `test_sync_maps_engine_errors[error2-502]` | `MLEngineResponseError(422)` → **502**. |


## Writing new tests

1. **Decide what identity the test needs.** No account → `client`.
   Verified user → `auth()`. Multiple users → call `auth(...)` with
   different `sub`/`email` values (each call re-configures the override;
   the last call before a request is the one that applies).

2. **Create prerequisite state through the API**, the way real users would.
   The flow fixtures are the template:

   ```python
   @pytest.fixture
   def patient_client(auth):
       resp = auth().post(
           "/users/me/create-m2-account",
           json={
               "first_name": "Jane",
               "last_name": "Doe",
               "role": "patient",
               "sex": "Female",
               "dob": "2006-11-01",
           },
       )
       assert resp.status_code == 201, resp.text
       return auth()
   ```

3. **Assert status codes first, then the response body.** The
   `assert resp.status_code == 201, resp.text` pattern (note the `, resp.text`)
   makes failures show the actual error body instead of just "201 != 422".

4. **Test the failure paths too** — 401/403/404/409/422 are where most
   regressions hide.

## Troubleshooting

- **`ModuleNotFoundError: No module named 'app'`** — run pytest from the
  project root (`pythonpath = ["."]` is configured in `pyproject.toml`).
- **Connection errors** — make sure Docker/PostgreSQL is running and
  `DATABASE_URL` in `.env` is correct.
- **Migration failure on session start** — the test database is built by
  replaying the full Alembic chain, so a failure there means a migration is
  not replayable on a fresh database (a real bug, not a test problem).
- **Weird schema errors or stale columns in the test DB** — drop it; it is
  rebuilt from migrations on the next run:

  ```bash
  uv run python -c "
  import asyncio, os
  from pathlib import Path
  from urllib.parse import urlsplit, urlunsplit
  from dotenv import dotenv_values
  from sqlalchemy import text
  from sqlalchemy.ext.asyncio import create_async_engine

  root = Path('.').resolve()
  url = os.environ.get('DATABASE_URL') or dotenv_values(root / '.env').get('DATABASE_URL')
  parts = urlsplit(url)
  db_name = parts.path.strip('/').split('/')[0] + '_test'
  server = urlunsplit(parts._replace(path='/postgres'))

  async def main():
      engine = create_async_engine(server, isolation_level='AUTOCOMMIT')
      async with engine.connect() as conn:
          await conn.execute(text(f'DROP DATABASE IF EXISTS \"{db_name}\" WITH (FORCE)'))
      await engine.dispose()

  asyncio.run(main())
  "
  ```

## Manual / exploratory testing (with real Auth0)

When you want to exercise endpoints by hand on `/docs` or in Postman:

1. Get a real access token:
   - **Auth0 Dashboard → APIs → your API → Test tab** — copy the generated
     token (easiest), or
   - the token endpoint with the Password grant (`grant_type: "password"`,
     needs the grant enabled on your Auth0 application and an existing user).
2. In Swagger UI (`http://localhost:8000/docs`): click **Authorize**, paste
   the token (no "Bearer " prefix).
3. In Postman: collection → Authorization → Type: **Bearer Token** → paste.

Note: `POST /users/me/create-m2-account` additionally requires the custom
claims `https://mesquared.app/claims/email` and
`https://mesquared.app/claims/email_verified` in the token — make sure your
Auth0 action/rule adds them to access tokens, otherwise the endpoint
returns 403 even with a valid token.

