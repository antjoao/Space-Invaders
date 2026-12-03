import pytest
import sqlite3

import server


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_PATH", str(tmp_path / "scores.db"))
    server.init_db()
    server.app.config.update(TESTING=True)
    with server.app.test_client() as test_client:
        yield test_client


def test_posts_and_returns_scores_in_stable_descending_order(client):
    for name, score in (("LOW", 10), ("ACE", 500), ("TIE", 500)):
        response = client.post("/scores", json={"name": name, "score": score})
        assert response.status_code == 200

    scores = client.get("/scores").get_json()
    assert [(entry["name"], entry["score"]) for entry in scores] == [
        ("ACE", 500),
        ("TIE", 500),
        ("LOW", 10),
    ]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        ["ACE", 10],
        10,
        {"name": 123, "score": 1},
        {"name": "ACE", "score": True},
        {"name": "ACE", "score": 1.5},
        {"name": "ACE", "score": -1},
        {"name": "ACE", "score": 2**53},
    ],
)
def test_rejects_invalid_score_submissions(client, payload):
    assert client.post("/scores", json=payload).status_code == 400
    assert client.get("/scores").get_json() == []


def test_normalizes_and_limits_player_names(client):
    response = client.post("/scores", json={"name": "  A!b@c  ", "score": 42})
    assert response.status_code == 200
    assert response.get_json()["name"] == "Abc"

    response = client.post("/scores", json={"name": "x" * 30, "score": 43})
    assert response.get_json()["name"] == "x" * 20


def test_leaderboard_returns_at_most_ten_entries(client):
    for score in range(12):
        assert client.post("/scores", json={"name": f"P{score}", "score": score}).status_code == 200

    scores = client.get("/scores").get_json()
    assert len(scores) == 10
    assert [entry["score"] for entry in scores] == list(range(11, 1, -1))


def test_normal_and_hardcore_scores_are_separate(client):
    assert client.post("/scores", json={"name": "N", "score": 100, "mode": "normal"}).status_code == 200
    assert client.post("/scores", json={"name": "H", "score": 50, "mode": "hardcore"}).status_code == 200

    normal = client.get("/scores?mode=normal").get_json()
    hardcore = client.get("/scores?mode=hardcore").get_json()
    assert [(entry["name"], entry["score"]) for entry in normal] == [("N", 100)]
    assert [(entry["name"], entry["score"]) for entry in hardcore] == [("H", 50)]
    assert client.get("/scores?mode=invalid").status_code == 400
    assert client.post("/scores", json={"name": "H", "score": 50, "mode": []}).status_code == 400


def test_existing_score_database_migrates_to_normal_mode(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy.db"
    monkeypatch.setattr(server, "DB_PATH", str(db_path))
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """CREATE TABLE scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                score INTEGER NOT NULL,
                date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        connection.execute("INSERT INTO scores (name, score) VALUES ('LEGACY', 77)")

    server.init_db()
    client = server.app.test_client()
    scores = client.get("/scores?mode=normal").get_json()
    assert [(entry["name"], entry["score"]) for entry in scores] == [("LEGACY", 77)]
    assert client.get("/scores?mode=hardcore").get_json() == []
