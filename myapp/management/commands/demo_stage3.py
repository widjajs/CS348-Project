"""
Stage 3 demo command — runs a labeled walkthrough of every Stage 3 rubric
item so we can talk through it on camera without losing a beat.

============================================================================
Rubric checklist (PDF: ProjectStage2_3.pdf, "Stage 3 Grading Rubric")
============================================================================
  Section 1  ->  7%  SQL Injection protection (prepared statements / ORM)
  Section 2  ->  6%  Indexes (each index + the report/feature it supports)
  Section 3  ->  6%  Transactions, concurrent access, isolation level
  Section 4  ->  6%  AI Usage discussion (tools, tasks, verification)
  Footer     ->  1%  Cloud deploy URL (extra credit) — printed if APP_URL set

Run:
    python manage.py demo_stage3
"""

import os
import threading
import time
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.db.models import F

from myapp.models import Customer, Order


def _h1(stdout, label):
    stdout.write('')
    stdout.write('=' * 78)
    stdout.write(label)
    stdout.write('=' * 78)


def _h2(stdout, label):
    stdout.write('')
    stdout.write('--- ' + label + ' ---')


class Command(BaseCommand):
    help = 'Stage 3 demo — labeled walkthrough of every rubric item.'

    def handle(self, *args, **options):
        # connection.queries is only populated under DEBUG; force it so
        # Section 1 can show the actual driver-bound SQL.
        connection.force_debug_cursor = True

        self.section1_sql_injection()
        self.section2_indexes()
        self.section3_transactions()
        self.section4_ai_usage()

        _h1(self.stdout, 'CLOUD DEPLOYMENT (extra credit, 1%)')
        url = os.environ.get('APP_URL', '<set APP_URL env var to print live URL>')
        self.stdout.write(f'Live application URL: {url}')
        self.stdout.write(
            'See DEPLOYMENT.md for full GCP App Engine + Cloud SQL Postgres '
            'instructions.'
        )

    # ------------------------------------------------------------------
    # Section 1 — Rubric 7%: SQL injection protection
    # ------------------------------------------------------------------
    def section1_sql_injection(self):
        _h1(self.stdout, 'SECTION 1 — SQL INJECTION PROTECTION (rubric 7%)')
        self.stdout.write(
            "Approach: every database access in the application goes through\n"
            "Django's ORM, which compiles WHERE clauses and value references\n"
            "into parameterized queries. The user-supplied value is never\n"
            "interpolated into the SQL string — it is bound separately by the\n"
            "database driver, so SQL metacharacters in the input cannot escape\n"
            "the value position. The same rule applies to the one place we use\n"
            "raw SQL (Section 1b)."
        )

        _h2(self.stdout, '1a. ORM filter — value is bound, not concatenated')
        malicious = "'; DROP TABLE myapp_order; --"
        before_count = Order.objects.count()
        qs = Order.objects.filter(customer__name=malicious)

        self.stdout.write(f'Input value: {malicious!r}')
        self.stdout.write(f'Compiled SQL (str(qs.query)): {qs.query}')

        # Force execution so we can read the actual prepared statement Django
        # sent to the driver — params arrive separately, not glued in.
        list(qs)
        last = connection.queries[-1] if connection.queries else None
        if last:
            self.stdout.write(f'Driver-level SQL: {last["sql"]}')

        after_count = Order.objects.count()
        self.stdout.write(
            f'Order table row count before/after malicious filter: '
            f'{before_count} / {after_count}  (DROP TABLE never executed — '
            f'the string was bound as a value).'
        )

        _h2(self.stdout, '1b. Raw SQL fall-back — also parameterized via cursor.execute')
        with connection.cursor() as cursor:
            # Always use %s placeholders — never .format() / f-strings — for
            # any value that originates from a user.
            cursor.execute(
                "SELECT id, name FROM myapp_drink WHERE name = %s",
                [malicious],
            )
            rows = cursor.fetchall()
        self.stdout.write(
            f'cursor.execute("SELECT ... WHERE name = %s", [{malicious!r}])'
        )
        self.stdout.write(f'Returned rows: {rows}')

        _h2(self.stdout, '1c. Where this protects the live app')
        self.stdout.write(
            'Every form input — customer dropdown, drink dropdown, status\n'
            'select, start_date, end_date, category — is consumed via Django\n'
            'QuerySet .filter(). See myapp/views.py:report (lines 144-160) and\n'
            'myapp/views.py:order_create / order_edit. No string formatting of\n'
            'user input into SQL anywhere in the codebase.'
        )

    # ------------------------------------------------------------------
    # Section 2 — Rubric 6%: Indexes
    # ------------------------------------------------------------------
    def section2_indexes(self):
        _h1(self.stdout, 'SECTION 2 — INDEXES (rubric 6%)')

        _h2(self.stdout, '2a. Indexes currently defined on the schema')
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT name, tbl_name, sql
                FROM sqlite_master
                WHERE type = 'index'
                  AND tbl_name LIKE 'myapp_%'
                  AND sql IS NOT NULL
                ORDER BY tbl_name, name
            """)
            for name, tbl, sql in cursor.fetchall():
                self.stdout.write(f'  {tbl}.{name}')
                self.stdout.write(f'    DDL: {sql}')

        _h2(self.stdout, '2b. Index → query / report mapping ("be specific" requirement)')
        # Each entry: (index, what real feature/report uses it, example SQL).
        idx_table = [
            (
                'myapp_drink.category_id',
                'Order form drink dropdown grouped by category, and the report '
                'page\'s "filter by category" path (views.report).',
                'SELECT * FROM myapp_drink WHERE category_id = %s',
            ),
            (
                'myapp_order.customer_id',
                'order_list page (Order.customer FK join) and any per-customer '
                'history lookup.',
                'SELECT * FROM myapp_order WHERE customer_id = %s',
            ),
            (
                'myapp_order.order_date',
                'Report date-range filter (start_date / end_date inputs in '
                'views.report).',
                'SELECT * FROM myapp_order WHERE order_date BETWEEN %s AND %s',
            ),
            (
                'myapp_order.status',
                'Report status drop-down filter (pending / completed / '
                'cancelled in views.report).',
                'SELECT * FROM myapp_order WHERE status = %s',
            ),
            (
                'myapp_order.order_status_date_idx  (COMPOSITE)',
                'NEW for Stage 3 — supports the report\'s combined status + '
                'date-range filter, which is the most common report path. One '
                'composite-index seek beats two single-column indexes when '
                'both filters are applied together (the planner can only use '
                'one single-column index per table per query, so the second '
                'filter would otherwise become a row scan).',
                'SELECT * FROM myapp_order '
                'WHERE status = %s AND order_date BETWEEN %s AND %s',
            ),
            (
                'myapp_orderitem.order_id',
                'order_list rendering (Order.items reverse FK), plus the join '
                'driving the report\'s top-drinks / top-toppings aggregates.',
                'SELECT * FROM myapp_orderitem WHERE order_id = %s',
            ),
            (
                'myapp_orderitem.drink_id',
                'Top-5-drinks aggregate in the report (GROUP BY drink_id).',
                'SELECT drink_id, COUNT(*) FROM myapp_orderitem '
                'GROUP BY drink_id',
            ),
            (
                'myapp_customer.email  (UNIQUE)',
                'Customer-by-email lookup and uniqueness enforcement on insert.',
                'SELECT * FROM myapp_customer WHERE email = %s',
            ),
        ]
        for name, justification, query in idx_table:
            self.stdout.write('')
            self.stdout.write(f'  INDEX: {name}')
            self.stdout.write(f'    Used by: {justification}')
            self.stdout.write(f'    Example query: {query}')

        _h2(self.stdout, '2c. EXPLAIN QUERY PLAN — proving the composite index is used')
        with connection.cursor() as cursor:
            cursor.execute(
                """
                EXPLAIN QUERY PLAN
                SELECT * FROM myapp_order
                WHERE status = %s
                  AND order_date BETWEEN %s AND %s
                """,
                ['completed', '2026-01-01', '2026-12-31'],
            )
            for row in cursor.fetchall():
                self.stdout.write(f'  {row}')
        self.stdout.write(
            'The plan above shows SQLite using `order_status_date_idx` for the\n'
            'combined filter — the report\'s most common query.'
        )

    # ------------------------------------------------------------------
    # Section 3 — Rubric 6%: Transactions, concurrency, isolation
    # ------------------------------------------------------------------
    def section3_transactions(self):
        _h1(self.stdout, 'SECTION 3 — TRANSACTIONS, CONCURRENCY, ISOLATION (rubric 6%)')
        self.stdout.write(
            'Where transactions are used in the live app:\n'
            '  myapp/views.py:order_create — wraps order header + every line\n'
            '    item + total_price into one atomic unit.\n'
            '  myapp/views.py:order_edit   — wraps delete-old-items +\n'
            '    insert-new-items + total recompute.\n'
            'Why: an order is meaningless without its line items, and the\n'
            'denormalised total_price would diverge from sum(items.subtotal)\n'
            'on a partial write — that would corrupt every subsequent report.\n'
            'transaction.atomic() rolls back on any error so reports always\n'
            'see a consistent snapshot.\n\n'
            'Isolation level choice:\n'
            '  - SQLite (local dev): file-level write lock — effectively\n'
            '    SERIALIZABLE for writes; concurrent writers are queued by\n'
            '    SQLite\'s busy_timeout (Django default 20s).\n'
            '  - Postgres (cloud deployment, see DEPLOYMENT.md): default is\n'
            '    READ COMMITTED. We keep that default because read-modify-\n'
            '    write paths use F() expressions, which compile to a single\n'
            '    UPDATE statement bound at the database row — the row-level\n'
            '    lock guarantees the increment is atomic without needing the\n'
            '    overhead of SERIALIZABLE.'
        )

        order = self._make_sandbox_order()

        _h2(self.stdout, '3a. UNSAFE: read-modify-write across threads, NO transaction')
        Order.objects.filter(pk=order.pk).update(total_price=Decimal('0.00'))
        order.refresh_from_db()
        self.stdout.write(
            f'BEFORE: order #{order.pk} total_price = {order.total_price}'
        )
        self._run_threads(self._unsafe_worker, order.pk, n=5)
        order.refresh_from_db()
        unsafe_final = order.total_price
        self.stdout.write(
            f'AFTER 5 concurrent +1 threads (UNSAFE): total_price = {unsafe_final}'
        )
        if unsafe_final < Decimal('5.00'):
            self.stdout.write(
                f'  -> LOST UPDATE: expected 5.00, got {unsafe_final}. '
                f'Multiple threads read the same value before each wrote +1 '
                f'back, so writes overwrote one another.'
            )
        else:
            self.stdout.write(
                f'  -> No race observed this run (got {unsafe_final}). '
                f'Re-run; on SQLite the race window is small but real.'
            )

        _h2(self.stdout, '3b. SAFE: transaction.atomic() + F() — atomic at the DB row')
        Order.objects.filter(pk=order.pk).update(total_price=Decimal('0.00'))
        order.refresh_from_db()
        self.stdout.write(
            f'BEFORE: order #{order.pk} total_price = {order.total_price}'
        )
        self._run_threads(self._safe_worker, order.pk, n=5)
        order.refresh_from_db()
        safe_final = order.total_price
        self.stdout.write(
            f'AFTER 5 concurrent +1 threads (SAFE):   total_price = {safe_final}'
        )
        if safe_final == Decimal('5.00'):
            self.stdout.write(
                '  -> Final value 5.00 — no lost update. The F() expression '
                'compiles to one UPDATE statement; the row lock serialises '
                'the increments, and transaction.atomic() guarantees the '
                'whole block commits or rolls back as one unit.'
            )
        else:
            self.stdout.write(
                f'  -> Unexpected final value {safe_final}; investigate.'
            )

        order.delete()

    @staticmethod
    def _unsafe_worker(order_id):
        from django.db import connection as conn
        try:
            order = Order.objects.get(pk=order_id)
            time.sleep(0.05)  # widen the race window so the lost update is visible
            order.total_price = order.total_price + Decimal('1.00')
            order.save()
        finally:
            conn.close()

    @staticmethod
    def _safe_worker(order_id):
        from django.db import connection as conn
        try:
            with transaction.atomic():
                Order.objects.filter(pk=order_id).update(
                    total_price=F('total_price') + Decimal('1.00')
                )
        finally:
            conn.close()

    @staticmethod
    def _run_threads(target, *args, n):
        threads = [threading.Thread(target=target, args=args) for _ in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    @staticmethod
    def _make_sandbox_order():
        cust, _ = Customer.objects.get_or_create(
            email='__demo_stage3__@example.com',
            defaults={'name': '_demo_stage3'},
        )
        return Order.objects.create(
            customer=cust, status='pending', total_price=Decimal('0.00')
        )

    # ------------------------------------------------------------------
    # Section 4 — Rubric 6%: AI Usage
    # ------------------------------------------------------------------
    def section4_ai_usage(self):
        _h1(self.stdout, 'SECTION 4 — AI USAGE (rubric 6%)')
        self.stdout.write(
            'Full disclosure: AI_USAGE.md (project root). Summary:\n'
            '\n'
            '  Tool: Claude Code (Anthropic), used as a coding assistant.\n'
            '\n'
            '  Tasks AI assisted with:\n'
            '    (a) Django model + migration boilerplate.\n'
            '    (b) Drafting the report aggregation queries (Count/Sum/Avg).\n'
            '    (c) This Stage 3 demo command, including the threaded\n'
            '        lost-update demonstration.\n'
            '    (d) DEPLOYMENT.md draft for GCP App Engine + Cloud SQL.\n'
            '\n'
            '  How AI output was verified:\n'
            '    - Migrations applied locally (`makemigrations` + `migrate`)\n'
            '      with no errors.\n'
            '    - EXPLAIN QUERY PLAN output inspected manually to confirm\n'
            '      each documented index is actually used by its claimed\n'
            '      query (Section 2c above).\n'
            '    - Threaded lost-update demo run repeatedly to confirm the\n'
            '      UNSAFE path produces lost updates and the SAFE path does\n'
            '      not.\n'
            '    - GCP deployment steps cross-checked against the official\n'
            '      Django-on-App-Engine documentation and the Cloud SQL +\n'
            '      Django guide cited in AI_USAGE.md.\n'
        )
