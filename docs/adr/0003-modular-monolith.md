# 3. One service with layers inside

**Status:** accepted

## Context

The prototype had four Flask programs on three ports, sharing SQLite files. Three of them contained copies of the
detection code. They could not be deployed separately, because they shared a database, and fixing a bug meant finding
every copy.

## Decision

One FastAPI service that also serves the built client. Boundaries are Python packages with one-way imports:
`api → services → domain, ml, db`.

## Consequences

- One command to run and one thing to deploy. The client and API share an origin, so CORS is not needed.
- A payment, its rule hits and its case are saved in one transaction.
- Everything scales together. Scoring and the queue have very different load, so scoring would be the first part to move
  out. It already sits behind `ScoringService`.
