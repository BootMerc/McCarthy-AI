# Self-hosted operations runbook

This runbook covers routine backups, disaster recovery and code/schema upgrades for the Docker Compose
deployment. Run the commands from the repository root in Windows PowerShell 5.1 or PowerShell 7+.
The operator scripts use the current Compose project and the `.env` file in this checkout.

## Persistent data and recovery boundary

The deployment has two application data stores that must be backed up together:

- PostgreSQL (`postgres_data`): accounts, sessions, datasets and versions, ingestion/training jobs,
  experiments, model registry records, deployments and API-key digests.
- Application storage (`storage_data`, mounted at `/app/storage`): uploaded source files, Parquet
  snapshots, model artifacts, manifests and other managed files.

The backup script stops the API, frontend and both workers before reading these stores. It allows up
to 30 minutes for Celery workers to complete their warm shutdown; tasks that outlive that timeout
rely on the durable worker-lease recovery described below. PostgreSQL stays online for `pg_dump`; a
one-shot helper mounts the same storage volume while all application writers are stopped. The resulting
directory contains `database.dump`, `storage.tar.gz` and a `manifest.json` with the Alembic revision,
source Git commit, file sizes and SHA-256 digests.

Redis is intentionally not included. It carries Celery broker messages, cache entries and ephemeral
rate-limit state; the durable application/job records live in PostgreSQL. Restore flushes Redis DB 0
to prevent old queued messages from being replayed against restored records. Authentication
rate-limit history is reset as part of that operation.

Queued and running work is recoverable from PostgreSQL. The `worker-ingest` service runs Celery Beat
and periodically republishes due ingestion/training jobs while reconciling expired worker leases.
With default settings, dispatch runs every 15 seconds, a queued job is eligible for redispatch after
its 60-second dispatch grace, and an unrefreshed worker lease becomes stale after 120 seconds. These
values are configurable. After restore, keep `worker-ingest` running (or start it with the normal
Compose stack) and allow the configured grace/lease windows to elapse; do not manually recreate task
messages from the old Redis queue.

The `.env` file and its secrets are intentionally excluded. Preserve `SECRET_KEY`, `API_KEY_PEPPER`,
`AUTH_RATE_LIMIT_PEPPER`, `POSTGRES_PASSWORD` and the rest of the operator configuration separately
in an encrypted password manager or secrets backup. Losing `API_KEY_PEPPER` makes existing
deployment API keys unusable; changing `SECRET_KEY` invalidates CSRF tokens. Keep the PostgreSQL
password aligned with `POSTGRES_PASSWORD` and `DATABASE_URL` in `.env`.

Backups contain private user data and model artifacts and are **not encrypted by the scripts**. Store
them on an access-controlled, encrypted disk or encrypt them before moving them off-host. Do not
commit backups, attach them to public issues, or store them in a public cloud bucket. The repository
ignores the default `backups/` directory.

## Create a backup

Start the normal Compose stack first, then run:

```powershell
docker compose up --detach
.\scripts\backup.ps1
```

The script refuses to run without a healthy Docker engine, valid Compose configuration, a running
PostgreSQL service and an existing `storage_data` volume. It stops the API, frontend and workers to
establish a consistent snapshot (allowing up to 30 minutes for worker warm shutdown), validates the
PostgreSQL dump and storage archive, writes the manifest last, then restarts only the application
services that were running beforehand. When called by `upgrade.ps1`, it intentionally leaves those
services stopped so no writes can occur between the snapshot and the code update.

The default destination is a uniquely named folder under `backups/`. A specific destination may be
provided, but it must not already exist:

```powershell
.\scripts\backup.ps1 -Destination "D:\McCarthyBackups\before-upgrade-2027-01-01"
```

Copy the complete backup folder and the separately protected `.env`/secrets backup to independent
storage. Keep multiple generations; a backup on the same disk as the running database is not a
disaster-recovery plan. Retention should reflect the value and regeneration cost of uploaded data and
trained artifacts.

## Restore a backup

