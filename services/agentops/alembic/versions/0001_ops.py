"""Create ops schema tables: traces_index, run_budgets."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS ops.traces_index (
            run_id text NOT NULL,
            step_id text NOT NULL,
            agent text,
            kind text,
            tool text,
            tokens_in integer NOT NULL DEFAULT 0,
            tokens_out integer NOT NULL DEFAULT 0,
            cost_usd double precision NOT NULL DEFAULT 0,
            latency_ms double precision,
            retries integer NOT NULL DEFAULT 0,
            model text,
            cache_hit boolean NOT NULL DEFAULT false,
            error text,
            ts timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (run_id, step_id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS ops.run_summaries (
            run_id text PRIMARY KEY,
            status text NOT NULL DEFAULT 'running',
            steps integer NOT NULL DEFAULT 0,
            total_tokens integer NOT NULL DEFAULT 0,
            total_cost_usd double precision NOT NULL DEFAULT 0,
            started_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz,
            error text
        )
    """)
    for stmt in (
        "CREATE INDEX IF NOT EXISTS ix_traces_index_run_id_ts ON ops.traces_index (run_id, ts)",
        "CREATE INDEX IF NOT EXISTS ix_traces_index_agent ON ops.traces_index (agent)",
        "CREATE INDEX IF NOT EXISTS ix_run_summaries_status_started_at ON ops.run_summaries (status, started_at)",
    ):
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.traces_index")
    op.execute("DROP TABLE IF EXISTS ops.run_summaries")
