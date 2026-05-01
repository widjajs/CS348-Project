# Deployment — Google Cloud Platform

This guide deploys the project to **Google App Engine Standard** (Python
3.12 runtime) with **Cloud SQL Postgres** as the database, using the
$300 GCP Free Trial credit. App Engine Standard's F1 instance class is
free-tier eligible (28 instance-hours per day) and Cloud SQL's smallest
shared-core tier (`db-f1-micro`) is the cheapest Postgres option, so
total burn against the trial credit is small.

> **Security note (per the project FAQ #3).** Some students' MySQL
> instances on GCP have been compromised in past semesters. Mitigations
> applied below: Cloud SQL is reached only via the **Cloud SQL Auth
> Proxy** (no public IP exposure), database passwords are not committed
> to source control (real `app.yaml` is `.gitignore`d), and a strong,
> randomly-generated password is used for both the `postgres` superuser
> and the application's database user.

---

## Architecture

```
  Browser  ──HTTPS──▶  App Engine Standard  ──Unix socket──▶  Cloud SQL
                       (cs348project Django,                  (Postgres
                        F1, scales to zero)                   db-f1-micro)
```

- **App Engine Standard** runs the Django app (`gunicorn` entrypoint
  defined in `app.yaml`).
- **Cloud SQL Auth Proxy** is wired in by App Engine via
  `beta_settings.cloud_sql_instances`; the database is reached at the
  Unix socket `/cloudsql/<INSTANCE_CONNECTION_NAME>` so it is never
  exposed on the public internet.
- **Static files** (admin CSS, etc.) are served directly from App
  Engine's edge via the `handlers` block in `app.yaml`.

---

## One-time setup (do these once per machine)

### 1. Install the gcloud CLI

```bash
# Linux (per https://cloud.google.com/sdk/docs/install)
curl -sSL https://sdk.cloud.google.com | bash
exec -l $SHELL
gcloud --version
```

### 2. Sign in and create / pick a project

```bash
gcloud auth login

# Either pick an existing project or create one. Project IDs are global
# and immutable; pick something memorable.
gcloud projects create cs348-saw05 --name="CS348 Stage 3"
gcloud config set project cs348-saw05

# Link a billing account (required even for free-tier-only usage).
# In the console: https://console.cloud.google.com/billing/linkedaccount
```

### 3. Enable the APIs we need

```bash
gcloud services enable \
  appengine.googleapis.com \
  sqladmin.googleapis.com \
  cloudbuild.googleapis.com
```

### 4. Create the App Engine application (region is permanent)

```bash
gcloud app create --region=us-central
```

(`us-central` works in App Engine; we'll use the matching `us-central1`
for Cloud SQL below.)

---

## Provision Cloud SQL (Postgres)

### 5. Create the smallest available Postgres instance

```bash
gcloud sql instances create cs348db \
  --database-version=POSTGRES_15 \
  --tier=db-f1-micro \
  --region=us-central1 \
  --storage-size=10GB \
  --storage-type=HDD \
  --no-assign-ip
```

- `--tier=db-f1-micro` is the smallest shared-core tier (cheapest).
- `--storage-type=HDD` is cheaper than SSD and fine for this workload.
- `--no-assign-ip` keeps the instance off the public internet — App
  Engine still reaches it via the Cloud SQL Auth Proxy socket.

This step takes a few minutes. While it runs, set the `postgres`
superuser password:

```bash
gcloud sql users set-password postgres \
  --instance=cs348db \
  --password='<STRONG-ROOT-PASSWORD>'
```

### 6. Create the application database and user

```bash
gcloud sql databases create cs348 --instance=cs348db

gcloud sql users create cs348user \
  --instance=cs348db \
  --password='<STRONG-APP-PASSWORD>'
```

### 7. Get the instance connection name

You'll need this string in `app.yaml` (format
`PROJECT:REGION:INSTANCE`).

```bash
gcloud sql instances describe cs348db --format='value(connectionName)'
# example output: cs348-saw05:us-central1:cs348db
```

---

## Configure the project for deployment

### 8. Copy the `app.yaml` template and fill it in

```bash
cp app.yaml.example app.yaml
```

Edit `app.yaml` and replace every `<REPLACE-ME>`:

| Placeholder | Source |
|---|---|
| `SECRET_KEY` | Generate with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `ALLOWED_HOSTS` | `<PROJECT_ID>.<REGION>.r.appspot.com` (e.g. `cs348-saw05.uc.r.appspot.com`) |
| `CSRF_TRUSTED_ORIGINS` | Same host as above, prefixed with `https://` |
| `DB_PASSWORD` | The `cs348user` password from step 6 |
| `DB_HOST` | `/cloudsql/` + the connection name from step 7 |
| `cloud_sql_instances` | The connection name from step 7 (no `/cloudsql/` prefix here) |

