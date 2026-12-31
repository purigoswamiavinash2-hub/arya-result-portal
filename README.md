# Arya College Examination Result Portal

**Live Site:** [https://arya-result-portal.vercel.app](https://arya-result-portal.vercel.app)

A clean, secure **Dual-Portal Student Result Management System** built with **Python** (standard library only, zero `pip` installs) and modern **HTML / Tailwind CSS / JavaScript**.

[![Live Demo](https://img.shields.io/badge/Live_Portal-Vercel-0f294a?style=for-the-badge&logo=vercel)](https://arya-result-portal.vercel.app)
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/purigoswamiavinash2-hub/arya-result-portal)

## Screenshots

| Student Portal (Public Result Card) | Admin / Programmer Console |
| --- | --- |
| ![Student Portal](screenshots/student_result_portal.png) | ![Admin Console](screenshots/admin_portal_console.png) |

## Files Included

| File | Role |
| --- | --- |
| `index.html` | **Public Student Portal (`/`)** — Roll Number lookup, official Statement of Marks, **Print / Save PDF**, aggregate stats only (no edit/delete/full list exposed) |
| `admin.html` | **Protected Admin / Programmer Portal (`/admin`)** — Login screen, Add/Edit/Delete students, Import/Export `.json` & `.txt`, Change Password, Print Marksheet |
| `server.py` | **Secured Python Backend** — Salted PBKDF2-SHA256 authentication, `HttpOnly` session cookies, blocks direct access to `.json`/`.txt`/`.py` files |
| `result_management.py` | **Python CLI App** — Menu-driven CLI synced with `students.json` & `student_results.txt` (option `10` resets Admin Password) |
| `students.json` | Primary JSON student database |
| `student_results.txt` | Legacy Python dict-per-line export (auto-synced on save) |
| `start_portal.bat` | One-click Windows launcher |
| `render.yaml` / `Procfile` | Ready-to-deploy Render configuration |

## Run Locally

```bash
python server.py
```

- **Student Portal:** `http://127.0.0.1:8000/`
- **Admin Portal:** `http://127.0.0.1:8000/admin`
- **Default Admin Login:** Username `admin` | Password `arya@2026` *(change anytime inside Admin Portal -> Password, or via CLI option `10`)*

### CLI Mode
```bash
python result_management.py
```

## Deploy Live (Free on Render)

1. Click the **Deploy to Render** button above (or go to [render.com](https://render.com) -> **New -> Blueprint** and select `purigoswamiavinash2-hub/arya-result-portal`).
2. Set `ADMIN_PASS` to your own strong password in Render environment variables.
3. Click **Deploy** — you will get a live HTTPS link for both `/` (Student Portal) and `/admin` (Admin Portal).

> Note: On Render's free tier, local file changes to `students.json` may reset when the container restarts. For permanent cloud edits, connect a persistent disk or external database (e.g., Supabase/Postgres).

## Security Highlights
- Student Portal only calls `GET /api/stats` and `GET /api/result?roll=<ROLL>` (never exposes other students' records).
- All `/api/admin/*` endpoints require an authenticated session cookie (`401` otherwise).
- Passwords are stored salted & hashed with PBKDF2-SHA256 in `admin_config.json` (excluded from Git via `.gitignore`).
- Direct HTTP access to `students.json`, `student_results.txt`, `admin_config.json`, and `*.py` files is blocked (`404`).
