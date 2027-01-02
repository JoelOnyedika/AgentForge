import os, uuid
from sqlalchemy import sql
from pgvector.sqlalchemy import Vector
from datetime import datetime, timezone
from sqlalchemy import ForeignKey, ForeignKeyConstraint, UniqueConstraint, create_engine, event, DateTime, JSON
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

url = os.getenv("DATABASE_URL", "sqlite:///./agentforge.db")
if url.startswith("postgresql://"):  # hosts hand out this form
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
options = {"pool_pre_ping": True}
if url.startswith("postgresql"):
    options["connect_args"] = {"prepare_threshold": None}  # works with Supabase's transaction pooler
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        options = {"connect_args": options["connect_args"], "poolclass": NullPool}
engine = create_engine(url, **options)
Session = sessionmaker(engine, expire_on_commit=False)

def uid(): return str(uuid.uuid4())
def now(): return datetime.now(timezone.utc)

class Base(DeclarativeBase): pass

class Row:
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class User(Row, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(unique=True)
    password: Mapped[str]
    name: Mapped[str] = mapped_column(default='', server_default="")

class Token(Row, Base):
    __tablename__ = "sessions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    digest: Mapped[str] = mapped_column(unique=True)
    expires: Mapped[float]

class Org(Row, Base):
    __tablename__ = "organizations"
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)

class Member(Row, Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("org_id", "user_id"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    role: Mapped[str]

class Invite(Row, Base):
    __tablename__ = "invitations"
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    email: Mapped[str]
    role: Mapped[str]
    digest: Mapped[str] = mapped_column(unique=True)
    expires: Mapped[float]
    used: Mapped[bool] = mapped_column(default=False)

class Audit(Row, Base):
    __tablename__ = "audit_events"
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]

class Agent(Row, Base):
    __tablename__ = "agents"
    __table_args__ = (UniqueConstraint("org_id", "id"), UniqueConstraint("org_id", "name"))
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    instructions: Mapped[str]
    model: Mapped[str]
    temperature: Mapped[float]
    tools: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    workspace_id: Mapped[str | None] = mapped_column(default=None)
    archived: Mapped[bool] = mapped_column(default=False)

class AgentVersion(Row, Base):
    __tablename__ = "agent_versions"
    __table_args__ = (UniqueConstraint("agent_id", "number"),
                      ForeignKeyConstraint(["org_id", "agent_id"], ["agents.org_id", "agents.id"]))
    org_id: Mapped[str]
    agent_id: Mapped[str]
    number: Mapped[int]
    instructions: Mapped[str]
    model: Mapped[str]
    temperature: Mapped[float]
    tools: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")

def _immutable(*_):
    raise RuntimeError("Published versions are immutable")

event.listen(AgentVersion, "before_update", _immutable)
event.listen(AgentVersion, "before_delete", _immutable)

class Credential(Row, Base):
    __tablename__ = "provider_credentials"
    __table_args__ = (UniqueConstraint("org_id", "provider"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    provider: Mapped[str]
    secret: Mapped[str]

class Run(Row, Base):
    __tablename__ = "runs"
    __table_args__ = (ForeignKeyConstraint(["org_id", "agent_id"], ["agents.org_id", "agents.id"]),)
    org_id: Mapped[str]
    agent_id: Mapped[str]
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    version: Mapped[int]
    status: Mapped[str]
    input: Mapped[str]
    output: Mapped[str] = mapped_column(default="")
    error: Mapped[str] = mapped_column(default="")
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[int] = mapped_column(default=0)
    tool_calls: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    sources: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    conversation_id: Mapped[str | None] = mapped_column(default=None, index=True)
    api_key_id: Mapped[str | None] = mapped_column(default=None, index=True)

class ApiKey(Row, Base):
    __tablename__ = "api_keys"
    __table_args__ = (ForeignKeyConstraint(["org_id", "agent_id"], ["agents.org_id", "agents.id"]),)
    org_id: Mapped[str]
    agent_id: Mapped[str]
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str]
    digest: Mapped[str] = mapped_column(unique=True)
    revoked: Mapped[bool] = mapped_column(default=False)
    expires_at: Mapped[float | None] = mapped_column(default=None)
    allow_tools: Mapped[bool] = mapped_column(default=True, server_default=sql.true())

class Document(Row, Base):
    __tablename__ = "documents"
    __table_args__ = (ForeignKeyConstraint(["org_id", "agent_id"], ["agents.org_id", "agents.id"]),)
    org_id: Mapped[str]
    agent_id: Mapped[str]
    name: Mapped[str]
    shared: Mapped[bool] = mapped_column(default=False, server_default=sql.false())

class Chunk(Row, Base):
    __tablename__ = "chunks"
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    agent_id: Mapped[str] = mapped_column(index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    position: Mapped[int]
    embedding: Mapped[list | None] = mapped_column(Vector(1536).with_variant(JSON(), "sqlite"), default=None)
    text: Mapped[str]
    shared: Mapped[bool] = mapped_column(default=False, server_default=sql.false())

class Evaluation(Row, Base):
    __tablename__ = "evaluations"
    __table_args__ = (ForeignKeyConstraint(["org_id", "agent_id"], ["agents.org_id", "agents.id"]),)
    org_id: Mapped[str]
    agent_id: Mapped[str]
    version: Mapped[int]
    passed: Mapped[int]
    total: Mapped[int]
    results: Mapped[list] = mapped_column(JSON)

class Attempt(Row, Base):
    __tablename__ = "attempts"
    key: Mapped[str] = mapped_column(index=True)

class McpServer(Row, Base):
    __tablename__ = "mcp_servers"
    __table_args__ = (UniqueConstraint("org_id", "name"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    url: Mapped[str]
    secret: Mapped[str] = mapped_column(default="")
    oauth: Mapped[str] = mapped_column(default="", server_default="")

class McpTool(Row, Base):
    __tablename__ = "mcp_tools"
    __table_args__ = (UniqueConstraint("server_id", "name"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    server_id: Mapped[str] = mapped_column(ForeignKey("mcp_servers.id"))
    name: Mapped[str]
    description: Mapped[str]
    input_schema: Mapped[dict] = mapped_column(JSON)
    approved: Mapped[bool] = mapped_column(default=False)
    confirm: Mapped[bool] = mapped_column(default=True, server_default=sql.true())

class Dataset(Row, Base):
    __tablename__ = "datasets"
    __table_args__ = (UniqueConstraint("agent_id", "name"), ForeignKeyConstraint(["org_id", "agent_id"], ["agents.org_id", "agents.id"]))
    org_id: Mapped[str]
    agent_id: Mapped[str]
    name: Mapped[str]
    cases: Mapped[list] = mapped_column(JSON)

class Action(Row, Base):
    """A tool call waiting for a person."""
    __tablename__ = "actions"
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    agent_id: Mapped[str]
    tool_id: Mapped[str] = mapped_column(ForeignKey("mcp_tools.id"))
    tool: Mapped[str]
    arguments: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(default="pending")
    result: Mapped[str] = mapped_column(default="")

class Workspace(Row, Base):
    __tablename__ = "workspaces"
    __table_args__ = (UniqueConstraint("org_id", "name"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]

class Job(Row, Base):
    __tablename__ = "jobs"
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    agent_id: Mapped[str]
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    input: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued", index=True)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
