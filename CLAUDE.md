# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

django-litestream is a Django app that integrates [Litestream](https://litestream.io) (a SQLite replication tool) as Django management commands. The package automatically downloads the Litestream binary on first use and exposes all Litestream functionality through `python manage.py litestream` commands.

## Development Commands

### Package Management
```bash
# Install dependencies
just install
# or
uv sync

# Run tests
just test
# or
uv run pytest
```

### Demo Application
```bash
# Run Django commands in the demo app
just dj <command>
# Examples:
just dj migrate
just dj shell

# Run the demo server
just run-demo
```

### Code Quality
```bash
# Format code with ruff and prek
just fmt
```

### Release Process
```bash
# Bump version (patch, minor, or major) and update changelog
just bumpver patch
```

## Architecture

### Core Components

**Configuration System (src/django_litestream/conf.py)**
- `AppSettings` dataclass reads from `settings.LITESTREAM`
- Key settings: `path_prefix`, `bin_path`, `vfs_extension_path`, and all Litestream config options
- `path_prefix` is prepended to replica paths for multi-project bucket organization
- `bin_path` defaults to `<venv>/bin/litestream`; the binary is bundled in platform wheels (see `scripts/build_binaries.py`) and raises `FileNotFoundError` with install guidance if missing

**Management Command (src/django_litestream/management/commands/litestream.py)**
- Single Django command that wraps all Litestream subcommands
- `generate_temp_config()` converts Django settings to temporary YAML config file
- Database alias resolution: users can specify "default" instead of full paths
- Auto-generates S3 replica config when not explicitly provided
- Custom `verify` subcommand (not part of upstream Litestream)

### Supported Commands

All upstream Litestream commands plus custom commands:

| Command | Description |
|---------|-------------|
| `databases` | List databases specified in config file |
| `doctor` | Diagnose and optionally fix S3 region configuration |
| `ltx` | List available LTX files for a database |
| `mcp` | Runs a standalone MCP server (stdio or HTTP) |
| `replicate` | Runs a server to replicate databases |
| `restore` | Recovers database backup from a replica |
| `status` | Show replication status for databases |
| `reset` | Reset local Litestream state for a database |
| `wal` | Deprecated alias of `ltx` |
| `version` | Prints the binary version |
| `config` | Show generated Litestream configuration (custom) |
| `verify` | Verify backup integrity (custom) |

Daemon control commands (`info`, `list`, `monitor`, `register`, `unregister`, `start`, `stop`, `sync`) are defined separately in `DAEMON_COMMANDS`: they talk to a running `replicate` daemon over its control socket and are invoked **without** `-config`, so they must not be added to `LITESTREAM_COMMANDS`.

CLI flags are a hand-maintained mirror of the bundled binary. `tests/test_litestream.py` cross-checks every flag against `litestream <cmd> -h` from the bundled binary (`scripts/install_binary.py` fetches it in CI), so drift fails the build instead of failing at runtime.

### Configuration Translation

The command dynamically generates Litestream config from Django settings:

1. Reads `LITESTREAM` dict from Django settings
2. Forwards every key except the wrapper-only ones (`path_prefix`, `bin_path`, `vfs`, `vfs_extension_path`) verbatim, so new upstream options need no wrapper change
3. Resolves Django database aliases to actual file paths using `settings.DATABASES`
4. Copies each `dbs` entry as-is (per-database `snapshot`, `monitor-interval`, `replicas`, `dir`, etc. are preserved); only `path` is resolved and `dir`/path-less entries pass through untouched
5. For each database without explicit `replica`/`replicas` config:
   - Auto-generates S3 replica pointing to `$LITESTREAM_REPLICA_BUCKET`
   - Applies `path_prefix` to the replica path
   - Adds global `access-key-id` and `secret-access-key` env var references
6. Writes YAML to temporary file
7. Passes config path to Litestream binary via `-config` flag

### Database Alias Resolution

`_db_location_from_alias()` function allows users to reference databases by Django alias:
- If alias exists in `settings.DATABASES` and uses SQLite engine, returns the `NAME` path
- Otherwise returns the original string (allows direct paths or replica URLs)
- Used for all `db_path` arguments across commands

### Verify Command

Custom integrity check (inspired by litestream-ruby):
1. Inserts unique verification row into `_litestream_verification` table
2. Waits 10 seconds for replication
3. Restores latest backup to temporary location
4. Verifies the verification row exists in restored database
5. Returns success/failure based on whether backup is in sync

### VFS (Virtual File System) Feature

The VFS feature enables read-only access to database replicas stored in cloud object storage without downloading the entire database file. Pages are fetched on-demand and cached in memory.

**Architecture:**
- **VFS Extension**: Compiled SQLite extension (.so/.dylib) that registers a custom VFS handler; ships via the upstream `litestream-vfs` PyPI package
- **VFS Loader** (`django_litestream_vfs/loader.py`): Thread-safe module that ensures extension loads exactly once per process
- **Custom Database Backend**: `django_litestream_vfs/backends/sqlite_vfs/base.py` extends Django's SQLite backend
- **Configuration Helper**: `get_vfs_databases()` in `django_litestream_vfs/__init__.py` generates Django database configs

**How It Works:**
1. User calls `get_vfs_databases()` in settings.py to generate VFS database configurations
2. When Django opens a VFS database connection, the custom backend calls `ensure_vfs_loaded()`:
   - Uses `ensure_vfs_loaded()` with thread-safe double-checked locking
   - Extension path resolved from `litestream_vfs.loadable_path()` (or `LITESTREAM["vfs_extension_path"]`)
   - Registers VFS handler globally for this process
3. The replica config travels in the connection URI, not in process state:
   - `get_vfs_databases()` builds `file:<alias>.db?vfs=litestream&mode=ro&replica_url=<urlencoded>`
   - The backend appends `replica_url` (and any `poll_interval`/`cache_size`/… options) when a hand-written `DATABASES` entry only sets `OPTIONS['litestream_replica_url']`
   - The extension resolves these per connection (`ParseVFSURIConfig`), so multiple replicas work in one process
4. SQLite uses the already-registered VFS to fetch pages from cloud storage on-demand

> `LITESTREAM_REPLICA_URL` is still read by the extension, but **only once**, when it is loaded. It is a process-wide default and cannot describe more than one replica — do not use it to switch replicas at runtime.

**Configuration:**
```python
# settings.py
from django_litestream import get_vfs_databases

LITESTREAM = {
    "vfs": {
        "prod_replica": "s3://mybucket/db.sqlite3",
        "analytics_replica": {
            "url": "s3://analytics/analytics.db",
            "poll_interval": "5s",   # optional per-connection tuning
            "cache_size": 33554432,
        },
    }
}

DATABASES = {
    "default": {...},
    **get_vfs_databases(),  # Adds all VFS replicas
}
```

Accepted per-alias keys: `write_enabled`, `sync_interval`, `buffer_path`, `hydration_enabled`, `hydration_path`, `poll_interval`, `cache_size` (upstream `vfs_config.go`). They are passed as URI parameters and never leak into `sqlite3.connect()` kwargs.

**Usage:**
```python
# Explicit replica usage with .using()
users = User.objects.using("prod_replica").all()

# The extension also registers SQL helpers on VFS connections:
# litestream_time(), litestream_txid(), litestream_lag(),
# litestream_set_time('<timestamp>') for point-in-time reads.
```

**VFS Extension Management:**
- Extension binary ships via the upstream [`litestream-vfs`](https://pypi.org/project/litestream-vfs/) PyPI package (bundled as a dependency of `django-litestream-vfs`)
- Default extension path resolved at runtime via `litestream_vfs.loadable_path()`; override with `LITESTREAM["vfs_extension_path"]`
- Only supports x86_64 and arm64 architectures (VFS limitation)
- Upstream `litestream-vfs` wheels use version-independent `py3-none-<platform>` tags (Python 3.8+, includes 3.14)

**Key Differences from Regular Replication:**
- VFS is read-only (writes return errors)
- No local database file exists (virtual/on-demand)
- Completely separate config (`LITESTREAM["vfs"]` vs `LITESTREAM["dbs"]`)
- Requires VFS extension, not just litestream binary

## Testing Strategy

Tests use Django's `override_settings` to configure different scenarios:
- Auto-generated replica configuration
- User-defined replica configuration
- Path prefix application
- Multiple database handling
- Verify command with mocked subprocess calls

Run tests with `just test` or `uv run pytest`.

## Important Implementation Details

### Database Path Resolution
When processing `dbs` config:
- Filter out non-SQLite databases (only `django.db.backends.sqlite3` supported)
- Convert relative paths to absolute paths using `Path.resolve()`
- Match user-provided paths to Django database settings by comparing `NAME` fields

### Environment Variable Expansion
Litestream config uses environment variables for credentials:
- `$LITESTREAM_ACCESS_KEY_ID` or `$AWS_ACCESS_KEY_ID`
- `$LITESTREAM_SECRET_ACCESS_KEY` or `$AWS_SECRET_ACCESS_KEY`
- `$LITESTREAM_REPLICA_BUCKET` or `$AWS_BUCKET`
- Use `-no-expand-env` flag to disable expansion

### Binary Management
- Binary version is `LITESTREAM_VERSION` in `src/django_litestream/management/commands/litestream.py` (currently 0.5.21)
- `scripts/build_binaries.py` downloads official GitHub release binaries, injects them into platform wheels
- Supports Linux, macOS, Windows on x86_64, ARM64, ARMv7, ARMv6
- Makes executable on Unix systems

## Code Style

Uses Ruff for linting and formatting:
- Line length: 88 (Black-compatible)
- Python 3.12+ required
- Ignores: E501 (line too long), E741 (ambiguous variable names)
- Lint rules: flake8-bugbear, Pycodestyle, Pyflakes, pyupgrade
