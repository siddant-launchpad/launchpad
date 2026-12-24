"""Launchpad's memory: services, runs (the saved workflows, which are also the job queue), their steps and build logs,
sign-ins and the audit log."""
import secrets
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, create_engine, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from core import config

engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict: JSONB, list: JSONB}


class Service(Base):
    __tablename__ = "services"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    template: Mapped[str]
    postgres: Mapped[bool]
    valkey: Mapped[bool]
    owner: Mapped[str]
    # creating, live, deleting, gone, or stuck: a cleanup could not finish, and deleting again retries it
    status: Mapped[str]
    repo_id: Mapped[int | None] = mapped_column(BigInteger)   # GitHub's number: it survives a rename, a name doesn't
    commit: Mapped[str | None]       # what is live: the last version that became healthy
    digest: Mapped[str | None]
    build_id: Mapped[int | None] = mapped_column(BigInteger)   # the newest build already dealt with
    failed_build: Mapped[dict | None]   # the newest build on main, if it failed: {commit, url, ended_with}
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # What the cluster says, written by the worker every few seconds: the API has no access to the cluster
    phase: Mapped[str | None]
    phase_message: Mapped[str | None]
    phase_at: Mapped[datetime | None]
    # The scorecard, also from the worker. `digest` says which version `signed` and `packages` are about
    security: Mapped[dict] = mapped_column(default=dict, server_default="{}")
    depends_on: Mapped[list] = mapped_column(default=list, server_default="[]")   # the names of other services
    alerts: Mapped[list | None] = mapped_column(server_default="[]")   # what fires now. NULL: Prometheus gave no answer
    # The healing level the cluster shows, whether the healer confirms it, and whether the service can be tested
    protection: Mapped[dict] = mapped_column(default=dict, server_default="{}")

    # Two requests for one name can't both win, whatever the code does
    __table_args__ = (Index("one_service_per_name", "name", unique=True, postgresql_where=text("status <> 'gone'")),)


class App(Base):
    """Something that runs in the cluster and that Launchpad didn't create. The worker writes what it sees."""
    __tablename__ = "apps"
    namespace: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]              # Rollout, Deployment
    checks: Mapped[dict]           # what a healer needs, like the readiness of a service
    protection: Mapped[dict]       # as in Service
    seen_at: Mapped[datetime]
    wanted: Mapped[str | None]     # a level somebody chose, or "off", until the GitOps repo has it. NULL: nothing to do


class Preview(Base):
    """A temporary copy of one pull request. The worker writes all of this; `ended` is also set by the website."""
    __tablename__ = "previews"
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)      # the pull request
    title: Mapped[str]
    author: Mapped[str]
    commit: Mapped[str]
    digest: Mapped[str | None]                                 # what GitOps names. NULL: nothing is deployed
    state: Mapped[str]      # waiting, building, failed, starting, ready, broken, ended
    message: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())   # of this copy: it ends 24 hours later
    ready_at: Mapped[datetime | None]
    ended: Mapped[str | None]   # the commit at which it was ended: a newer one starts it again
    service: Mapped[Service] = relationship()


class Run(Base):
    __tablename__ = "runs"
    # Also written into the repo and the GitOps folder, which is how a restarted worker recognises its own work
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: secrets.token_hex(6))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"))
    kind: Mapped[str]                # create, release, rollback, settings, drill, delete
    status: Mapped[str] = mapped_column(default="running")   # running, undoing, succeeded, undone, failed
    actor: Mapped[str]
    data: Mapped[dict] = mapped_column(default=dict)          # what the finished steps found out
    error: Mapped[str | None]
    parts: Mapped[list] = mapped_column(default=list, server_default="[]")   # the build's parts, as GitHub reports them
    leftovers: Mapped[list] = mapped_column(default=list)     # what a cleanup could not remove
    run_after: Mapped[datetime] = mapped_column(server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    service: Mapped[Service] = relationship()
    steps: Mapped[list["Step"]] = relationship(order_by="Step.position")

    __table_args__ = (Index("one_active_run_per_service", "service_id", unique=True,
                            postgresql_where=text("finished_at IS NULL")),)


class Step(Base):
    __tablename__ = "steps"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    status: Mapped[str] = mapped_column(default="waiting")   # waiting, running, done, failed, skipped
    attempts: Mapped[int] = mapped_column(default=0)
    errors: Mapped[int] = mapped_column(default=0)
    spent: Mapped[float] = mapped_column(default=0)          # seconds, not counting time Launchpad was off
    error: Mapped[str | None]
    result: Mapped[dict] = mapped_column(default=dict)
    started_at: Mapped[datetime | None]
    touched_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class Log(Base):
    """The end of a build job's log. GitHub gives it out only once the job has ended."""
    __tablename__ = "logs"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    job: Mapped[str] = mapped_column(primary_key=True)
    text: Mapped[str]


class Login(Base):
    __tablename__ = "logins"
    key: Mapped[str] = mapped_column(primary_key=True)   # a hash, so a leaked database opens no session
    github_id: Mapped[int] = mapped_column(BigInteger)
    login: Mapped[str]
    expires_at: Mapped[datetime]


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    actor: Mapped[str]
    action: Mapped[str]
    service: Mapped[str]
    detail: Mapped[dict] = mapped_column(default=dict)
