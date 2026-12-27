import sqlite3
import threading
import uuid
from datetime import datetime, timezone, date

class ChatStore:
    """Small SQLite persistence layer; switch DATABASE_PATH to a managed DB in production."""
    def __init__(self, path: str = ":memory:"):
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, api_key_hash TEXT NOT NULL,
            created_at TEXT NOT NULL, total_tokens INTEGER NOT NULL DEFAULT 0,
            estimated_cost_usd REAL NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, tokens INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS usage_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, api_key_hash TEXT NOT NULL,
            model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
            cost_usd REAL NOT NULL, created_at TEXT NOT NULL
        );
        """)
        self.conn.commit()

    def create_session(self, key_hash: str, title: str = "New conversation") -> dict:
        sid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self.lock, self.conn:
            self.conn.execute("INSERT INTO sessions(id,title,api_key_hash,created_at) VALUES(?,?,?,?)",
                              (sid, title, key_hash, now))
        return {"id": sid, "title": title, "created_at": now}

    def get_session(self, sid: str, key_hash: str):
        with self.lock:
            return self.conn.execute("SELECT * FROM sessions WHERE id=? AND api_key_hash=?",
                                     (sid, key_hash)).fetchone()

    def add_message(self, sid: str, role: str, content: str, tokens: int = 0):
        now = datetime.now(timezone.utc).isoformat()
        with self.lock, self.conn:
            self.conn.execute("INSERT INTO messages(session_id,role,content,tokens,created_at) VALUES(?,?,?,?,?)",
                              (sid, role, content, tokens, now))

    def get_messages(self, sid: str) -> list[dict]:
        with self.lock:
            rows = self.conn.execute("SELECT role,content,tokens,created_at FROM messages WHERE session_id=? ORDER BY id",
                                     (sid,)).fetchall()
        return [dict(row) for row in rows]

    def delete_session(self, sid: str):
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM sessions WHERE id=?", (sid,))

    def log_usage(self, key_hash: str, sid: str, model: str, input_tokens: int,
                  output_tokens: int, cost: float):
        now = datetime.now(timezone.utc).isoformat()
        with self.lock, self.conn:
            self.conn.execute("INSERT INTO usage_logs(api_key_hash,model,input_tokens,output_tokens,cost_usd,created_at) VALUES(?,?,?,?,?,?)",
                              (key_hash, model, input_tokens, output_tokens, cost, now))
            self.conn.execute("UPDATE sessions SET total_tokens=total_tokens+?, estimated_cost_usd=estimated_cost_usd+? WHERE id=?",
                              (input_tokens + output_tokens, cost, sid))

    def daily_usage(self, key_hash: str) -> dict:
        today = date.today().isoformat()
        with self.lock:
            row = self.conn.execute("""SELECT COALESCE(SUM(input_tokens),0) AS input_tokens,
                COALESCE(SUM(output_tokens),0) AS output_tokens, COALESCE(SUM(cost_usd),0) AS cost
                FROM usage_logs WHERE api_key_hash=? AND substr(created_at,1,10)=?""",
                (key_hash, today)).fetchone()
        return {"date": today, "input_tokens": row["input_tokens"],
                "output_tokens": row["output_tokens"],
                "total_tokens": row["input_tokens"] + row["output_tokens"],
                "estimated_cost_usd": round(row["cost"], 8)}
