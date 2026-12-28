# Local storage

## SQLite (default)

`STORAGE_MODE=SQLITE` (the default) stores all research runs, plans, verification checks, and sources in a single local file at `data/openresearch.db` (`SQLITE_PATH`). No external database server or credentials are required—tables are created automatically on startup, and Alembic migrations (`alembic upgrade head`) also target SQLite by default.

- Foreign keys (`PRAGMA foreign_keys=ON`) are enabled per connection.
- Recent history lists the latest 30 rows while older IDs remain queryable via `/api/v1/research/{id}`.

## JSON Demo Mode

`STORAGE_MODE=DEMO` uses `data/history.json`, retains the latest 30 entries, and replaces the file atomically. Older Day 1 records receive deterministic IDs when read. Switching modes leaves existing records in place and does not import them.

## MySQL 8.0+ (optional)

For shared or production deployments, install the optional MySQL driver and point `STORAGE_MODE=MYSQL` at a running MySQL server:

```sql
CREATE DATABASE openresearch CHARACTER SET utf8mb4;
CREATE USER 'openresearch'@'localhost' IDENTIFIED BY 'replace-with-a-local-secret';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, DROP, REFERENCES
ON openresearch.* TO 'openresearch'@'localhost';
```

```powershell
pip install -r requirements-mysql.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `STORAGE_MODE=MYSQL` and `MYSQL_PASSWORD` in `.env`, then run:

```powershell
alembic upgrade head
uvicorn app.main:app
```

On HTTP 503 check connectivity, credentials, and migration status. No silent storage switch occurs. Restore `STORAGE_MODE=SQLITE` (or `DEMO`) and restart to switch back.
