# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.12.0] - 2026-11-12

### Changed

- **pandas is no longer a dependency.** Results are printed with the standard library, so a
  run that prints a result no longer imports pandas (~0.3s per run; ~2.3s on the first run
  after install) and the install drops ~70 MB (pandas + numpy). Output changes:
  - `table`: numbers aligned right and text left; NULL shown as `NULL` instead of
    `None`/`NaN`/`NaT`; integer columns containing NULLs stay integers (pandas printed
    `1.0`); an empty `-q` result prints its header instead of pandas' "Empty DataFrame"
    block.
  - `json`: dates/timestamps are ISO 8601 strings (pandas wrote epoch milliseconds);
    `NaN`/`Infinity` become `null`; duplicate column names are an error (as with pandas).
  - `csv`: unchanged apart from the above NULL/number handling.
- Publishing to PyPI now runs the test and lint workflows first; a tag whose build fails
  them is not published.
- Development and CI now run on DuckDB 2.0.0 (lockfile), which is what a fresh install
  resolves to; the supported range is unchanged (`>=1.3.0`, still tested by the floor job).

### Docs

- README: DuckDB 2.0 recommended (asynchronous I/O made a ~4,500-file Iceberg table ~6x faster
  from a laptop), how its SQL changes (arrow lambdas, `~` partial matching, integer division
  by zero) affect queries run through `duckgate`, and how to stay on DuckDB 1.x.

## [0.11.0] - 2026-11-03

### Added

- Delta Lake tables: `[[sources]] format = "delta"` (path = the table root, the parent of
  `_delta_log`) and Glue tables marked as Delta — native ones (`table_type = DELTA`, from
  Athena DDL or a Glue crawler) and Spark-registered ones (`spark.sql.sources.provider =
  delta`, whose real path lives in the SerDe parameters). Read with `delta_scan()`, so only
  the current version's files are read. DuckDB's `delta` extension is autoloaded on first use.
- A hint on stderr when a query that reads Glue tables times out or runs for at least
  `[query] slow_hint_seconds` (new, default `60`, `0` disables it), naming those tables as
  Athena identifiers (`"db"."table"`). Nothing is run on Athena.
- `\refresh` in the shell re-discovers Glue tables (bypassing the cache), shows how many were
  added/removed, and makes new names available to Tab completion right away.

### Changed

- The Glue catalog cache format changed; caches from 0.10.x are rebuilt on first use.

### Fixed

- A timeout (or Ctrl+C) that fired while a table's view was still being registered — Iceberg
  tables read their metadata at that point — was reported as "skipping table" followed by a
  misleading "table does not exist" error. It now cancels the query like any other timeout.

## [0.10.1] - 2026-10-16

### Fixed

- **Iceberg tables discovered from Glue were read as plain Parquet**, returning wrong
  results. Glue marks Iceberg tables with `Parameters.table_type = ICEBERG` (`TableType` is
  `EXTERNAL_TABLE`), which detection missed — so the table was read with
  `read_parquet('<location>/**/*.parquet')`, picking up every data file ever written under
  the location, including files no longer in the current snapshot (stale and duplicated rows;
  on one real table, ~18x more files than the live table has). Glue Iceberg tables are now
  read with `iceberg_scan()` on the table's `metadata_location` — the exact current snapshot,
  so they also no longer depend on `version-hint.text` or version guessing.
- Glue catalog caches written by 0.10.0 are ignored and rebuilt, since they recorded these
  tables as Parquet.

### Docs

- Add a public `ROADMAP.md`, linked from the README.

## [0.10.0] - 2026-10-13

### Added

- Local cache of discovered Glue tables in `~/.duckgate/cache/`, keyed by profile, region and
  database list. Glue discovery costs ~1.5–1.9s per run against a real 4-database config; a
  cache hit skips it entirely. `[glue] cache_ttl_seconds` (default `3600`, `0` disables it)
  sets how long a cached catalog is reused.
- `--refresh` on `duckgate`, `duckgate tables` and `duckgate describe` to re-discover Glue
  tables instead of using the cache. `duckgate tables` notes on stderr when its list came
  from the cache.
- `-f FILE` to run the SQL in a file (`-f -` reads stdin), and piped stdin
  (`duckgate < report.sql`) runs the same way.
- `-q`, `-f`, piped input and the shell all run several `;`-separated statements: earlier
  ones run as-is, the last one's result is printed and gets the default row limit.

### Changed

- Minimum DuckDB version is now 1.3.0 (was declared as 1.0.0). Parameterized
  `CREATE SECRET`, used since 0.5.0, doesn't parse before 1.3.0 — every duckgate release since
  then was already broken on older DuckDB versions despite the declared range. CI now also
  runs the test suite against DuckDB 1.3.0 to keep the floor honest.

### Fixed

