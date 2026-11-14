# duckgate

[![Tests](https://github.com/vinpereira/duckgate/actions/workflows/test.yml/badge.svg)](https://github.com/vinpereira/duckgate/actions/workflows/test.yml)
[![Lint](https://github.com/vinpereira/duckgate/actions/workflows/lint.yml/badge.svg)](https://github.com/vinpereira/duckgate/actions/workflows/lint.yml)
[![PyPI](https://img.shields.io/pypi/v/duckgate)](https://pypi.org/project/duckgate/)
[![Python versions](https://img.shields.io/pypi/pyversions/duckgate)](https://pypi.org/project/duckgate/)
[![License](https://img.shields.io/pypi/l/duckgate)](https://github.com/vinpereira/duckgate/blob/main/LICENSE)

Interactive SQL shell over S3 data (Parquet, Iceberg, Delta Lake, CSV, JSON) using DuckDB.

At its core, `duckgate` queries S3 Parquet/Iceberg directly through DuckDB's `httpfs` —
no warehouse, no Athena, no data movement. That's the same engine-level trick behind
DuckDB's current momentum as a fast local alternative for ad hoc analytics on a data
lake. `duckgate` was originally built to solve a narrower annoyance — not having to type
out S3 paths by hand — but that convenience layer sits on top of this same direct-S3
querying, which is the part that actually does the heavy lifting.

## What duckgate adds on top of DuckDB

The SQL engine is unmodified DuckDB — every query, join, and function runs exactly as it
would in the `duckdb` CLI, including querying S3 data ad hoc (see below). Glue is **optional**:
`duckgate` is a thin orchestration layer for querying S3 as SQL tables, with or without a
Glue Data Catalog behind it.

| | Plain DuckDB | duckgate |
|---|---|---|
| Query S3 data directly | `SELECT * FROM read_parquet('s3://bucket/prefix/**/*.parquet')` — works today, no setup | Same, plus you can give it a short reusable name (see `[[sources]]` below) |
| Discover tables | Write the full S3 path per table, by hand | `duckgate tables` lists everything from Glue + your named sources |
| AWS credentials | `SET s3_access_key_id=...` or `CREATE SECRET`, manually | Resolved automatically from an AWS profile (SSO or static) |
| Hyphenated names | You quote the identifier yourself | Quoted automatically (`CREATE VIEW "name-with-hyphens"`) |
| Glue location with no wildcard | `read_parquet` won't expand it — "no files found" | `**/*.<format>` appended automatically |
| Point at another environment | Rewrite the query with a different path | `[[sources]]` overrides a Glue table by name, no catalog edits |
| Registering many tables | N/A — you only use what you write | Lazy, on-demand, once per session |
| One broken table (bad perms, empty) | You just don't query what you don't know about | Rest of the catalog keeps working, warning printed |
| Query with no `LIMIT` | No cap | Capped at `[query] default_limit` rows by default (see below) |
| `ST_*` spatial functions | Requires `INSTALL spatial; LOAD spatial;` yourself | Loaded on every connection |

Where plain DuckDB already holds its own: the `duckdb` CLI has its own polished interactive
shell (history, autocomplete, `.mode`) and a `-c "query"` one-shot flag. `duckgate`'s shell is
simpler — its value is coming with S3/Glue already wired in, not out-shelling DuckDB.

### Querying S3 without any config

Because the connection already has `httpfs` loaded and your AWS credentials set, you can
query any S3 path directly — no Glue, no `duckgate.toml` entry, nothing pre-registered:

```sql
SELECT COUNT(*) FROM read_parquet('s3://bucket/prefix/**/*.parquet')
SELECT * FROM iceberg_scan('s3://bucket/some-iceberg-table/')
```

This works in both `-q` and the shell. It's the closest thing to Athena's "query an S3
location directly" — the trade-off is you type the full path every time and it won't show up
in `duckgate tables`/`describe`. Give it a name via `[[sources]]` (below) when you want either
of those.

Pass `--no-glue` to skip Glue catalog discovery entirely for that one invocation (only local
`[[sources]]` stay available) — useful when `[glue] enabled = true` is configured but you
know this particular query doesn't need it.

### Writing results out

duckgate is primarily a read tool, but it doesn't restrict what SQL you run — DuckDB's native
`COPY TO` works in both `-q` and the shell exactly like any other statement, since the
connection already has S3 credentials configured:

```sql
COPY (SELECT * FROM my_table WHERE ...) TO 's3://bucket/prefix/output.parquet' (FORMAT PARQUET)
```

No dedicated duckgate flag or command for this — it's plain DuckDB SQL, this just documents
that it works.

## Install

`duckgate` is a CLI tool, so an isolated install is recommended over a bare `pip install`:

```bash
uv tool install duckgate
# or
pipx install duckgate
```

### DuckDB version

`duckgate` runs your SQL unchanged on whichever DuckDB it's installed with — 1.3.0 or newer,
and a fresh install gets the latest (2.x). DuckDB 2.0 is recommended: its asynchronous I/O
keeps many S3 requests in flight, which matters most for tables made of many small files —
one real ~4,500-file Iceberg table went from ~84s on DuckDB 1.5 to ~13s on 2.0 from a laptop.

DuckDB 2.0 also changed some SQL semantics, and they apply to queries run through `duckgate`
too. The ones most likely to break a saved query:

- Arrow lambdas `x -> x + 1` are rejected; write `lambda x : x + 1`.
- `~` / `!~` match partially: `'abc' ~ 'b'` is now `true`.
- Integer division or modulo by zero (`//`, `%`) raises an error instead of returning `NULL`;
  wrap it in `TRY(...)`.

Full list in DuckDB's [2.0 migration guide](https://duckdb.org/docs/2.0/operations_manual/migration.html).
To stay on DuckDB 1.x: `uv tool install duckgate --with "duckdb<2"`.

## Quick start

```bash
duckgate init          # prompts for a config path (default: ~/.duckgate/config.toml)
duckgate tables        # list available tables
duckgate describe my_table                   # show a table's schema, no registration
duckgate               # open interactive shell
duckgate -q "SELECT COUNT(*) FROM my_table"  # one-shot query
duckgate -f report.sql                       # run a SQL file
duckgate < report.sql                        # ...or pipe it in (same as -f -)
```

`-q`, `-f` and piped input all accept several `;`-separated statements: setup statements
(`SET`, `CREATE TEMP TABLE`, `COPY`, ...) run first, and only the last statement's result is
printed (in `--format table|csv|json`). The default row limit and `--timeout` apply to each
statement on its own — the limit only to the last one.

Output formats: `table` aligns numbers right and text left and shows SQL NULL as `NULL`;
`csv` writes NULL as an empty field; `json` writes a list of objects with dates/timestamps as
ISO 8601 strings and NULL as `null`.

`duckgate init` accepts Enter to take the suggested default, or a path you type (e.g. a local
`duckgate.toml` for a per-project override). Pass `-p`/`--path` to skip the prompt entirely —
handy in scripts: `duckgate init --path duckgate.toml`.

### Interactive shell

- End a statement with `;` to run it — Enter without one starts a new line, so multi-line
  queries can be typed or pasted as-is. Esc+Enter forces a submit; Ctrl+C discards the
  current input; Ctrl+D or `\q` exits.
- `\tables` lists available tables; `\d <table>` shows a table's schema; `\refresh`
  re-discovers Glue tables without leaving the shell (`[[sources]]` and the AWS profile stay as
  loaded at startup).
- Tab completes table names (hyphenated names are inserted already quoted).
- History persists across sessions in `~/.duckgate/history`.
- `\limit N`/`\nolimit` and `\timeout N`/`\notimeout` — see [Query safety](#query-safety).

## Configuration

`duckgate.toml` in the current directory, falling back to `~/.duckgate/config.toml`:

```toml
[aws]
profile = "my-aws-profile"
region  = "eu-central-1"

[glue]
enabled           = true
databases         = []    # empty = all databases
cache_ttl_seconds = 3600  # reuse discovered tables for 1h (default); 0 disables the cache

# [[sources]] name a piece of S3 data you want to query as `name`.
# - If it matches a Glue table name, it overrides that table (e.g. to
#   point at a different environment) without touching the catalog.
# - Without Glue, a source is just a name for wherever your data lives
#   in S3 — a bucket + prefix, no catalog needed.
[[sources]]
name   = "fis_location"
path   = "s3://my-bucket/structured/sqlserver/dev/fis/location/**/*.parquet"
format = "parquet"  # parquet | iceberg | delta | csv | json
```

`[glue] enabled` defaults to `false` — `duckgate` works purely as a named-S3-sources tool with
no Glue Data Catalog required at all, `[[sources]]` is all you need. Set `enabled = true`
explicitly (as in the example above) to also discover tables from Glue.

### Source resolution

- **Glue tables** are discovered automatically from the configured databases, once `[glue]
  enabled = true` is set. A bare Glue table location (no wildcard) is read as
  `location/**/*.<format>`. Iceberg tables are read from the catalog's current
  `metadata_location`, so you always get the table's current snapshot.
  Delta tables (native `table_type = DELTA`, or registered by Spark) are read from the
  table root through the Delta log, so only the current version's files are read.
- **Local `[[sources]]`** entries override Glue tables with the same name — use this to point
  to a specific environment prefix, or to name S3 data that isn't in Glue at all.
- If two Glue tables from different databases share a name, they are registered as
  `database__table_name`.
- **Discovered Glue tables are cached** in `~/.duckgate/cache/` for `[glue] cache_ttl_seconds`
  (default 1h), per profile/region/database list — Glue discovery otherwise costs a second or
  two on every run. Pass `--refresh` (`duckgate --refresh`, `duckgate tables --refresh`,
  `duckgate describe <table> --refresh`) to re-discover now, e.g. right after a table was
  added to Glue. `[[sources]]` are never cached; edits to them apply on the next run.
- `duckgate tables` lists what the catalog *discovers* (what Glue/your `[[sources]]`
  advertise), not just tables that are actually queryable. A table with no matching files or
  bad permissions will still show up in the list and only fails when you query it.
- Tables are registered lazily: a table's DuckDB view is created only the first time a query
  references it in a session (`-q` runs once per process; the shell keeps this per session,
  so a repeated reference to the same table costs nothing).

### Query safety

`-q` and the shell cap any `SELECT`/`WITH` query with no `LIMIT` at `[query] default_limit`
(default 100) — wrapping it as `SELECT * FROM (<query>) LIMIT N`, verified to not defeat
DuckDB's limit pushdown for a plain `SELECT * FROM table`. Override per-invocation with
`--limit N` (`0` disables it), or per-session in the shell with `\limit N`/`\nolimit`.

This **doesn't help aggregates** — `COUNT(*)`/`GROUP BY` still has to scan the whole table to
produce its one output row no matter what wraps around it. When default-limiting doesn't
apply (disabled, or a statement shape that isn't a plain `SELECT`/`WITH`), you get a plain
stderr warning instead so you know a big scan might be about to happen.

A query can also be capped by wall-clock time via `[query] timeout_seconds` (default `0`,
disabled), `--timeout N`, or the shell's `\timeout N`/`\notimeout`. Unlike the row limit, this
*does* bound an aggregate's scan time — after N seconds the query is canceled outright
(`Error: query canceled: exceeded Ns timeout`), regardless of what shape the query is.

When a query that reads Glue tables times out or takes at least `[query] slow_hint_seconds`
(default `60`, `0` disables it), `duckgate` prints a hint on stderr naming those tables as
Athena identifiers (`"db"."table"`) — Athena runs in-region, which matters most for tables
made of many small files, where every file is a separate S3 request. Nothing is run on
Athena for you.

## AWS credentials

Uses the AWS profile from `[aws] profile`, resolved via `boto3.Session(profile_name=...)`.
Works with `aws sso login` and static credentials directly. Expiring credentials (SSO,
assumed roles) are refreshed automatically before each shell query, so a long-running shell
keeps working past the usual 1h credential lifetime — until the SSO session itself expires,
at which point queries fail with an error until you run `aws sso login` again. Tools that only export temporary
credentials into your shell's environment (e.g. Granted `assume`) are **not** picked up,
since a named profile lookup ignores ambient environment variables — configure the profile's
`credential_process` if you want a tool like that to work transparently.

## Supported formats

| Format  | How                                                  |
| ------- | ----------------------------------------------------- |
| Parquet | `read_parquet('s3://...')` via httpfs                |
| Iceberg | `iceberg_scan('s3://...')` via the iceberg extension  |
| Delta   | `delta_scan('s3://...')` via the delta extension (path = table root, parent of `_delta_log`) |
| CSV     | `read_csv('s3://...')` via httpfs                     |
| JSON    | `read_json('s3://...')` via httpfs (gzip auto-detected) |

The `spatial` extension is loaded on every connection — `ST_*` functions (`ST_Point`,
`ST_AsText`, etc.) work directly on position/GPS columns with no extra setup.

## Roadmap

Planned and considered work is in [ROADMAP.md](ROADMAP.md).

## Development

```bash
make sync    # uv sync
make test    # run the test suite
make lint    # ruff check --fix
make format  # ruff format
make check   # lint + format + test + clean (run before every commit)
```

## Release

Pushing a `v*` tag (e.g. `v0.1.0`) builds and publishes to PyPI via GitHub Actions, using
PyPI Trusted Publishing (see `.github/workflows/publish.yml`). Bump `__version__` in
`duckgate/__init__.py` to match before tagging.

## License

Apache License 2.0 — see [LICENSE](LICENSE).
