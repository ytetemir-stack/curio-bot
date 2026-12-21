"""SQLite storage. Holds counters and ratings only, never message texts or Telegram IDs."""
import csv
import hashlib
import hmac
import io
import sqlite3
from datetime import datetime, timedelta, timezone

ALMATY = timezone(timedelta(hours=5))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    uid TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    consent INTEGER NOT NULL DEFAULT 0,
    interests TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL DEFAULT 'en'
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL,
    mood TEXT,
    minutes TEXT,
    is_sustainable INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    end_reason TEXT,
    messages INTEGER NOT NULL DEFAULT 0,
    rerolls INTEGER NOT NULL DEFAULT 0,
    rating INTEGER,
    replaced_scrolling TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    uid TEXT NOT NULL,
    type TEXT NOT NULL,
    session_id INTEGER,
    value TEXT
);
CREATE INDEX IF NOT EXISTS events_uid ON events(uid, type, ts);
"""


def now() -> str:
    """Almaty time, so that an 'active day' is a local calendar day."""
    return datetime.now(ALMATY).isoformat(timespec="seconds")


class DB:
    def __init__(self, path: str, salt: str):
        self._salt = salt.encode()
        self.con = sqlite3.connect(path, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript(SCHEMA)
        if "lang" not in {row["name"] for row in self.con.execute("PRAGMA table_info(users)")}:
            # Databases created before the bot spoke anything but English.
            self.con.execute("ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT 'en'")
        # Conversations live in memory, so none of them survive a restart.
        self.con.execute(
            "UPDATE sessions SET ended_at=?, end_reason='bot_restart' WHERE ended_at IS NULL", (now(),)
        )

    def uid(self, telegram_id: int) -> str:
        return hmac.new(self._salt, str(telegram_id).encode(), hashlib.sha256).hexdigest()[:16]

    # users
    def user(self, uid: str):
        return self.con.execute("SELECT * FROM users WHERE uid=?", (uid,)).fetchone()

    def has_consent(self, uid: str) -> bool:
        user = self.user(uid)
        return bool(user and user["consent"])

    def give_consent(self, uid: str, lang: str = "en") -> None:
        self.con.execute(
            "INSERT INTO users(uid, created_at, consent, lang) VALUES(?,?,1,?) ON CONFLICT(uid) DO UPDATE SET consent=1",
            (uid, now(), lang),
        )

    def set_language(self, uid: str, lang: str) -> None:
        self.con.execute("UPDATE users SET lang=? WHERE uid=?", (lang, uid))

    def interests(self, uid: str) -> list[str]:
        user = self.user(uid)
        return [x for x in user["interests"].split(",") if x] if user else []

    def set_interests(self, uid: str, interests: list[str]) -> None:
        self.con.execute("UPDATE users SET interests=? WHERE uid=?", (",".join(interests), uid))

    def delete_user(self, uid: str) -> None:
        for table in ("events", "sessions", "users"):
            self.con.execute(f"DELETE FROM {table} WHERE uid=?", (uid,))

    # events
    def event(self, uid: str, type_: str, session_id: int | None = None, value=None) -> None:
        self.con.execute(
            "INSERT INTO events(ts, uid, type, session_id, value) VALUES(?,?,?,?,?)",
            (now(), uid, type_, session_id, None if value is None else str(value)),
        )

    def requests_today(self, uid: str) -> int:
        return self.con.execute(
            "SELECT COUNT(*) FROM events WHERE uid=? AND type IN ('session_start','message','reroll') AND ts>=?",
            (uid, now()[:10]),
        ).fetchone()[0]

    # sessions
    def start_session(self, uid: str, mood: str | None, minutes: str | None, sustainable: bool) -> int:
        sid = self.con.execute(
            "INSERT INTO sessions(uid, mood, minutes, is_sustainable, started_at) VALUES(?,?,?,?,?)",
            (uid, mood, minutes, int(sustainable), now()),
        ).lastrowid
        self.event(uid, "session_start", sid, mood)
        return sid

    def session(self, sid: int, uid: str):
        return self.con.execute("SELECT * FROM sessions WHERE id=? AND uid=?", (sid, uid)).fetchone()

    def count_message(self, uid: str, sid: int) -> None:
        self.con.execute("UPDATE sessions SET messages=messages+1 WHERE id=?", (sid,))
        self.event(uid, "message", sid)

    def count_reroll(self, uid: str, sid: int) -> None:
        self.con.execute("UPDATE sessions SET rerolls=rerolls+1 WHERE id=?", (sid,))
        self.event(uid, "reroll", sid)

    def end_session(self, uid: str, sid: int, reason: str) -> None:
        self.con.execute(
            "UPDATE sessions SET ended_at=?, end_reason=? WHERE id=? AND ended_at IS NULL", (now(), reason, sid)
        )
        self.event(uid, "session_end", sid, reason)

    def rate(self, uid: str, sid: int, rating: int) -> None:
        self.con.execute("UPDATE sessions SET rating=? WHERE id=? AND uid=?", (rating, sid, uid))
        self.event(uid, "rating", sid, rating)

    def set_replaced(self, uid: str, sid: int, answer: str) -> None:
        self.con.execute("UPDATE sessions SET replaced_scrolling=? WHERE id=? AND uid=?", (answer, sid, uid))
        self.event(uid, "replaced_scrolling", sid, answer)

    # analysis
    def stats(self, exclude: set[str] = frozenset()) -> dict:
        marks = ",".join("?" * len(exclude))
        skip = f"uid NOT IN ({marks})"
        args = tuple(exclude)

        def one(sql: str):
            return self.con.execute(sql.format(skip=skip), args).fetchone()

        s = one(
            """SELECT COUNT(*) AS ended,
                      COALESCE(SUM(messages>=3),0) AS engaged,
                      AVG(messages) AS avg_messages,
                      AVG((julianday(ended_at)-julianday(started_at))*1440) AS avg_minutes,
                      COUNT(rating) AS rated,
                      COALESCE(SUM(rating>=4),0) AS useful,
                      AVG(rating) AS avg_rating,
                      COUNT(replaced_scrolling) AS answered,
                      COALESCE(SUM(replaced_scrolling='yes'),0) AS replaced,
                      AVG(CASE WHEN is_sustainable=1 THEN rating END) AS eco_rating,
                      AVG(CASE WHEN is_sustainable=0 THEN rating END) AS regular_rating
               FROM sessions WHERE ended_at IS NOT NULL AND {skip}"""
        )
        returned = one(
            """SELECT COUNT(*) FROM (
                 SELECT uid FROM events WHERE type IN ('session_start','message') AND {skip}
                 GROUP BY uid HAVING COUNT(DISTINCT substr(ts,1,10))>=3)"""
        )[0]
        ai = one(
            """SELECT COALESCE(SUM(type='ai_ok'),0) AS ok, COALESCE(SUM(type='ai_fail'),0) AS fail,
                      AVG(CASE WHEN type='ai_ok' THEN CAST(value AS REAL) END) AS avg_ms
               FROM events WHERE {skip}"""
        )
        users = one("SELECT COUNT(*) FROM users WHERE consent=1 AND {skip}")[0]
        return {**dict(s), "users": users, "returned": returned,
                "ai_ok": ai["ok"], "ai_fail": ai["fail"], "ai_ms": ai["avg_ms"]}

    def export(self) -> dict[str, bytes]:
        files = {}
        for table in ("users", "sessions", "events"):
            cursor = self.con.execute(f"SELECT * FROM {table}")
            out = io.StringIO(newline="")
            writer = csv.writer(out)
            writer.writerow([column[0] for column in cursor.description])
            writer.writerows(tuple(row) for row in cursor)
            files[f"{table}.csv"] = out.getvalue().encode("utf-8-sig")
        return files
