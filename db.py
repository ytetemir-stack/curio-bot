"""SQLite storage. Holds counters and ratings, never message texts.

Telegram IDs are hashed. For people who switched reminders on the ID is also kept, encrypted.
Both the hash and the encryption depend on UID_SALT, so the database alone does not reveal anyone.
"""
import base64
import csv
import hashlib
import hmac
import io
import secrets
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

PERSONAL_TABLES = ("reminders", "badges", "events", "sessions", "users")
KEEP_BACKUPS = 7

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
    replaced_scrolling TEXT,
    low_reason TEXT,
    would_return TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    uid TEXT NOT NULL,
    type TEXT NOT NULL,
    session_id INTEGER,
    value TEXT
);
CREATE TABLE IF NOT EXISTS badges (uid TEXT NOT NULL, badge TEXT NOT NULL, PRIMARY KEY (uid, badge));
-- chat_id is encrypted. Only for people who asked for reminders. Never exported.
CREATE TABLE IF NOT EXISTS reminders (
    uid TEXT PRIMARY KEY, chat_id TEXT NOT NULL, last_day TEXT NOT NULL DEFAULT '', unanswered INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, replies INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS digests (day TEXT PRIMARY KEY);
CREATE INDEX IF NOT EXISTS events_uid ON events(uid, type, ts);
"""


def now() -> str:
    """Almaty time, so that an 'active day' is a local calendar day."""
    return datetime.now(ALMATY).isoformat(timespec="seconds")


class DB:
    def __init__(self, path: str, salt: str):
        self._salt = salt.encode()
        key = hmac.new(self._salt, b"curio reminders", hashlib.sha256).digest()
        self._cipher = Fernet(base64.urlsafe_b64encode(key))
        self._backups = None if path == ":memory:" else Path(path).resolve().parent / "backups"
        self.con = sqlite3.connect(path, isolation_level=None)
        self.con.execute("PRAGMA secure_delete=ON")  # overwrite deleted rows instead of just unlinking them
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        if self._tables(self.con):
            self._backup("last-start")
        self.con.executescript(SCHEMA)
        # Columns added after the first release.
        self._add_column("users", "lang", "TEXT NOT NULL DEFAULT 'en'")
        self._add_column("sessions", "low_reason", "TEXT")
        self._add_column("sessions", "would_return", "TEXT")
        for row in self.con.execute("SELECT uid, chat_id FROM reminders").fetchall():
            if str(row["chat_id"]).isdigit():  # saved before IDs were encrypted
                self.con.execute("UPDATE reminders SET chat_id=? WHERE uid=?",
                                 (self._encrypt(row["chat_id"]), row["uid"]))
        # Conversations live in memory, so none of them survive a restart.
        self.con.execute(
            "UPDATE sessions SET ended_at=?, end_reason='bot_restart' WHERE ended_at IS NULL", (now(),)
        )

    @staticmethod
    def _tables(con: sqlite3.Connection) -> set[str]:
        return {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    def _encrypt(self, chat_id: int) -> str:
        return self._cipher.encrypt(str(chat_id).encode()).decode()

    # backups
    def _backup(self, name: str) -> None:
        if self._backups is None:
            return
        self._backups.mkdir(mode=0o700, exist_ok=True)
        target = self._backups / f"{name}.db"
        target.unlink(missing_ok=True)
        self.con.execute("VACUUM INTO ?", (str(target),))

    def daily_backup(self) -> None:
        name = now()[:10]
        if self._backups is None or (self._backups / f"{name}.db").exists():
            return
        self._backup(name)
        for old in sorted(self._backups.glob("????-??-??.db"))[:-KEEP_BACKUPS]:
            old.unlink()

    def _add_column(self, table: str, column: str, definition: str) -> None:
        if column not in {row["name"] for row in self.con.execute(f"PRAGMA table_info({table})")}:
            self.con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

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
        """Erase the person here and in every backup."""
        self._erase(self.con, uid)
        self.con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        for path in self._backups.glob("*.db") if self._backups else ():
            con = sqlite3.connect(path, isolation_level=None)
            try:
                con.execute("PRAGMA secure_delete=ON")
                self._erase(con, uid)
            finally:
                con.close()

    def _erase(self, con: sqlite3.Connection, uid: str) -> None:
        for table in self._tables(con).intersection(PERSONAL_TABLES):
            con.execute(f"DELETE FROM {table} WHERE uid=?", (uid,))

    # events
    def event(self, uid: str, type_: str, session_id: int | None = None, value=None) -> None:
        self.con.execute(
            "INSERT INTO events(ts, uid, type, session_id, value) VALUES(?,?,?,?,?)",
            (now(), uid, type_, session_id, None if value is None else str(value)),
        )

    def replies_today(self, uid: str) -> int:
        return self.con.execute(
            "SELECT COUNT(*) FROM events WHERE uid=? AND type IN ('ai_ok','ai_fail') AND ts>=?",
            (uid, now()[:10]),
        ).fetchone()[0]

    # The shared counter is kept apart from events, so /delete cannot reset it.
    def count_reply(self) -> int:
        self.con.execute(
            "INSERT INTO usage VALUES(?,1) ON CONFLICT(day) DO UPDATE SET replies=replies+1", (now()[:10],)
        )
        return self.all_replies_today()

    def all_replies_today(self) -> int:
        row = self.con.execute("SELECT replies FROM usage WHERE day=?", (now()[:10],)).fetchone()
        return row[0] if row else 0

    def _active_days(self, uid: str) -> list[date]:
        return [date.fromisoformat(row[0]) for row in self.con.execute(
            "SELECT DISTINCT substr(ts,1,10) FROM events WHERE uid=? AND type IN ('session_start','message') "
            "ORDER BY 1", (uid,)
        )]

    def progress(self, uid: str) -> dict:
        """Current and best streak, and counts of sessions in which the person wrote something."""
        best = run = 0
        previous = None
        for day in self._active_days(uid):
            run = run + 1 if previous and day - previous == timedelta(days=1) else 1
            best, previous = max(best, run), day
        today = date.fromisoformat(now()[:10])
        # Until today ends, a streak that reached yesterday is still alive.
        alive = previous is not None and today - previous <= timedelta(days=1)
        row = self.con.execute(
            """SELECT COUNT(*) AS sessions, COALESCE(SUM(mood='challenge'),0) AS challenges,
                      COUNT(DISTINCT CASE WHEN mood<>'challenge' THEN mood END) AS moods
               FROM sessions WHERE uid=? AND messages>0""", (uid,)
        ).fetchone()
        return {**dict(row), "streak": run if alive else 0, "best": best}

    def award(self, uid: str, badge: str) -> bool:
        """True if the badge is new."""
        return self.con.execute("INSERT OR IGNORE INTO badges VALUES(?,?)", (uid, badge)).rowcount == 1

    def badges(self, uid: str) -> set[str]:
        return {row[0] for row in self.con.execute("SELECT badge FROM badges WHERE uid=?", (uid,))}

    # reminders
    def reminder_on(self, uid: str) -> bool:
        return self.con.execute("SELECT 1 FROM reminders WHERE uid=?", (uid,)).fetchone() is not None

    def set_reminder(self, uid: str, chat_id: int | None) -> None:
        """Pass None to switch off, which also erases the Telegram ID."""
        if chat_id is None:
            self.con.execute("DELETE FROM reminders WHERE uid=?", (uid,))
        else:
            self.con.execute("INSERT OR IGNORE INTO reminders(uid, chat_id) VALUES(?,?)", (uid, self._encrypt(chat_id)))
        self.event(uid, "reminder", value="off" if chat_id is None else "on")

    def reminders_due(self) -> list:
        """People to remind now. Marks them as reminded today."""
        today, due = now()[:10], []
        for row in self.con.execute("SELECT * FROM reminders WHERE last_day<?", (today,)).fetchall():
            last_active = max((d.isoformat() for d in self._active_days(row["uid"])), default="")
            if last_active == today:
                continue
            unanswered = 0 if last_active >= row["last_day"] else row["unanswered"]
            self.con.execute(
                "UPDATE reminders SET last_day=?, unanswered=? WHERE uid=?", (today, unanswered + 1, row["uid"])
            )
            try:
                chat_id = int(self._cipher.decrypt(row["chat_id"].encode()))
            except InvalidToken:  # UID_SALT was changed, so nobody can be reached
                self.con.execute("DELETE FROM reminders WHERE uid=?", (row["uid"],))
                continue
            due.append((row["uid"], chat_id, unanswered + 1))
        return due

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

    def set_low_reason(self, uid: str, sid: int, reason: str) -> None:
        self.con.execute("UPDATE sessions SET low_reason=? WHERE id=? AND uid=?", (reason, sid, uid))
        self.event(uid, "low_reason", sid, reason)

    def set_replaced(self, uid: str, sid: int, answer: str) -> None:
        self.con.execute("UPDATE sessions SET replaced_scrolling=? WHERE id=? AND uid=?", (answer, sid, uid))
        self.event(uid, "replaced_scrolling", sid, answer)

    def set_would_return(self, uid: str, sid: int, answer: str) -> None:
        self.con.execute("UPDATE sessions SET would_return=? WHERE id=? AND uid=?", (answer, sid, uid))
        self.event(uid, "would_return", sid, answer)

    def asked_would_return(self, uid: str) -> bool:
        return self.con.execute(
            "SELECT 1 FROM sessions WHERE uid=? AND would_return IS NOT NULL", (uid,)
        ).fetchone() is not None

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
                      COUNT(DISTINCT CASE WHEN messages>0 THEN uid END) AS tried,
                      COUNT(would_return) AS again_answered,
                      COALESCE(SUM(would_return='yes'),0) AS again_yes,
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
        reasons = self.con.execute(
            f"SELECT low_reason, COUNT(*) FROM sessions WHERE low_reason IS NOT NULL AND {skip} "
            "GROUP BY low_reason ORDER BY 2 DESC", args
        ).fetchall()
        return {**dict(s), "reasons": [tuple(row) for row in reasons], "users": users, "returned": returned,
                "ai_ok": ai["ok"], "ai_fail": ai["fail"], "ai_ms": ai["avg_ms"]}

    def digest_due(self, hour: int) -> bool:
        """True once a day, at or after the given hour."""
        moment = now()
        if int(moment[11:13]) < hour:
            return False
        return self.con.execute("INSERT OR IGNORE INTO digests VALUES(?)", (moment[:10],)).rowcount == 1

    def today(self, exclude: set[str] = frozenset()) -> dict:
        marks = ",".join("?" * len(exclude))
        row = self.con.execute(
            f"""SELECT COUNT(DISTINCT CASE WHEN type IN ('session_start','message') THEN uid END) AS people,
                       COALESCE(SUM(type='consent'),0) AS joined,
                       COALESCE(SUM(type='session_start'),0) AS sessions,
                       COALESCE(SUM(type='message'),0) AS messages,
                       COALESCE(SUM(type='rating'),0) AS rated,
                       AVG(CASE WHEN type='rating' THEN CAST(value AS REAL) END) AS rating,
                       COALESCE(SUM(type='ai_fail'),0) AS failures
                FROM events WHERE ts>=? AND uid NOT IN ({marks})""",
            (now()[:10], *exclude),
        ).fetchone()
        return {**dict(row), "replies": self.all_replies_today()}

    def export(self) -> dict[str, bytes]:
        """CSV files for analysis.

        People become P1, P2... in a random order that changes with every export, and
        times are cut to the hour, so rows cannot be matched to someone seen using the bot.
        """
        uids = {row[0] for table in ("users", "sessions", "events")
                for row in self.con.execute(f"SELECT DISTINCT uid FROM {table}")}
        order = list(uids)
        secrets.SystemRandom().shuffle(order)
        person = {uid: f"P{number}" for number, uid in enumerate(order, 1)}
        self.con.create_function("person", 1, person.get)
        queries = {
            "users": "SELECT person(uid) AS person, substr(created_at,1,10) AS joined, interests, lang "
                     "FROM users ORDER BY CAST(substr(person(uid),2) AS INTEGER)",
            "sessions": """SELECT id, person(uid) AS person, mood, minutes, is_sustainable,
                                  substr(started_at,1,13)||':00' AS started,
                                  ROUND((julianday(ended_at)-julianday(started_at))*1440, 1) AS duration_min,
                                  end_reason, messages, rerolls, rating, replaced_scrolling, low_reason,
                                  would_return
                           FROM sessions ORDER BY id""",
            "events": "SELECT substr(ts,1,13)||':00' AS time, person(uid) AS person, type, session_id, value "
                      "FROM events ORDER BY id",
        }
        files = {}
        for name, query in queries.items():
            cursor = self.con.execute(query)
            out = io.StringIO(newline="")
            writer = csv.writer(out)
            writer.writerow([column[0] for column in cursor.description])
            writer.writerows(tuple(row) for row in cursor)
            files[f"{name}.csv"] = out.getvalue().encode("utf-8-sig")
        return files
