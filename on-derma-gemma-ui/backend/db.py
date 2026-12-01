from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text, create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String)
    password_hash: Mapped[str | None] = mapped_column(String, nullable=True)


class SocialIdentity(Base):
    __tablename__ = 'social_identities'
    provider: Mapped[str] = mapped_column(String, primary_key=True)
    subject: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True)
    email: Mapped[str | None] = mapped_column(String, nullable=True)


class OAuthAttempt(Base):
    __tablename__ = 'oauth_attempts'
    state_hash: Mapped[str] = mapped_column(String, primary_key=True)
    provider: Mapped[str] = mapped_column(String)
    browser_hash: Mapped[str] = mapped_column(String)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    nonce: Mapped[str] = mapped_column(String)
    redirect_uri: Mapped[str] = mapped_column(String)
    guest_owner: Mapped[str | None] = mapped_column(String, nullable=True)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Consultation(Base):
    __tablename__ = "consultations"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(String, index=True)
    profile: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    profile_version: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(String, index=True)
    role: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Analysis(Base):
    __tablename__ = "analyses"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    session_id: Mapped[str] = mapped_column(String, index=True)
    profile_version: Mapped[int] = mapped_column(Integer)
    profile: Mapped[dict] = mapped_column(JSON)
    kind: Mapped[str] = mapped_column(String, default="analysis")
    status: Mapped[str] = mapped_column(String, default="queued")
    phase: Mapped[str] = mapped_column(String, default="처리 대기")
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    goods_no: Mapped[str] = mapped_column(String, index=True)
    variant: Mapped[str] = mapped_column(String, default="")
    name: Mapped[str] = mapped_column(Text)
    brand: Mapped[str] = mapped_column(String, default="")
    category: Mapped[str] = mapped_column(String)
    volume: Mapped[str] = mapped_column(String, default="")
    price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sold_out: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    oliveyoung_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ranking_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    image_url: Mapped[str] = mapped_column(Text, default="")
    oliveyoung_url: Mapped[str] = mapped_column(Text)
    ingredients_raw: Mapped[str] = mapped_column(Text, default="")
    ingredients: Mapped[list] = mapped_column(JSON, default=list)
    ingredient_formulas: Mapped[list] = mapped_column(JSON, default=list)
    ingredient_source_url: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="needs_review")
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Knowledge(Base):
    __tablename__ = "knowledge"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    body: Mapped[dict] = mapped_column(JSON)


def make_database(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def sqlite_settings(conn, _):
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")

    Base.metadata.create_all(engine)
    # SQLite cannot drop NOT NULL with ALTER COLUMN. Preserve existing accounts
    # while allowing social accounts without an email or a local password.
    if any(not col['nullable'] for col in inspect(engine).get_columns('users') if col['name'] in ('email', 'password_hash')):
        with engine.begin() as conn:
            conn.exec_driver_sql('BEGIN IMMEDIATE')
            conn.exec_driver_sql('CREATE TABLE users_oauth_migration (id VARCHAR NOT NULL PRIMARY KEY, email VARCHAR UNIQUE, name VARCHAR NOT NULL, password_hash VARCHAR)')
            conn.exec_driver_sql('INSERT INTO users_oauth_migration SELECT id, email, name, password_hash FROM users')
            conn.exec_driver_sql('DROP TABLE users')
            conn.exec_driver_sql('ALTER TABLE users_oauth_migration RENAME TO users')
    if "ingredient_formulas" not in {column["name"] for column in inspect(engine).get_columns("products")}:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE products ADD COLUMN ingredient_formulas JSON NOT NULL DEFAULT '[]'")
    if "sold_out" not in {column["name"] for column in inspect(engine).get_columns("products")}:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE products ADD COLUMN sold_out BOOLEAN NOT NULL DEFAULT 0")
    for name, definition in (("oliveyoung_rank", "INTEGER"), ("ranking_checked_at", "DATETIME")):
        if name not in {column["name"] for column in inspect(engine).get_columns("products")}:
            with engine.begin() as conn:
                conn.exec_driver_sql(f"ALTER TABLE products ADD COLUMN {name} {definition}")
    return sessionmaker(engine, expire_on_commit=False)


def product_dict(p):
    return {k: getattr(p, k) for k in (
        "id", "goods_no", "variant", "name", "brand", "category", "volume", "price",
        "oliveyoung_rank", "image_url", "oliveyoung_url", "ingredients_raw", "ingredients", "ingredient_formulas", "ingredient_source_url", "status"
    )} | {"checked_at": p.checked_at.isoformat(),
         "ranking_checked_at": p.ranking_checked_at.replace(tzinfo=timezone.utc).isoformat() if p.ranking_checked_at else None}
