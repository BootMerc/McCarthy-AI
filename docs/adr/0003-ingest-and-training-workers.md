# ADR-0003: Separate ingest and training workers, Parquet snapshots

- Status: Accepted
- Implemented in: Phase 1 (worker and queue configuration), Phase 3 (ingest), Phase 5 (training)

## Context

Parsing an uploaded file and training a model are both slow and memory hungry. Doing either
inside a web request ties up the API process and makes a hostile file a denial-of-service
vector. A single shared worker would also let a long training job block every upload.

## Decision

- An upload streams to disk with the size cap enforced while streaming. A worker on the
  dedicated `ingest` queue then parses it, infers column types and writes a Parquet snapshot.
  The raw file stays immutable.
- Excel files are read with python-calamine (`.xlsx` and legacy `.xls`), CSV files with
  pandas after encoding detection. Every column is read as text first and our own type
  inference runs afterwards, so identifiers such as `01234` keep their leading zeros.
- Training runs on the `training` queue. Two worker services run from the same image:
  `worker-ingest` and `worker-train`.
- Celery's result backend is off. Postgres is the source of truth for job state. Tasks use
  late acknowledgement and a prefetch of 1, and a worker claims a job with an atomic
  `UPDATE ... WHERE status = 'queued'`, so a redelivered message cannot train twice. Running
  tasks send a heartbeat, and a status read that finds a stale heartbeat marks the job failed.
  The Redis visibility timeout is set above the hard time limit.
- Redis runs with AOF persistence, a `maxmemory` limit and the `noeviction` policy, so a full
  broker fails loudly instead of dropping queued jobs.
- Workers always run in Linux containers. Celery does not support Windows.

## Consequences

- One more Compose service than a single-worker design. In exchange, uploads never wait behind
  a long training run.
- A Redis restart without persistence would lose queued messages, which is why AOF is on.
  Postgres still holds every job's status.

## Design evidence (scratch sandbox, Python 3.12.3, not repository verification)

- Default CSV type inference turned the text `01234` into the integer 1234.
- python-calamine read a one-million-cell workbook in 1.2 s, against 5.9 s for openpyxl, and
  read a legacy `.xls` file.
- A Parquet round trip preserved dtypes, including pandas 3's `str` and datetime types.

## Verification

Phase 1 verifies queue bindings and a smoke task per queue. Phases 3 and 5 add ingest and
training tests, including killing a worker mid-job.
