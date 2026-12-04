"""Create cards, provenance, chunks, niche statistics and ingestion audit tables."""

from alembic import op

revision = "0001_kb"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE kb.niches (
            id text PRIMARY KEY, name text NOT NULL UNIQUE,
            size integer NOT NULL DEFAULT 0, trend_slope double precision
        )
    """)
    op.execute("""
        CREATE TABLE kb.cards (
            id text PRIMARY KEY CHECK (id ~ '^card_[0-9a-f]{8}$'),
            name text NOT NULL, one_liner text NOT NULL, problem text, customer text,
            niche text REFERENCES kb.niches(id), niche_tags jsonb NOT NULL DEFAULT '[]',
            stage text, funding_usd numeric, source text NOT NULL, url text NOT NULL,
            canonical_url text NOT NULL UNIQUE, published_at timestamptz,
            fetched_at timestamptz NOT NULL, text text NOT NULL,
            kind text NOT NULL CHECK (kind IN ('launch','complaint','discussion'))
        )
    """)
    op.execute("""
        CREATE TABLE kb.card_sources (
            card_id text NOT NULL REFERENCES kb.cards(id) ON DELETE CASCADE,
            platform text NOT NULL, url text NOT NULL, fetched_at timestamptz NOT NULL,
            external_id text NOT NULL, PRIMARY KEY (platform, external_id)
        )
    """)
    op.execute("""
        CREATE TABLE kb.chunks (
            chunk_id text PRIMARY KEY, card_id text NOT NULL
                REFERENCES kb.cards(id) ON DELETE CASCADE,
            ord integer NOT NULL CHECK (ord >= 0), text text NOT NULL,
            kind text NOT NULL CHECK (kind IN ('launch','complaint','discussion')),
            embedding vector(384) NOT NULL,
            tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
            date timestamptz, content_hash text NOT NULL,
            UNIQUE (card_id, ord), CHECK (chunk_id = card_id || '#c' || ord::text)
        )
    """)
    op.execute("""
        CREATE TABLE kb.niche_stats (
            niche_id text NOT NULL REFERENCES kb.niches(id) ON DELETE CASCADE,
            month date NOT NULL, launches integer NOT NULL, mentions integer NOT NULL,
            PRIMARY KEY (niche_id, month)
        )
    """)
    op.execute("""
        CREATE TABLE kb.ingestion_runs (
            run_id uuid PRIMARY KEY, source text NOT NULL, added integer NOT NULL,
            dropped integer NOT NULL, started_at timestamptz NOT NULL,
            finished_at timestamptz NOT NULL, status text NOT NULL,
            drop_reasons jsonb NOT NULL, chunks_embedded integer NOT NULL
        )
    """)
    for statement in (
        "CREATE INDEX ON kb.chunks USING hnsw (embedding vector_cosine_ops)",
        "CREATE INDEX ON kb.chunks USING gin (tsv)",
        "CREATE INDEX ON kb.cards (source, published_at)",
        "CREATE INDEX ON kb.cards (niche)",
        "CREATE INDEX ON kb.card_sources (card_id)",
        "CREATE INDEX ON kb.card_sources (platform, url)",
    ):
        op.execute(statement)


def downgrade() -> None:
    for table in ("ingestion_runs", "niche_stats", "chunks", "card_sources", "cards", "niches"):
        op.drop_table(table, schema="kb")
