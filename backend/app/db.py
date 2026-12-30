import os, uuid
from datetime import datetime, timezone
from sqlalchemy import ForeignKey, ForeignKeyConstraint, UniqueConstraint, create_engine, event, DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///./agentforge.db"))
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

def _immutable(*_):
    raise RuntimeError("Published versions are immutable")

event.listen(AgentVersion, "before_update", _immutable)
event.listen(AgentVersion, "before_delete", _immutable)
