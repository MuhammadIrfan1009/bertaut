from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

os.environ["APP_ENV"] = "test"

import app.db.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.core.security import rate_limiter
from app.db.base import Base
from app.db.seed import seed_cv_templates, seed_skills
from app.db.session import get_db
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    storage_path = tmp_path / "storage"
    storage_path.mkdir(parents=True, exist_ok=True)
    db_url = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    return Settings(
        app_env="test",
        database_url=db_url,
        storage_dir=str(storage_path),
        secret_key="test-secret-key",
        guest_session_ttl_hours=24,
        report_download_ttl_seconds=300,
    )


@pytest.fixture()
def db_session(test_settings: Settings):
    is_sqlite = test_settings.database_url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine = create_engine(
        test_settings.database_url,
        connect_args=connect_args,
        pool_pre_ping=not is_sqlite,
        future=True,
    )
    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    else:
        Base.metadata.drop_all(bind=engine)

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = TestingSessionLocal()
    seed_skills(session, taxonomy_version=test_settings.taxonomy_version)
    seed_cv_templates(session)
    try:
        yield session
    finally:
        session.close()
        if not is_sqlite:
            Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(test_settings: Settings, db_session) -> TestClient:
    rate_limiter.reset()
    app = create_app()

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as test_client:
        yield test_client
