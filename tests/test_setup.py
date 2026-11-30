from sqlalchemy import text


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_app_uses_the_test_database(client):
    from app.db import engine

    with engine.connect() as conn:
        assert conn.scalar(text("SELECT current_database()")) == "codebase_qa_test"
