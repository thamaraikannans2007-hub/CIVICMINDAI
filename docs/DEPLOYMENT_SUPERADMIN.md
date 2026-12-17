# Super Admin bootstrap and production login

This document covers the only account that is initialised by the deployment itself:
the designated **Super Admin**. It never creates, resets or deletes any other user.

## 1. Why the Government Officer login said "Incorrect email or password"

`OfficerLoginSerializer` authenticates through Django's `authenticate()`, which only
accepts the **exact email + the exact stored password hash**. Nothing in the app or in
the deployment ever created or repaired the designated administrator, so the message
was accurate: the row being read did not hold a password that matched the one typed.

The three causes, all of which `ensure_superadmin` now removes:

| Cause | What was happening |
| --- | --- |
| Account missing | `build.sh` ran `migrate` but never created an administrator, so a fresh Render Postgres had no Super Admin at all. |
| Password never hashed | A row inserted without `set_password()` stores an unusable hash; `check_password()` can never succeed. |
| Wrong role / inactive | The row existed as `CITIZEN`/`OFFICER`, or with `is_active=False`. |

The login code path itself is unchanged and still enforces role separation: a citizen
is rejected with *"This portal is not available for your account type."*, never signed in.

## 2. The command

```bash
python manage.py ensure_superadmin
```

Idempotent. It reads credentials from the environment, creates the account if it is
missing, and repairs the designated account if it already exists:

- `role = SUPER_ADMIN`
- `is_active = True`
- `is_staff = True`
- `is_superuser = True`
- password written with `set_password()` (never plaintext, never logged)
- `officer_id` generated as `SADM-####` when blank

Safety guarantees:

- Matched by email (case-insensitive); never creates a duplicate.
- Touches **only** the designated email. Every other account is left untouched.
- Never deletes a user and never runs a reset or flush.
- An already-correct password is **not** re-hashed, so repeated runs are byte-identical.
- Without `BOOTSTRAP_SUPERADMIN_EMAIL` it fails loudly with a `CommandError`.

## 3. Environment variables (set these in the Render dashboard)

| Variable | Required | Value |
| --- | --- | --- |
| `BOOTSTRAP_SUPERADMIN_ENABLED` | yes | `true` — anything else skips the command |
| `BOOTSTRAP_SUPERADMIN_EMAIL` | yes | the administrator's sign-in email |
| `BOOTSTRAP_SUPERADMIN_PASSWORD` | on first deploy | the administrator's password |
| `BOOTSTRAP_SUPERADMIN_NAME` | no | display name, defaults to `Civic Mind Super Admin` |
| `BOOTSTRAP_SUPERADMIN_ROTATE_PASSWORD` | no | `true` forces the password above to be re-applied |

`BOOTSTRAP_SUPERADMIN_PASSWORD` is declared `sync: false` in `render.yaml`, so it is
never committed. Set it with **Environment → Add Environment Variable** in Render.

## 4. Deployment order

`build.sh` (Render build):

1. install dependencies
2. `collectstatic`
3. **`migrate`** — connects to the production PostgreSQL and applies migrations
4. **`ensure_departments`** — creates missing standard departments for officer registration
5. **`ensure_superadmin`** — runs after the `accounts` table exists
6. `setup_pgvector`, model training, embedding backfill

`render-start.sh` (Render start):

1. **`ensure_superadmin`** again — idempotent, and still runs when Render reuses a
   cached build or restarts the service without rebuilding
2. `exec daphne -b 0.0.0.0 -p $PORT config.asgi:application`

A failure inside `build.sh` fails the deploy, so a misconfiguration is visible in the
build log instead of shipping a portal nobody can enter. In `render-start.sh` the
command logs `ERROR: ensure_superadmin failed ...` and the API keeps serving, so a
transient database blip at boot does not take the site down.

Both scripts use the same `DB_*` variables, so they always target the production
PostgreSQL database (`DB_ENGINE=postgres` in `render.yaml`).

## 5. Keeping a password you chose in the app

The bootstrap value is authoritative while it is set. To keep a password changed
through **Profile → Change password**:

1. Change the password in the app.
2. Clear `BOOTSTRAP_SUPERADMIN_PASSWORD` in Render (leave the email and `ENABLED=true`).

From then on the command only enforces role and flags and never touches the stored
password. To recover access later, set a new `BOOTSTRAP_SUPERADMIN_PASSWORD` and
redeploy — that is the documented lockout recovery path.

## 6. Verifying a deployment

```bash
# Build/start logs should contain exactly this line (never a password):
#   Bootstrap Super Admin created: admin@example.gov (role=SUPER_ADMIN, active=True, ...)

curl -s -X POST https://<service>.onrender.com/api/auth/officer/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.gov","password":"<the password>"}'
```

A successful response contains `"success": true`, an `access` and `refresh` JWT, and
`"role": "SUPER_ADMIN"` in the returned user, which is what the admin panel uses to
show the Super Admin sections.

Locally, `python scripts/verify_superadmin.py` (run from `backend/`) repeats the whole
guarantee against the configured database — create, sign in, wrong password rejected,
re-run without a duplicate or re-hash, rotated password — then removes its scratch
account.
