# 📚 Library Management System — Software Architecture Project

A web-based Library Management System, taken from GitHub, **debugged**, improved and **deployed on AWS EC2**.

- **Original code:** https://github.com/rajpra808/Library-Management-System (HTML, CSS, JavaScript + Firebase, 2019)
- **Live website:** `http://<EC2-PUBLIC-IP>`
- **Demo admin:** `admin@gmail.com` / `admin@123` (students create their own account)

---

## 1. What the system does

| Admin (Librarian) | Student |
|---|---|
| Dashboard: books, copies, students, issued, overdue | Sign up / sign in |
| Add / delete / search books | Search books |
| See and search all students | Issue a book (max 3, for 14 days) |
| See issued books, mark returned, see fines | Return a book, see due dates and fines |

## 2. Debugging report (bugs found in the original code)

| # | Bug in original code | Effect | Fix |
|---|---|---|---|
| 1 | Firebase keys belonged to the original author's 2019 project | Login and data did not work for us; we had no control over the database | Built our own server + SQLite database |
| 2 | `user_login.js` → `login()` only allowed `admin@gmail.com` | **Normal students could never log in** | Proper login for every registered student |
| 3 | No code to issue or return books (`books` array always empty) | Main library feature missing | Added issue / return with due date and fine |
| 4 | Search bars had no JavaScript at all (and two inputs had the same `id`) | Search did nothing | Live search on books and students |
| 5 | `index.html` loads `/__/firebase/init.js` | 404 error on any host except Firebase Hosting | Removed |
| 6 | jQuery loaded over `http://` in `usr_login.html` | Blocked by browsers on secure pages | Removed jQuery, plain JavaScript |
| 7 | Data added to the page with string `+` (no escaping) | XSS: a book name with `<script>` would run code | All text escaped (`esc()` function) |
| 8 | Sign-up created the auth user and the profile at the same time, errors ignored | Half-created accounts; alert showed only "error" | One server call, clear error messages |
| 9 | Student logout redirected to `admin_login.html` | Wrong page | Logout goes to the home page |
| 10 | `admin_portal.js` crashed if a user had no `books` field | Student list did not load | Count comes from the database |
| 11 | `add_book.html` form closed with `</div>` instead of `</form>` | Invalid HTML | Fixed |
| 12 | Search icon loaded from an outside `http://` site; "Buy Books" page had real people's phone numbers | Broken image, privacy problem | Removed |
| 13 | Same Firebase config copy-pasted in 5 files | Hard to maintain | One shared `api.js` + one server |

## 3. Architecture

### Layered pattern
```
┌──────────────────────────────────────────────────────────┐
│ Layer 1 – Presentation: public/*.html, css, js  +  server.py (HTTP API) │
├──────────────────────────────────────────────────────────┤
│ Layer 2 – Business logic: app/services.py (rules: max 3 books, 14 days, fine) │
├──────────────────────────────────────────────────────────┤
│ Layer 3 – Data: app/database.py  →  SQLite (library.db)  │
└──────────────────────────────────────────────────────────┘
```
Each layer only talks to the layer directly below it.

### Client–server
Browser (client) ⇄ HTTP/JSON ⇄ Python server on AWS EC2.

### Pipeline (deployment)
```
Code on GitHub → EC2 checks every minute (git fetch) → new code? → pull → restart website → live
```

### API
| Method | Path | Who |
|---|---|---|
| POST | /api/register, /api/login, /api/logout | everyone |
| GET | /api/me | everyone |
| GET | /api/books?q= | logged in |
| POST / DELETE | /api/books, /api/books/{id} | admin |
| GET | /api/students?q=, /api/stats | admin |
| GET / POST | /api/issues | logged in / student |
| POST | /api/issues/{id}/return | owner or admin |

## 4. Run on your laptop (Windows)
Install Python 3, then in this folder:
```
python server.py
```
Open http://localhost:8000

## 5. Deploy on AWS EC2
1. Launch instance → **Ubuntu 24.04**, type **t2.micro / t3.micro** (free tier).
2. Security group: allow **HTTP (port 80)** from anywhere.
3. Advanced details → **User data** → paste `deploy/ec2-user-data.sh`.
4. Launch, wait 2–3 minutes, open `http://<Public IPv4 address>`.
5. Attach an **Elastic IP** so the IP never changes.

## 6. Tech
HTML, CSS, JavaScript · Python 3 (standard library only) · SQLite · AWS EC2 · GitHub
