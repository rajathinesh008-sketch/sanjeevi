# Connect LabDrop to Neon PostgreSQL

LabDrop already stores student/faculty/admin accounts, groups, submissions metadata,
announcements, settings, and activity logs through SQLAlchemy. These records all
use the same database configured by `DATABASE_URL`. If it is unset, the app uses
a local SQLite file (`instance/labdrop_permanent.db`); on hosts with ephemeral
disks, that local file may not survive redeploys. Point `DATABASE_URL` to Neon
for durable hosted database storage.

## Configure Neon

1. In the Neon console, create or select a project and database, then copy its
   PostgreSQL connection string. Use the pooled connection string for a web app
   if Neon recommends it for your deployment. Keep the `sslmode=require`
   parameter.
2. In your hosting provider's environment/secrets settings, set:
   - `DATABASE_URL` to the full Neon connection string
   - `SECRET_KEY` to a long random secret (do not use the development default)
   - `SESSION_COOKIE_SECURE=true` when the app is served over HTTPS
   - `UPLOAD_FOLDER` to a persistent volume path, or move uploads to object
     storage
3. Install dependencies with `pip install -r requirements.txt`. The project
   includes `psycopg[binary]`; PostgreSQL URLs are routed through the psycopg 3
   SQLAlchemy dialect.
4. Run database migrations against the same environment that the web app uses:

   ```bash
   flask --app app db upgrade
   ```

5. Deploy/restart the web service and test account registration and login.
   The first administrator is created through **Admin Register**. Then register
   faculty and students, or sign into existing accounts that are already in the
   Neon database.

For local testing with Neon, place the URL in an untracked `.env` file. Do not
paste credentials into source code, commit `.env`, or share the connection URL.
If a Neon password was exposed, rotate it in Neon and update the deployment
secret.

## Persistence boundaries

- Account and workspace database records are durable in Neon and shared by all
  app instances configured with the same `DATABASE_URL`.
- Login state is a signed Flask session cookie; `SECRET_KEY` must remain stable
  across restarts and instances. The user record itself is read from the
  configured database.
- Uploaded assignment files are stored on disk by default, not in Neon. A
  database migration alone will not make those files durable; configure a
  persistent volume or object storage for `UPLOAD_FOLDER`.
- Neon does not automatically copy existing local SQLite records. If you have
  existing users/data, migrate or export/import them before switching the
  production app to the new database. Back up first and never run destructive
  schema commands such as `drop_all()`.

The repository does not contain a Neon credential, so a live connection cannot
be checked until `DATABASE_URL` is configured in your environment. The app is
ready to use that variable once configured.