Restore is destructive. It replaces the configured PostgreSQL database and every file under
`/app/storage`; it does not merge data. First check out the intended application code version, place
the matching `.env` back in the checkout, and ensure its database credentials and required
application secrets are correct. Review the backup manifest and execute:

```powershell
.\scripts\restore.ps1 -BackupPath "D:\McCarthyBackups\mccarthy-20270101T120000Z-a1b2c3d4"
```

The script checks the manifest format, exact expected filenames, file sizes and SHA-256 digests. A
`-WhatIf` run validates the manifest and file hashes without requiring a running Docker engine or
changing data. A real restore first builds the checked-out backend and frontend images, then starts
PostgreSQL and Redis, stops application writers (allowing up to 30 minutes for worker shutdown),
validates the custom-format database dump and storage archive before changing persistent data, then
prompts before replacement. The database is dropped and recreated,
the archive is restored using a staging directory and rollback of the storage-volume file swap, Redis
DB 0 is flushed, and Alembic upgrades the restored schema to the current checked-out code's head. It
recreates only application services that were running before the restore so they use the checked-out
images rather than potentially stale stopped containers.

After restore, confirm that the API is healthy and inspect the application in a browser:

```powershell
docker compose up --detach
docker compose ps
docker compose logs --tail 100 api migrate worker-ingest worker-train
```

The restore script preserves the service state that existed before the restore. The `up` command is
required when the application was fully stopped beforehand; it is harmless when the previously
running services have already been recreated.

If restore fails after the database replacement begins, the script deliberately leaves application
services stopped. Inspect the error and Compose logs; do not expose the partially restored instance.
The original backup folder is never modified by restore, so it can be retried. A failed database
restore may leave the target database incomplete and requires another restore attempt.

For a rollback after a code upgrade, check out the pre-upgrade commit recorded in the backup
manifest, rebuild that version's images, restore the backup with that code checked out, and then
start the stack:

```powershell
git checkout <pre-upgrade-commit>
docker compose build
.\scripts\restore.ps1 -BackupPath "<pre-upgrade-backup-folder>"
docker compose up --detach
```

Restoring with the matching older code avoids applying newer migrations during rollback. Do not run
Alembic downgrade as a substitute for restoring a known-good database and storage pair.

## Upgrade the application

The normal operator upgrade is:

```powershell
.\scripts\upgrade.ps1
```

The script requires a clean Git working tree and a branch with an upstream. It creates and validates a
pre-upgrade backup while keeping application writers stopped continuously after the snapshot, runs
`git pull --ff-only`, validates the updated Compose configuration, builds the backend and frontend
images, then starts the Compose stack with `--wait`. The existing `migrate` service applies Alembic
migrations before the API and workers can start. The output records the old/new Git commits and the
backup directory.

The script does not automatically reverse a failed migration or check out old source. If the pull or
build fails, application writers remain stopped and the pre-upgrade backup is retained. If the final
Compose startup fails, some services may already be running; inspect `docker compose ps` and
`docker compose logs migrate api` before exposing the app. Then either fix forward or follow the
rollback procedure above. Never delete the pre-upgrade backup until the updated app is verified and a
new backup exists.

## Operational boundaries

- The Compose PostgreSQL image currently targets major version 18. A normal application update does
  not perform a PostgreSQL major-version upgrade. Treat a change to the `postgres:` image major as a
  separate database migration project with its own tested backup/restore plan.
- `pg_dump`/`pg_restore` protect the configured application database, not PostgreSQL roles or other
  databases in the same server. The Compose `POSTGRES_USER` is recreated from the target `.env`.
- Do not delete named volumes with `docker compose down --volumes`; doing so removes the live data
  stores. Ordinary `docker compose down` leaves them intact.
- Test recovery periodically using an isolated Compose project and separate volume names. Confirm
  database readiness, file presence, a representative dataset and artifact, login, and a model
  workflow before trusting the backup schedule.
- The scripts target one Compose replica per service. Horizontal scaling or an external database /
  storage backend needs a separate backup procedure.
