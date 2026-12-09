"""Pytest fixtures for backend API and database tests."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db.database import build_engine, get_db, init_db
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path):
    """Provide a FastAPI TestClient wired to an isolated temporary SQLite database."""
    db_path = tmp_path / "test_telemetry.db"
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

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    test_engine.dispose()
