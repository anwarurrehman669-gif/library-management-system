"""
BUSINESS LOGIC LAYER (Layer 2)
------------------------------
All library rules live here:
  - passwords are hashed, never stored as plain text
  - a student can keep at most MAX_BOOKS books at a time
  - a book is due after LOAN_DAYS days
  - late return fine = FINE_PER_DAY rupees per day
This layer uses the data layer (database.py) and is used by the API (server.py).
"""
import hashlib
import re
import secrets
from datetime import date, timedelta

from . import database as db

MAX_BOOKS = 3
LOAN_DAYS = 14
FINE_PER_DAY = 10  # Rs

ADMIN_EMAIL = "admin@gmail.com"
ADMIN_PASSWORD = "admin@123"

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ServiceError(Exception):
    """A rule was broken. The API turns this into an HTTP error message."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ---------- helpers ----------
def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()


def _clean(value, max_len=200):
    return str(value or "").strip()[:max_len]


def public_user(row):
    if row is None:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "roll_no": row["roll_no"],
        "dob": row["dob"],
        "role": row["role"],
    }


def _issue_dict(row):
    d = dict(row)
    today = date.today().isoformat()
    d["overdue"] = d["returned_at"] is None and d["due_at"] < today
    d["fine_now"] = d["fine"] if d["returned_at"] else calc_fine(d["due_at"])
    return d


def calc_fine(due_at, on=None):
    on = on or date.today()
    late_days = (on - date.fromisoformat(due_at)).days
    return max(0, late_days) * FINE_PER_DAY


# ---------- setup ----------
def seed():
    if db.find_user_by_email(ADMIN_EMAIL) is None:
        salt = secrets.token_hex(16)
        db.insert_user("Library Admin", ADMIN_EMAIL, None, None, "admin", _hash(ADMIN_PASSWORD, salt), salt)
    if db.count_books() == 0:
        samples = [
            ("101", "Software Architecture in Practice", "Len Bass", "Paul Clements", "Software Architecture", "architecture, design", 3),
            ("102", "Clean Architecture", "Robert C. Martin", "", "Software Architecture", "layers, design", 2),
            ("103", "Design Patterns", "Erich Gamma", "Richard Helm", "Software Engineering", "patterns, oop", 2),
            ("104", "Principles of Electronics", "V.K. Mehta", "Rohit Mehta", "Electronics", "diodes, transistors", 4),
            ("105", "Object-Oriented Programming in C++", "Robert Lafore", "", "Programming", "c++, oop", 3),
            ("106", "Numerical Methods for Engineers", "Steven Chapra", "Raymond Canale", "Mathematics", "numerical computing", 2),
            ("107", "Digital Design", "M. Morris Mano", "Michael Ciletti", "Digital Systems", "verilog, logic", 2),
            ("108", "Embedded Systems with Arduino", "Jack Purdum", "", "Embedded Systems", "arduino, microcontroller", 1),
        ]
        for s in samples:
            db.insert_book(*s)


# ---------- auth ----------
def register(data):
    name = _clean(data.get("name"), 80)
    email = _clean(data.get("email"), 120).lower()
    password = str(data.get("password") or "")
    roll_no = _clean(data.get("roll_no"), 30)
    dob = _clean(data.get("dob"), 10)

    if not name or not email or not roll_no:
        raise ServiceError("Name, email and roll number are required.")
    if not EMAIL_RE.match(email):
        raise ServiceError("Please enter a valid email address.")
    if len(password) < 6:
        raise ServiceError("Password must be at least 6 characters.")
    if db.find_user_by_email(email):
        raise ServiceError("This email is already registered. Please sign in.", 409)

    salt = secrets.token_hex(16)
    user_id = db.insert_user(name, email, roll_no, dob, "student", _hash(password, salt), salt)
    return _new_session(user_id)


def login(data, role):
    email = _clean(data.get("email"), 120).lower()
    password = str(data.get("password") or "")
    user = db.find_user_by_email(email)
    if user is None or _hash(password, user["salt"]) != user["password_hash"]:
        raise ServiceError("Wrong email or password.", 401)
    if user["role"] != role:
        raise ServiceError("This is not an admin account." if role == "admin" else "This is an admin account. Use Admin Login.", 403)
    return _new_session(user["id"])


def _new_session(user_id):
    token = secrets.token_urlsafe(32)
    db.insert_session(token, user_id)
    return token, public_user(db.find_user_by_id(user_id))


def logout(token):
    if token:
        db.delete_session(token)


def current_user(token):
    if not token:
        return None
    return db.find_session_user(token)


# ---------- books ----------
def list_books(q=""):
    return [dict(r) for r in db.list_books(_clean(q, 100))]


def add_book(data):
    code = _clean(data.get("code"), 20)
    title = _clean(data.get("title"), 150)
    author1 = _clean(data.get("author1"), 80)
    subject = _clean(data.get("subject"), 80)
    try:
        copies = int(data.get("copies") or 1)
    except ValueError:
        raise ServiceError("Copies must be a number.")
    if not code or not title or not author1 or not subject:
        raise ServiceError("Book code, name, author and subject are required.")
    if copies < 1 or copies > 500:
        raise ServiceError("Copies must be between 1 and 500.")
    if db.find_book_by_code(code):
        raise ServiceError(f"A book with code {code} already exists.", 409)
    book_id = db.insert_book(code, title, author1, _clean(data.get("author2"), 80), subject,
                             _clean(data.get("tags"), 300), copies)
    return dict(db.find_book(book_id))


def delete_book(book_id):
    book = db.find_book(book_id)
    if book is None:
        raise ServiceError("Book not found.", 404)
    if book["available"] < book["copies"]:
        raise ServiceError("This book is issued to a student. It must be returned first.", 409)
    db.delete_book(book_id)


# ---------- students ----------
def list_students(q=""):
    return [dict(r) for r in db.list_students(_clean(q, 100))]


# ---------- issue / return ----------
def issue_book(user, book_id):
    book = db.find_book(book_id)
    if book is None:
        raise ServiceError("Book not found.", 404)
    if book["available"] <= 0:
        raise ServiceError("Sorry, no copy of this book is available right now.", 409)
    if db.active_issue_for(user["id"], book_id):
        raise ServiceError("You already have this book.", 409)
    if db.count_active_issues(user["id"]) >= MAX_BOOKS:
        raise ServiceError(f"You can keep at most {MAX_BOOKS} books. Please return one first.", 409)
    today = date.today()
    issue_id = db.insert_issue(user["id"], book_id, today.isoformat(),
                               (today + timedelta(days=LOAN_DAYS)).isoformat())
    return _issue_dict(db.find_issue(issue_id))


def return_book(user, issue_id):
    issue = db.find_issue(issue_id)
    if issue is None:
        raise ServiceError("Record not found.", 404)
    if user["role"] != "admin" and issue["user_id"] != user["id"]:
        raise ServiceError("You can only return your own books.", 403)
    if issue["returned_at"]:
        raise ServiceError("This book is already returned.", 409)
    fine = calc_fine(issue["due_at"])
    db.mark_returned(issue_id, date.today().isoformat(), fine)
    return _issue_dict(db.find_issue(issue_id))


def list_issues(user):
    if user["role"] == "admin":
        rows = db.list_issues(active_only=True)
    else:
        rows = db.list_issues(user_id=user["id"])
    return [_issue_dict(r) for r in rows]


def stats():
    return db.stats()