Real `app.yaml` is in `.gitignore` so secrets never enter source control.

### 9. Run database migrations against Cloud SQL

App Engine Standard cannot run `manage.py` commands directly, so run
migrations from your local machine through the **Cloud SQL Auth Proxy**.

```bash
# Download the proxy (one-time):
curl -o cloud-sql-proxy \
  https://storage.googleapis.com/cloud-sql-connectors/cloud-sql-proxy/v2.11.0/cloud-sql-proxy.linux.amd64
chmod +x cloud-sql-proxy

# Start the proxy in one terminal — it tunnels Postgres to localhost:5432:
./cloud-sql-proxy --port 5432 cs348-saw05:us-central1:cs348db

# In another terminal, run migrations against the proxy:
DB_ENGINE=django.db.backends.postgresql \
DB_NAME=cs348 \
DB_USER=cs348user \
DB_PASSWORD='<STRONG-APP-PASSWORD>' \
DB_HOST=127.0.0.1 \
DB_PORT=5432 \
python manage.py migrate

# Optional: seed the database so the live demo has data to show.
DB_ENGINE=django.db.backends.postgresql \
DB_NAME=cs348 DB_USER=cs348user \
DB_PASSWORD='<STRONG-APP-PASSWORD>' \
DB_HOST=127.0.0.1 DB_PORT=5432 \
python manage.py seed
```

Stop the proxy (Ctrl-C) when migrations finish.

### 10. Collect static files

App Engine's static handler serves whatever is in the `static/`
directory at deploy time, so we need to bake the admin CSS/JS into it
before deploying:

```bash
DEBUG=False python manage.py collectstatic --noinput
```

---

## Deploy

### 11. Deploy to App Engine

```bash
gcloud app deploy
```

Confirm with `Y` when prompted. First deploy takes 3–5 minutes; later
deploys are faster.

### 12. Open the live site

```bash
gcloud app browse
# or visit https://<PROJECT_ID>.<REGION>.r.appspot.com directly
```

---

## Verify it's running

A short checklist for the demo / TA:

1. **Site loads.** Visit `https://<PROJECT_ID>.<REGION>.r.appspot.com/orders/`.
   The order list page should render.
2. **CRUD works against Postgres.** Create a new order through the UI,
   confirm it appears on `/orders/`, edit it, delete it.
3. **Report works.** Visit `/report/` and apply the status + date-range
   filters — both filters working confirms the composite index migration
   was applied to Cloud SQL.
4. **Logs are clean.**
   ```bash
   gcloud app logs tail -s default
   ```
   Should show successful `200` responses with no traceback.
5. **App Engine sees the database.**
   ```bash
   gcloud sql operations list --instance=cs348db --limit=5
   ```
   The CREATE DATABASE + migration operations should be present.
6. **Print the live URL during the demo.**
   ```bash
   APP_URL=https://<PROJECT_ID>.<REGION>.r.appspot.com \
   python manage.py demo_stage3
   ```
   The Stage 3 demo command prints the URL in its footer.

---

## Cost & teardown (per the PDF: "delete instances and data after grading")

The PDF requires deletion of all cloud resources after the grading
window closes (after 11:59pm 5/15/2026). Run the following to remove
everything:

```bash
# Cloud SQL — billed continuously, delete first.
gcloud sql instances delete cs348db --quiet

# App Engine apps cannot be deleted, only disabled.
gcloud app versions list                       # list versions
gcloud app versions stop <VERSION>             # stop traffic
# Optional: shut the whole App Engine app down
gcloud app update --no-serving-status

# Disable the project itself if you don't need it anymore.
gcloud projects delete cs348-saw05
```

Verify in the billing dashboard that no resources are still accruing
charges:
<https://console.cloud.google.com/billing>

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `502 Bad Gateway` on first request | App Engine cold start; Cloud SQL Auth Proxy hasn't connected yet | Refresh after ~10s; check `gcloud app logs tail -s default` |
| `OperationalError: could not connect to server` | `DB_HOST` doesn't match `/cloudsql/<connection-name>` exactly | Re-run `gcloud sql instances describe cs348db --format='value(connectionName)'` and copy verbatim |
| `403 CSRF verification failed` on POST | `CSRF_TRUSTED_ORIGINS` missing the App Engine hostname | Add `https://<host>` to that env var in `app.yaml`, redeploy |
| Static files 404 | `collectstatic` skipped before deploy | `DEBUG=False python manage.py collectstatic --noinput && gcloud app deploy` |
| Migrations didn't apply | Skipped step 9 | Start the Cloud SQL Auth Proxy and run `python manage.py migrate` against `127.0.0.1:5432` |