- The default row limit now applies to a `SELECT`/`WITH` that starts with a comment
  (`-- ...` or `/* ... */`); such queries previously skipped it with a "no LIMIT" warning.

## [0.9.0] - 2026-10-13

### Changed

- The interactive shell now runs a statement only when it ends with `;` — Enter without one
  starts a new line, so multi-line queries can be typed or pasted. Meta-commands (`\limit`,
  `\tables`, ...) and `exit`/`quit`/`\q` still run on Enter. Ctrl+C now discards the current
  input instead of exiting; Ctrl+D or `\q` exits.

### Added

- `\tables` and `\d <table>` in the interactive shell.
- Tab completion of table names in the shell; hyphenated names are inserted already quoted.
- Persistent shell history in `~/.duckgate/history`.

### Fixed

- Long-running shell sessions no longer lose S3 access when SSO/assumed-role credentials
  expire (typically after 1h): credentials are re-checked before every shell query and the
  DuckDB S3 secret is re-created whenever boto3 has refreshed them.
- A query whose last line ends with a `-- comment` no longer breaks when the default row
  limit wraps it.

### Docs

- Document that `COPY (query) TO 's3://...'` already works in `-q`/the shell — plain DuckDB
  SQL, no dedicated duckgate feature needed; the connection already has S3 credentials wired
  up. No code changed, only that this wasn't previously documented anywhere.
- Remove references to internal planning docs, which aren't part of the repository, from the
  CHANGELOG and code comments.

## [0.8.0] - 2026-09-22

### Breaking

- `[glue] enabled` now defaults to `false` (was `true`). Any `duckgate.toml` that omits the
  `[glue]` section, or has `[glue]` without an explicit `enabled` key, no longer discovers
  Glue tables — add `enabled = true` to keep the previous behavior. Motivation: Glue
  discovery alone measured ~1.5–1.9s against a real 4-database config, roughly doubling wall
  time for a direct S3 query that never touches the catalog (this project's own README-
  highlighted "querying S3 without any config" use case).

### Added

- `--no-glue` flag to skip Glue catalog discovery for a single `-q`/shell invocation — for
  someone who has `[glue] enabled = true` configured but wants to skip it for one query.

### Fixed

- Iceberg tables with no `version-hint.text` now readable — `engine.py` sets
  `unsafe_enable_version_guessing = true` on every connection. Hit for real on a production
  Glue-cataloged table during the same benchmark.

### Docs

- README caught up on drift from earlier releases: the comparison table still described the
  v0.3.0 plain-warning LIMIT behavior instead of the v0.6.0 default-capping one; the `spatial`
  extension (v0.5.0) and the `json` source format (v0.5.0) were never mentioned at all.

## [0.7.0] - 2026-09-20

### Added

- `[query] timeout_seconds` config (default 0, disabled), `--timeout N` CLI flag, and
  `\timeout N`/`\notimeout` shell meta-commands. Cancels a running query after N seconds via
  `conn.interrupt()` on a background timer — verified this reliably raises
  `duckdb.InterruptException` mid-scan, is a harmless no-op when nothing is running, and
  leaves the connection usable afterward. Unlike the default row LIMIT (v0.6.0), this bounds
  wall-clock time for aggregates too, since it cancels the query outright rather than
  wrapping it.

## [0.6.0] - 2026-09-13

### Added

- `[query] default_limit` config (default 100), `--limit N` CLI flag, and `\limit N`/
  `\nolimit` shell meta-commands. A `SELECT`/`WITH` query with no `LIMIT` is now capped by
  default instead of just warned about — verified via `EXPLAIN` that wrapping it as
  `SELECT * FROM (<query>) LIMIT N` doesn't defeat DuckDB's limit pushdown. Still doesn't
  reduce scan cost for aggregates (`COUNT(*)`, `GROUP BY`) — those still get the plain
  stderr warning instead of a silently-wrong sense of safety.

## [0.5.0] - 2026-09-07

### Added

- `format = "json"` for `[[sources]]`/Glue-detected tables, via `read_json`. Detected from a
  Glue table's JSON SerDe (`org.openx.data.jsonserde.JsonSerDe` and similar). A bare-prefix
  JSON location globs as `**/*.json*` (not `**/*.json`) so it also matches gzipped files like
  CloudTrail's `*.json.gz`.
- `spatial` extension loaded on every connection — enables `ST_*` geo functions directly on
  position/GPS data.

### Changed

- Credentials are now injected via `CREATE SECRET` instead of four `SET s3_*` statements.
  Avoids interpolating the access key/secret/session token into SQL text.

## [0.4.0] - 2026-09-05

### Breaking

- Renamed the `[[tables]]` config section to `[[sources]]`, and `TableConfig` to
  `SourceConfig`. Existing `duckgate.toml` files using `[[tables]]` need updating — the
  section is no longer recognized. Motivation: `duckgate` isn't Glue-specific — a "source" is
  just a named piece of S3 data, whether or not it corresponds to a Glue table.

