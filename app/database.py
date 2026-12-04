"""
DATA LAYER (Layer 3)
--------------------
Only this file talks to the database (SQLite).
The business layer calls these functions; it never writes SQL itself.
"""
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("LMS_DB", os.path.join(BASE_DIR, "data", "library.db"))


def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    roll_no       TEXT,
    dob           TEXT,
    role          TEXT NOT NULL DEFAULT 'student',
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS books (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    code       TEXT NOT NULL UNIQUE,
    title      TEXT NOT NULL,
    author1    TEXT NOT NULL,
    author2    TEXT,
    subject    TEXT NOT NULL,
    tags       TEXT,
    copies     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS issues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    book_id     INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    issued_at   TEXT NOT NULL,
    due_at      TEXT NOT NULL,
    returned_at TEXT,
    fine        INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def init_db(seed_admin):
    """Create tables. seed_admin is a callback from the business layer."""
    with get_conn() as conn:
        conn.executescript(SCHEMA)
    seed_admin()


# ---------- users ----------
def find_user_by_email(email):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def find_user_by_id(user_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def insert_user(name, email, roll_no, dob, role, password_hash, salt):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO users (name, email, roll_no, dob, role, password_hash, salt) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, email, roll_no, dob, role, password_hash, salt),
        )
        return cur.lastrowid


def list_students(q=""):
    like = f"%{q}%"
    with get_conn() as conn:
        return conn.execute(
            """SELECT u.id, u.name, u.email, u.roll_no, u.dob, u.created_at,
                      (SELECT COUNT(*) FROM issues i
                        WHERE i.user_id = u.id AND i.returned_at IS NULL) AS active_issues
               FROM users u
               WHERE u.role = 'student'
                 AND (u.name LIKE ? OR u.email LIKE ? OR u.roll_no LIKE ?)
               ORDER BY u.name""",
            (like, like, like),
        ).fetchall()


# ---------- sessions ----------
def insert_session(token, user_id):
    with get_conn() as conn:
        conn.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user_id))


def find_session_user(token):
    with get_conn() as conn:
        return conn.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
            (token,),
        ).fetchone()


def delete_session(token):
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


# ---------- books ----------
BOOK_SELECT = """
SELECT b.*,
       b.copies - (SELECT COUNT(*) FROM issues i
                    WHERE i.book_id = b.id AND i.returned_at IS NULL) AS available
FROM books b
"""


def list_books(q=""):
    like = f"%{q}%"
    with get_conn() as conn:
        return conn.execute(
            BOOK_SELECT
            + " WHERE b.code LIKE ? OR b.title LIKE ? OR b.author1 LIKE ? OR b.author2 LIKE ?"
            " OR b.subject LIKE ? OR b.tags LIKE ? ORDER BY b.title",
            (like,) * 6,
        ).fetchall()


def find_book(book_id):
    with get_conn() as conn:
        return conn.execute(BOOK_SELECT + " WHERE b.id = ?", (book_id,)).fetchone()


def find_book_by_code(code):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM books WHERE code = ?", (code,)).fetchone()


def insert_book(code, title, author1, author2, subject, tags, copies):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO books (code, title, author1, author2, subject, tags, copies) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (code, title, author1, author2, subject, tags, copies),
        )
        return cur.lastrowid


def delete_book(book_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))


def count_books():
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]


# ---------- issues ----------
ISSUE_SELECT = """
SELECT i.*, b.title, b.code, u.name AS student_name, u.roll_no
FROM issues i
JOIN books b ON b.id = i.book_id
JOIN users u ON u.id = i.user_id
"""


def insert_issue(user_id, book_id, issued_at, due_at):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO issues (user_id, book_id, issued_at, due_at) VALUES (?, ?, ?, ?)",
            (user_id, book_id, issued_at, due_at),
        )
        return cur.lastrowid


def find_issue(issue_id):
    with get_conn() as conn:
        return conn.execute(ISSUE_SELECT + " WHERE i.id = ?", (issue_id,)).fetchone()


def active_issue_for(user_id, book_id):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM issues WHERE user_id = ? AND book_id = ? AND returned_at IS NULL",
            (user_id, book_id),
        ).fetchone()


def count_active_issues(user_id):
    with get_conn() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM issues WHERE user_id = ? AND returned_at IS NULL", (user_id,)
        ).fetchone()[0]


def mark_returned(issue_id, returned_at, fine):
    with get_conn() as conn:
        conn.execute(
            "UPDATE issues SET returned_at = ?, fine = ? WHERE id = ?", (returned_at, fine, issue_id)
        )


def list_issues(user_id=None, active_only=False):
    sql = ISSUE_SELECT + " WHERE 1=1"
    params = []
    if user_id is not None:
        sql += " AND i.user_id = ?"
        params.append(user_id)
    if active_only:
        sql += " AND i.returned_at IS NULL"
    sql += " ORDER BY i.returned_at IS NOT NULL, i.due_at"
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()


def stats():
    with get_conn() as conn:
        one = lambda sql: conn.execute(sql).fetchone()[0]
        return {
            "books": one("SELECT COUNT(*) FROM books"),
            "copies": one("SELECT COALESCE(SUM(copies),0) FROM books"),
            "students": one("SELECT COUNT(*) FROM users WHERE role='student'"),
            "issued": one("SELECT COUNT(*) FROM issues WHERE returned_at IS NULL"),
            "overdue": one(
                "SELECT COUNT(*) FROM issues WHERE returned_at IS NULL AND due_at < date('now')"
            ),
        }
