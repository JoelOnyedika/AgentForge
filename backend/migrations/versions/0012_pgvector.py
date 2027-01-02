"""Store embeddings as pgvector on PostgreSQL."""
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

def upgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        op.execute("ALTER TABLE chunks ALTER COLUMN embedding TYPE vector(1536) "
                   "USING CASE WHEN embedding::text = 'null' THEN NULL ELSE embedding::text::vector END")

def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE chunks ALTER COLUMN embedding TYPE json USING embedding::text::json")
