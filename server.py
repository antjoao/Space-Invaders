from flask import Flask, request, jsonify
import sqlite3
import os
from contextlib import closing

app = Flask(__name__)
DB_PATH = os.path.join(os.path.dirname(__file__), "scores.db")

def init_db():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                score INTEGER NOT NULL,
                date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                mode TEXT NOT NULL DEFAULT 'normal'
            )
        """)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(scores)")}
        if "mode" not in columns:
            conn.execute("ALTER TABLE scores ADD COLUMN mode TEXT NOT NULL DEFAULT 'normal'")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_scores_mode_score ON scores (mode, score DESC, id ASC)"
        )
        conn.commit()

@app.route("/scores", methods=["GET"])
def get_scores():
    mode = request.args.get("mode", "normal")
    if not isinstance(mode, str) or mode not in {"normal", "hardcore"}:
        return jsonify({"error": "invalid mode"}), 400

    with closing(sqlite3.connect(DB_PATH, timeout=5)) as conn:
        rows = conn.execute(
            "SELECT name, score, date FROM scores WHERE mode = ? ORDER BY score DESC, id ASC LIMIT 10",
            (mode,),
        ).fetchall()
    return jsonify([
        {"name": r[0], "score": r[1], "date": r[2]} for r in rows
    ])

@app.route("/scores", methods=["POST"])
def post_score():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "name" not in data or "score" not in data:
        return jsonify({"error": "invalid payload"}), 400

    if not isinstance(data["name"], str):
        return jsonify({"error": "invalid name"}), 400
    name = "".join(
        char for char in data["name"]
        if char.isascii() and (char.isalnum() or char == " ")
    )[:20].strip() or "ANON"

    score = data["score"]
    if isinstance(score, bool) or not isinstance(score, int):
        return jsonify({"error": "invalid score"}), 400
    if score < 0 or score > 2**53 - 1:
        return jsonify({"error": "invalid score"}), 400
    mode = data.get("mode", "normal")
    if not isinstance(mode, str) or mode not in {"normal", "hardcore"}:
        return jsonify({"error": "invalid mode"}), 400

    with closing(sqlite3.connect(DB_PATH, timeout=5)) as conn:
        with conn:
            conn.execute("INSERT INTO scores (name, score, mode) VALUES (?, ?, ?)", (name, score, mode))
    return jsonify({"ok": True, "name": name, "score": score, "mode": mode})

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})

if __name__ == "__main__":
    init_db()
    print("[server] Listening on http://127.0.0.1:8080")
    app.run(host="127.0.0.1", port=8080, debug=False)