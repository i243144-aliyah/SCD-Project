"""Create the Store tables and indexes."""

from alembic import op

from services.store.src.repositories.schema_v1 import metadata

revision = "0001_store"
down_revision = None


def upgrade() -> None:
    metadata.create_all(op.get_bind(), checkfirst=False)


def downgrade() -> None:
    metadata.drop_all(op.get_bind(), checkfirst=False)