### Added

- Documented querying S3 directly with no config at all (`read_parquet`/`iceberg_scan` with
  a literal path, in `-q` or the shell) — this already worked, it just wasn't written down.
  README now leads with this and de-emphasizes Glue as a hard requirement.
- `duckgate init`'s generated template explains the dual role of `[[sources]]`: overrides a
  Glue table by name if one matches, otherwise it's just a name for an S3 location.

## [0.3.1] - 2026-09-04

### Fixed

- `ensure_registered`'s query-text scan used a plain substring check, which false-positived
  on tables whose name is a literal prefix of another (common with Glue's hierarchical
  naming, e.g. `..._root_table` vs. `..._root_table_accumulateddata_batterystatus`) —
  querying only the longer table also registered the shorter one unnecessarily. Now uses a
  word-boundary-aware match.

### Docs

- README: document `duckgate describe`, lazy registration, the LIMIT warning, and the
  Makefile targets. Correct the AWS credentials section — Granted `assume` alone does **not**
  work transparently (it only exports temporary credentials into the shell's environment,
  which a named-profile lookup ignores); it needs `credential_process` configured on the
  profile.

## [0.3.0] - 2026-09-04

### Added

- `duckgate describe <table>` — shows a table's schema (column names/types) without
  registering a view for it.
- Warn on stderr when a query has no `LIMIT` clause. Note this only flags the risk — it
  doesn't rewrite the query, and it can't help an aggregate query (`COUNT(*)`, `GROUP BY`)
  that has to scan the whole table regardless of any `LIMIT`.
- `Makefile` with `lint`/`format`/`test`/`check`/`clean`/`sync` targets for local development.

### Changed

- Table registration is now lazy: a table's DuckDB view is created only when a query
  references it, once per session (repeated references cost nothing). Previously every
  invocation — including `duckgate tables` — eagerly registered every table in scope, which
  meant a real S3 round-trip per table before anything could run.
- `duckgate tables` no longer opens a DuckDB connection or touches S3 — it lists the Glue/
  local catalog directly, so it's near-instant regardless of how many tables exist.

### Behavior change

- `duckgate tables` now lists every table the catalog *discovers* (what Glue/your local
  config advertises), not just the ones that previously *registered successfully*. A table
  with no matching files or bad permissions now appears in the list and only fails when you
  actually query it (with the existing warning), instead of being silently excluded upfront.

## [0.2.0] - 2026-09-03

### Changed

- `duckgate init` now prompts for the config path (default `~/.duckgate/config.toml`,
  Enter accepts it) instead of always writing `./duckgate.toml`. Pass `-p`/`--path` to skip
  the prompt for scripts and CI.
- Table registration now shows a single self-updating progress line (`Registering tables...
  i/N`) on stderr — with many Glue tables, each one binds its schema over the network, which
  can take a while with no feedback otherwise. Kept to one line so it doesn't duplicate the
  table list `duckgate tables` already prints at the end.
- Enabled DuckDB's native progress bar (`PRAGMA enable_progress_bar`) for query execution —
  only shows up past the 2s default threshold, so it stays quiet during fast catalog
  registration but gives feedback on slow scans in `-q` and the interactive shell.

### Fixed

- Quote view names in `CREATE VIEW` — Glue database/table names commonly contain hyphens,
  which DuckDB's unquoted identifier syntax parsed as subtraction, breaking every hyphenated
  Glue table.
- A single table that fails to register (empty prefix, no matching files, bad permissions)
  no longer aborts `duckgate tables`/`-q`/the shell — it's skipped with a warning and the
  rest of the catalog still loads.
- Ctrl+C in the interactive shell now cancels the running query — `prompt_toolkit`'s terminal
  handling was leaving Ctrl+C unable to reach DuckDB's own cancellation, so a long `SELECT`
  couldn't be interrupted. Wires up `conn.interrupt()` explicitly for the duration of query
  execution.

## [0.1.0] - 2026-09-02

### Added

- Project scaffold: `hatchling` build backend, Click entry point, `ruff` linting.
- TOML config loader (`duckgate.toml` / `~/.duckgate/config.toml`) with AWS, Glue, and
  local table settings.
- DuckDB connection factory with S3 credential injection (`httpfs`, `iceberg` extensions).
- Catalog builder: registers local `[[tables]]` entries and AWS Glue Data Catalog tables as
  DuckDB views, with local-overrides-Glue precedence and `database__table` collision handling.
- CLI commands: `duckgate tables`, `duckgate init`, and one-shot queries (`-q`) with
  `table`/`csv`/`json` output.
- Interactive SQL shell (`prompt_toolkit`).
- Apache License 2.0.
- GitHub Actions workflow to publish to PyPI via Trusted Publishing on `v*` tags.
