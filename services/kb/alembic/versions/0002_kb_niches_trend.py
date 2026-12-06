"""Add trend_label and top_terms to kb.niches; add kb.niche_gaps."""

from alembic import op

revision = "0002"
down_revision = "0001_kb"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE kb.niches ADD COLUMN IF NOT EXISTS trend_label text")
    op.execute("ALTER TABLE kb.niches ADD COLUMN IF NOT EXISTS top_terms jsonb NOT NULL DEFAULT '[]'")
    op.execute("""
        CREATE TABLE IF NOT EXISTS kb.niche_gaps (
            id text PRIMARY KEY,
            niche_a text NOT NULL REFERENCES kb.niches(id) ON DELETE CASCADE,
            niche_b text NOT NULL REFERENCES kb.niches(id) ON DELETE CASCADE,
            similarity double precision NOT NULL,
            detected_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (niche_a, niche_b)
        )
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS niche_gaps_detected_at_idx "
        "ON kb.niche_gaps (detected_at)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS kb.niche_gaps")
    op.execute("ALTER TABLE kb.niches DROP COLUMN IF EXISTS top_terms")
    op.execute("ALTER TABLE kb.niches DROP COLUMN IF EXISTS trend_label")
