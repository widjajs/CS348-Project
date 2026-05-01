# AI Usage

## Tools used

- **Claude Code** (Anthropic, model: Claude Opus 4.7) — used as a
  command-line coding assistant for scaffolding, code review, and
  documentation drafting.

No other AI tools were used.

## Tasks the AI assisted with

| # | Area | What the AI produced |
|---|------|----------------------|
| 1 | Django models | Boilerplate for `Category`, `Drink`, `Topping`, `Customer`, `Order`, `OrderItem` in `myapp/models.py`, including `Meta.indexes` and the cascade `on_delete` choices. |
| 2 | Migrations | Initial migration `0001_initial.py` and the Stage-3 composite-index migration `0002_order_order_status_date_idx.py`. |
| 3 | Testing Views & report query | `myapp/views.py` order CRUD and the report's `Count` / `Sum` / `Avg` aggregations and top-N drinks/toppings queries. |
| 4 | Templates | First drafts of the four templates in `myapp/templates/myapp/`. |

## How AI output was verified

Every AI-generated piece was run, inspected, or cross-checked before being
kept:

- **Models / migrations** — `python manage.py makemigrations` and
  `python manage.py migrate` were run locally; the resulting schema was
  inspected with the demo command's `sqlite_master` query (Section 2a)
  to confirm every documented index actually exists in the database.
- **Views** — exercised manually through the running dev server: created,
  edited, and deleted orders; ran the report with combinations of the
  status / category / date-range filters and confirmed the rendered
  numbers matched the underlying data.
- **Indexes** — `EXPLAIN QUERY PLAN` output (Section 2c of the demo
  command) was inspected to confirm the planner picks the composite
  `order_status_date_idx` index for the report's combined filter, not a
  table scan.
- **Transactions / concurrency** — the threaded demo in Section 3 of the
  demo command was run repeatedly. The UNSAFE path consistently produces
  lost updates (final total < 5.00 after five `+1` threads); the SAFE
  path consistently lands on exactly 5.00. This proves the
  `transaction.atomic()` + `F()` combination behaves as expected.
- **SQL injection claims** — the demo's malicious input string is fed
  through both an ORM filter and a raw `cursor.execute()` call, and the
  driver-bound SQL is printed; the `myapp_order` row count is checked
  before and after to confirm no `DROP TABLE` ever runs.
- **Deployment guide** — every command in `DEPLOYMENT.md` was
  cross-checked against the **official** documentation rather than just
  trusting AI output:
  - Django on App Engine standard:
    https://cloud.google.com/python/django/appengine
  - Connecting Django to Cloud SQL (Postgres):
    https://cloud.google.com/sql/docs/postgres/connect-app-engine-standard
  - `app.yaml` reference for Python runtimes:
    https://cloud.google.com/appengine/docs/standard/python3/config/appref

## Things I did NOT use AI for

- The choice of which database to use (SQLite locally, Postgres in the
  cloud) and the choice of READ COMMITTED isolation in Postgres — those
  were my decisions, justified in `DATABASE_DESIGN.md` and Section 3 of
  the demo command.
- The choice to add the composite `(status, order_date)` index — driven
  by inspecting the actual report query in `views.py:report` and noticing
  that the two filters are usually applied together.

## Responsibility

I am the author of this submission. I have reviewed every line of code
and documentation in this repository, can explain why each choice was
made, and accept full responsibility for the correctness, security, and
academic integrity of the work.
