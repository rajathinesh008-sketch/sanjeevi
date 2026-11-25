# LabDrop

LabDrop is a full-stack laboratory submission management system for students,
faculty and administrators. It uses Flask, a permanent SQLAlchemy database and
a premium black-and-royal-gold interface.

Three independent roles share one application:

| Role | Sign-in method | Main capabilities |
| --- | --- | --- |
| Student | Roll number + date of birth | Upload, download and delete their own files; see groups, faculty notes and notifications |
| Faculty | Faculty name + shared admin password | Create/edit/delete groups, add students, send notes, review group submissions and download a ZIP |
| Admin | Email + personal password | Activation management, faculty announcements, activity log, shared password and up to 3 administrator accounts |

## Tech stack

- Python 3.11+ (tested on Python 3.14)
- Flask 3, Flask-SQLAlchemy, Flask-Migrate/Alembic
- Flask-WTF for CSRF protection
- SQLite for local development, PostgreSQL for production
- Plain HTML/CSS/JavaScript with a responsive sidebar layout

## Project layout

```text
.
├── app.py                     Application factory, routes, auth and uploads
├── config.py                  Environment, database, upload and cookie settings
├── models.py                  Students, faculty, admins, groups, notes, submissions...
├── migrations/                Alembic migration history
├── instance/                  Local permanent SQLite database (git-ignored)
├── uploads/                   Student uploads (git-ignored, .gitkeep retained)
├── static/css/style.css       Black/royal-gold theme
├── static/js/app.js           Sidebar and tab interactions
├── templates/                 Login, registration and role dashboards
├── tests/                     Pytest suite
├── requirements.txt           Runtime dependencies
├── requirements-dev.txt       Runtime + test dependencies
├── Procfile                   Gunicorn process for deployment
└── .env.example               Environment variable template
```

## Local setup (Windows 11 + VS Code)

1. Open the project folder in VS Code and open a PowerShell terminal.
2. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies (use `requirements.txt` if you do not need pytest):

   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r requirements-dev.txt
   ```

4. Optionally create a local environment file and edit it:

   ```powershell
   Copy-Item .env.example .env
   ```

   At minimum set a long random `SECRET_KEY` for anything beyond local
   experimentation:

   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

5. Apply the database migrations. This creates `instance/labdrop_permanent.db`
   on first run without deleting existing data:

   ```powershell
   flask --app app db upgrade
   ```

6. Start the application:

   ```powershell
   flask --app app run --debug
   ```

   Alternatively run `python app.py`, which listens on
   `http://127.0.0.1:5000`.

7. Open `http://127.0.0.1:5000`.

### Unix / macOS commands

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
flask --app app db upgrade
flask --app app run --debug
```

## First-run workflow

1. Open **Admin Register** and create the first administrator. This first
   account creates both the administrator password and the initial **shared
   admin password** used by faculty. The registration form is only open while
   no administrator exists.
2. Faculty members open **Faculty Register** and use the shared admin password.
3. Students open **Student Register** and create an account with roll number,
   full name and date of birth. The date of birth is hashed; students sign in
   with their roll number and date of birth.
4. Additional administrators (up to 3) can be created from
   **Admin → Settings → Administrators**.

## Database and permanent data

The default local database is:

```text
instance/labdrop_permanent.db
```

In production set `DATABASE_URL` to PostgreSQL:

```text
postgresql://user:password@host:5432/labdrop
```

Both `postgres://…` and `postgresql://…` URLs are accepted; the application
normalizes the former for SQLAlchemy 2.

Apply schema changes only with migrations:

```powershell
flask --app app db migrate -m "describe the change"
flask --app app db upgrade
```

> **Never run `db.drop_all()` or delete the database in a live installation.**
> The test suite uses a separate in-memory database and never touches
> `instance/labdrop_permanent.db`.

### Backup

Stop the application first, then copy the database and the uploads folder.

SQLite (PowerShell):

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
Copy-Item instance\labdrop_permanent.db "backups\labdrop-$stamp.db"
Copy-Item uploads "backups\uploads-$stamp" -Recurse
```

PostgreSQL:

```bash
pg_dump "$DATABASE_URL" --format=custom --file=labdrop-backup.dump
tar -czf uploads-backup.tar.gz uploads/
```

### Restore

SQLite: stop the application, replace `instance/labdrop_permanent.db` with the
backup file, and restore the matching uploads folder.

PostgreSQL:

```bash
pg_restore --clean --if-exists --dbname="$DATABASE_URL" labdrop-backup.dump
tar -xzf uploads-backup.tar.gz
```

Always restore a database backup together with the uploads folder from the
same point in time.

## File uploads

- Allowed types: PDF, DOC, DOCX, ZIP and TXT.
- Maximum request/file size: 20 MB (configurable with `MAX_CONTENT_LENGTH`).
- Files are stored below `UPLOAD_FOLDER` in a folder named
  `<ROLL_NUMBER>_<SANITIZED_STUDENT_NAME>`.
- Stored names receive a UUID prefix; the original name is preserved for
  display and download.
- Paths are resolved and checked against the upload root before any file is
  downloaded or deleted.
- A student can only attach a submission to a group they actually belong to.

In production `UPLOAD_FOLDER` must point to a persistent disk. Do not rely on
an ephemeral container filesystem.

## Tests

```powershell
python -m pytest tests/ -v
```

The suite covers student registration/login/upload isolation, faculty group
CRUD, notes, announcements, admin activation and administrator limits, ZIP
downloads, CSRF enforcement, role permissions and PostgreSQL URL
normalization.

## Deployment checklist

1. Set environment variables:
   - `SECRET_KEY` – long random value
   - `DATABASE_URL` – PostgreSQL connection string
   - `UPLOAD_FOLDER` – persistent upload directory
   - `SESSION_COOKIE_SECURE=true` (HTTPS only)
2. Run `flask --app app db upgrade` during release.
3. Serve with the included Procfile:

   ```text
   web: gunicorn "app:app" -w 2 -b 0.0.0.0:$PORT
   ```

4. Back up the database and uploads folder regularly.
5. Serve over HTTPS so secure session cookies work.

## Security notes

- Passwords are stored with Werkzeug PBKDF2 hashes; dates of birth are stored
  as SHA-256 hashes and are never displayed in full.
- All state-changing forms are CSRF-protected.
- Sessions are signed, HTTP-only and SameSite=Lax; set secure cookies in
  production.
- Role checks are enforced on every dashboard, upload, note and admin route.
- Database access uses SQLAlchemy ORM queries and parameter binding.
- Uploaded filenames use `secure_filename`, extension allow-lists, UUID storage
  names and upload-root path checks.

## Troubleshooting

- **`No such command 'db'`** – run commands through the application entry point:
  `flask --app app db upgrade`.
- **Login redirects immediately** – a session is already active; use the
  **Logout** button in the sidebar before signing in as another role.
- **PostgreSQL connection error** – check that `DATABASE_URL` uses
  `postgresql://` (or `postgres://`, which is converted automatically) and that
  `psycopg[binary]` is installed.
- **Uploads disappear after redeploy** – `UPLOAD_FOLDER` is not on a persistent
  volume.
- **CSRF errors** – refresh the page so a fresh token is issued, and keep
  `SECRET_KEY` stable across restarts.
