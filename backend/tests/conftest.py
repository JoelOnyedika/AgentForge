import os, tempfile
from pathlib import Path

# Use TEST_DATABASE_URL for PostgreSQL (it must be an empty, throwaway database).
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/t.db"

from alembic import command
from alembic.config import Config

cfg = Config(str(Path(__file__).parents[1] / "alembic.ini"))
command.downgrade(cfg, "base")
command.upgrade(cfg, "head")
command.check(cfg)  # fails if the models and migrations disagree
