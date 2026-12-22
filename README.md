# django-litestream

[![PyPI - Version](https://img.shields.io/pypi/v/django-litestream.svg)](https://pypi.org/project/django-litestream)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/django-litestream.svg)](https://pypi.org/project/django-litestream)
[![PyPI - Versions from Framework Classifiers](https://img.shields.io/pypi/frameworkversions/django/django-litestream)](https://pypi.org/project/django-litestream/)
[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Tobi-De/django-litestream/blob/main/LICENSE.txt)

Django integration for [Litestream](https://litestream.io), the SQLite replication tool. The Litestream binary is bundled in platform-specific wheels — no manual download needed. All upstream commands are available as `python manage.py litestream <command>`.

> **Note:** This package tracks Litestream's upstream version. The initial release is **0.5.11**, matching Litestream v0.5.11. Wrapper-only fixes (no Litestream update) use [PEP 440 post-releases](https://peps.python.org/pep-0440/#post-releases) like `0.5.11.post1`.

## Installation

```console
pip install django-litestream
```

Add to `INSTALLED_APPS`:

```python
INSTALLED_APPS = [
    "django_litestream",
]
```

The binary is installed automatically on supported platforms (Linux/macOS x86_64 & arm64). On unsupported platforms, set a custom path:

```python
LITESTREAM = {
    "bin_path": "/usr/local/bin/litestream",
}
```

## Configuration

Configuration is generated dynamically from Django settings — no YAML file needed.

```python
# settings.py
LITESTREAM = {
    "path_prefix": "",      # prepended to S3 replica paths
    "bin_path": "...",      # custom binary path (optional)
    "dbs": [                # databases to replicate
        {"path": "default"},
    ],
}
```

All [Litestream config options](https://litestream.io/reference/config/) are supported (`addr`, `logging`, `mcp-addr`, `access-key-id`, `ca-file`, `shutdown-timeout`, etc.) and forwarded verbatim; only `path_prefix`, `bin_path` and `vfs` are consumed by the wrapper.

### Database aliases

Use Django database aliases instead of file paths wherever `db_path` is required:

```console
python manage.py litestream restore default        # instead of /path/to/db.sqlite3
python manage.py litestream sync default
```

### Auto-generated replicas

If no `replica` is specified for a database, an S3 replica is auto-generated using environment variables:

```python
LITESTREAM = {
    "dbs": [{"path": "default"}],
}
# Uses: LITESTREAM_REPLICA_BUCKET, LITESTREAM_ACCESS_KEY_ID, LITESTREAM_SECRET_ACCESS_KEY
```

Explicit replica config:

```python
LITESTREAM = {
    "dbs": [
        {
            "path": "default",
            "replica": {
                "type": "s3",
                "bucket": "my-bucket",
                "path": "db.sqlite3",
            },
        },
    ],
}
```

### Multiple databases with path_prefix

```python
DATABASES = {
    "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"},
    "cache":  {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "cache.sqlite3"},
}

LITESTREAM = {
    "path_prefix": "myproject",
    "dbs": [
        {"path": "default"},           # → myproject/db.sqlite3
        {
            "path": "cache",
            "replica": {
                "type": "s3",
                "bucket": "my-cache-bucket",
                "path": "cache.sqlite3",
            },
        },
    ],
}
```

### Per-database options

Every [database-level option](https://litestream.io/reference/config/#database) is passed through untouched; the wrapper only resolves the `path` alias and fills in an S3 replica when neither `replica` nor `replicas` is set:

```python
LITESTREAM = {
    "dbs": [
        {
            "path": "default",
            "snapshot": {"interval": "6h", "retention": "168h"},
            "monitor-interval": "5s",
            "checkpoint-interval": "1m",
        },
    ],
}
```

`dir`-based entries (directory watching) are forwarded as-is, so `pattern`, `recursive`, `watch`, `meta-dir`, etc. work too. Durations use Go syntax (`6h`, `168h`, `30m`), not `7d`/`1w`.

## Custom commands

These commands are unique to django-litestream — they don't exist in upstream Litestream.

### `litestream config`

Display the generated configuration in YAML format.

```console
python manage.py litestream config
```

Useful for verifying your setup before running replication.

### `litestream verify`

Checks backup integrity end-to-end: writes a verification row, waits for replication, restores the latest backup, and confirms the row exists.

```console
python manage.py litestream verify default
```

## Upstream commands

All [Litestream commands](https://litestream.io/reference/) are exposed as management commands. Run `python manage.py litestream` to see the full list. Key notes:

- **`replicate`**: Run in production via a process manager. Use `-exec 'gunicorn app:wsgi'` to wrap your application server; quote the command as one string (as with upstream `litestream`). `-force-snapshot` and `-enforce-retention` require `-once`.
- **`restore`**: Supports `-timestamp` and `-txid` for point-in-time recovery, `-f` for follow mode (with `-follow-interval` and `-follow-lock-timeout`), `-exec 'my-app --readonly'` to run a subprocess in follow mode (quote the command as one string), `-integrity-check` for post-restore verification, and `-json` for machine-readable output.
- **`doctor`**: Diagnoses S3 region configuration (`-check-s3`, `-json`). `-fix` is refused because the wrapper generates a temporary config from Django settings; pin `region` in `LITESTREAM` explicitly. Auto-generated replicas use the legacy `LITESTREAM_*` env var names that doctor flags; set explicit `access-key-id`/`secret-access-key` values to switch to `AWS_*` names.
- **`mcp`**: Runs a standalone MCP server over stdio or Streamable HTTP (`-addr`, auth, socket, and mutation flags are exposed).
- **`ltx`**: Use `-level` with `0-9` or `all`; `-json` for scripting. `wal` is a deprecated alias.
- **Daemon control** (`info`, `list`, `monitor`, `register`, `unregister`, `start`, `stop`, `sync`): Communicate with a running `replicate` daemon over its control socket. These commands do not read a config file, so the socket must be enabled where the daemon runs:

  ```python
  LITESTREAM = {
      "socket": {"enabled": True, "path": "/var/run/litestream.sock"},
      "dbs": [{"path": "default"}],
  }
  ```

The only difference from upstream is that Django database aliases work anywhere `db_path` is expected.

> A database may appear only once in `LITESTREAM["dbs"]`: Litestream rejects duplicate `dbs[].path` values at load time, and aliases are resolved to paths before the config is written.

## VFS Read Replicas

Read-only access to cloud-stored replicas without downloading the entire database. Pages are fetched on-demand.

```console
pip install django-litestream[vfs]
```

This installs `django-litestream`, the `django-litestream-vfs` Django integration, and the upstream
[`litestream-vfs`](https://pypi.org/project/litestream-vfs/) package, which bundles the compiled VFS extension.

### Setup

```python
# settings.py
from django_litestream_vfs import get_vfs_databases

LITESTREAM = {
    "dbs": [{"path": "default"}],
    "vfs": {
        "prod_replica": "s3://mybucket/db.sqlite3",
    },
}

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    },
    **get_vfs_databases(),  # adds VFS replicas
}
```

### Usage

```python
User.objects.using("prod_replica").all()  # read-only, on-demand page fetch
```

Each alias is opened with its replica URL in the connection URI, so any number of replicas can be read in one process.

Per-alias tuning is available by using a dict instead of a plain URL:

```python
LITESTREAM = {
    "vfs": {
        "prod_replica": "s3://mybucket/db.sqlite3",
        "analytics": {
            "url": "s3://analytics/analytics.db",
            "poll_interval": "5s",   # how often to look for new LTX files
            "cache_size": 33554432,  # page cache in bytes
        },
    },
}
```

The extension also exposes SQL functions on VFS connections: `litestream_time()`, `litestream_txid()`, `litestream_lag()`, and `litestream_set_time(timestamp)` for point-in-time reads.

VFS replicas are read-only. Only x86_64 and arm64 supported. Multiple storage backends supported (S3, GCS, Azure Blob, local files, SFTP, NATS, WebDAV).

> **Note**: the upstream `litestream-vfs` package ships version-independent wheels (`py3-none-*`), so it installs on Python 3.8+ including 3.14.

## License

MIT. The bundled Litestream binary uses the Apache 2.0 license.
