"""Block Supabase's public Data API from reading application tables."""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = ("users", "sessions", "organizations", "memberships", "invitations", "audit_events",
          "agents", "agent_versions", "provider_credentials", "runs", "alembic_version")

def _set(state):
    if op.get_bind().dialect.name == "postgresql":
        for t in TABLES:  # no policies: only the table owner (the API) gets through
            op.execute(f"ALTER TABLE {t} {state} ROW LEVEL SECURITY")

def upgrade():
    _set("ENABLE")

def downgrade():
    _set("DISABLE")
