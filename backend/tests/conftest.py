"""Pytest fixtures for backend API, SQLite, and pipeline integration tests."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.db.database import build_engine, get_db, init_db
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path):
    """Provide a FastAPI TestClient wired to an isolated temporary SQLite DB and raw dir."""
    db_path = tmp_path / "test_telemetry.db"
    empty_raw_dir = tmp_path / "empty_raw"
    empty_raw_dir.mkdir(parents=True, exist_ok=True)

    test_engine = build_engine(f"sqlite:///{db_path.as_posix()}")
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )
    init_db(target_engine=test_engine)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings():
        return Settings(
            database_url=f"sqlite:///{db_path.as_posix()}",
            raw_data_dir=empty_raw_dir,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    test_engine.dispose()
