from sqlalchemy import text


def test_health_reports_redis_up(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "redis": "up"}


def test_health_reports_redis_down_but_stays_ok(client, redis_down):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "redis": "down"}


def test_tests_use_redis_database_15(client):
    from app.cache import get_redis

    assert get_redis().connection_pool.connection_kwargs["db"] == 15


def test_app_uses_the_test_database(client):
    from app.db import engine

    with engine.connect() as conn:
        assert conn.scalar(text("SELECT current_database()")) == "codebase_qa_test"
