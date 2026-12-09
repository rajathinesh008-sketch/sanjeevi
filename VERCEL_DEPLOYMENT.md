# Deploy LabDrop on Vercel

LabDrop's Flask app is exposed as a Vercel Python Function at `api/index.py`.
The Vercel configuration routes application URLs through Flask and packages
its templates, static assets, and Alembic migrations with the function.

## Required Vercel environment variables

Configure these in the Vercel project settings for Preview and Production:

- `DATABASE_URL`: Neon PostgreSQL connection URL. Keep Neon's `sslmode=require`
  parameter. The application uses the `psycopg` 3 dialect.
- `SECRET_KEY`: a long, randomly generated secret, identical across deployments.
- `SESSION_COOKIE_SECURE`: `true` when the site uses HTTPS.

The app deliberately refuses to start on Vercel if `DATABASE_URL` is missing;
SQLite on a serverless filesystem is not a durable database. Keep credentials in
Vercel's environment-variable settings; never commit them to the repository.

## Deploy

1. Import `rajathinesh008-sketch/sanjeevi` into Vercel and select the branch
   containing this Vercel configuration.
2. Add the required environment variables above, then deploy.
3. Before using the app, apply its migrations against the same Neon database.
   For example, with Vercel CLI installed and the project linked, pull the
   environment locally and run:

   ```bash
   vercel env pull .env.local
   python -m pip install -r requirements.txt
   flask --app app db upgrade
   ```

4. Open the Vercel deployment URL and create the first administrator at
   **Admin Register**, or sign in with accounts already present in Neon.

## Persistence limitations

Neon persists database records (accounts, groups, workspace metadata, and
activity). Vercel function instances are ephemeral: files written to `/tmp` are
not durable across invocations or deployments. LabDrop currently stores uploaded
assignment files on disk, so file uploads need a persistent external object
store or storage service to be durable. Setting `UPLOAD_FOLDER` to a Vercel
filesystem path does not make uploads persistent.

Existing local SQLite data is not copied to Neon automatically. Back it up and
migrate/import it separately before switching production traffic. Do not run
`db.drop_all()` on a live database.
