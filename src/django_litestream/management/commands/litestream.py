from __future__ import annotations

import datetime as dt
import secrets
import sqlite3
import subprocess
import tempfile
import time
from contextlib import contextmanager
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.management import BaseCommand, CommandError
import yaml
import sys

from django_litestream.conf import app_settings

if TYPE_CHECKING:
    from argparse import ArgumentParser


LITESTREAM_VERSION = "0.5.21"

# Commands that accept the `-no-expand-env` flag. `version` does not, and the
# daemon commands in DAEMON_COMMANDS never read a config file.
NO_EXPAND_ENV_COMMANDS = frozenset(
    {
        "databases",
        "doctor",
        "ltx",
        "mcp",
        "replicate",
        "restore",
        "status",
        "reset",
        "wal",
    }
)

LITESTREAM_COMMANDS = {
    "databases": {
        "description": "List databases specified in config file",
        "arguments": [
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "doctor": {
        "description": "Diagnose and optionally fix S3 region configuration",
        "arguments": [
            {
                "name": "-check-s3",
                "action": "store_true",
                "help": "Query S3 GetBucketLocation and ListObjectsV2 (MaxKeys=1) to "
                "verify actual bucket regions, credentials, and regional access.",
                "required": False,
            },
            {
                "name": "-fix",
                "action": "store_true",
                "help": "Pin discovered regions directly in the configuration file "
                "(implies -check-s3). Not supported by django-litestream, which "
                "generates a temporary config from Django settings.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "mcp": {
        "description": "Runs a standalone MCP server (stdio or HTTP)",
        "arguments": [
            {
                "name": "-addr",
                "help": "Serve MCP over Streamable HTTP at ADDR instead of stdio.",
                "required": False,
            },
            {
                "name": "-auth-token",
                "help": "Require Bearer token authentication on HTTP requests "
                "(HTTP mode only).",
                "required": False,
            },
            {
                "name": "-allow-unauthenticated-remote",
                "action": "store_true",
                "help": "Allow binding -addr to a non-loopback address without "
                "-auth-token (for trusted reverse-proxy deployments only).",
                "required": False,
            },
            {
                "name": "-allow-offline-reset",
                "action": "store_true",
                "help": "Allow litestream_reset in standalone mode (disabled by "
                "default to avoid mutating local state owned by a running daemon).",
                "required": False,
            },
            {
                "name": "-socket",
                "help": "Pin a Unix control socket path to enable daemon control "
                "MCP tools.",
                "required": False,
            },
            {
                "name": "-allow-daemon-mutations",
                "action": "store_true",
                "help": "Enable mutating daemon control tools (sync, start, stop, "
                "register, unregister). Defaults to read-only list and daemon_info "
                "only.",
                "required": False,
            },
        ],
    },
    "ltx": {
        "description": "List available LTX files for a database",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file or replica URL",
            },
            {
                "name": "-level",
                "help": 'Compaction level to list (0-9 or "all"). Defaults to 0.',
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "replicate": {
        "description": "Runs a server to replicate databases",
        "arguments": [
            {
                "name": "-exec",
                "help": "Executes a subcommand. Litestream will exit when the child process exits. "
                "Useful for simple process management. Quote multi-word commands, "
                "e.g. -exec 'gunicorn app:wsgi'.",
                "required": False,
            },
            {
                "name": "-once",
                "action": "store_true",
                "help": "Replicate once and exit.",
                "required": False,
            },
            {
                "name": "-force-snapshot",
                "action": "store_true",
                "help": "Force a snapshot on startup.",
                "required": False,
            },
            {
                "name": "-enforce-retention",
                "action": "store_true",
                "help": "Enforce retention policy on startup.",
                "required": False,
            },
            {
                "name": "-restore-if-db-not-exists",
                "action": "store_true",
                "help": "Restore database from replica if it doesn't exist locally.",
                "required": False,
            },
            {
                "name": "-log-level",
                "help": "Set log level (trace, debug, info, warn, error).",
                "required": False,
            },
        ],
    },
    "restore": {
        "description": "Recovers database backup from a replica",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file or replica URL",
            },
            {
                "name": "-txid",
                "help": "Restore up to a specific hex-encoded transaction ID (inclusive). "
                "Defaults to the highest available transaction.",
                "required": False,
            },
            {
                "name": "-timestamp",
                "help": "Restore to a specific point-in-time. Defaults to use the latest available backup.",
                "required": False,
            },
            {
                "name": "-o",
                "type": Path,
                "help": "Output path of the restored database. Defaults to original DB path.",
                "required": False,
            },
            {
                "name": "-if-replica-exists",
                "action": "store_true",
                "help": "Returns exit code of 0 if no backups found.",
                "required": False,
            },
            {
                "name": "-if-db-not-exists",
                "action": "store_true",
                "help": "Returns exit code of 0 if the database already exists.",
                "required": False,
            },
            {
                "name": "-parallelism",
                "type": int,
                "help": "Deprecated. Accepted for compatibility but has no effect; logs a warning when set.",
                "required": False,
            },
            {
                "name": "-f",
                "action": "store_true",
                "help": "Follow mode: continuously restore/follow the database.",
                "required": False,
            },
            {
                "name": "-follow-interval",
                "help": "Polling interval for follow mode. Defaults to 1s.",
                "required": False,
            },
            {
                "name": "-follow-lock-timeout",
                "help": "Maximum wait for SQLite database locks in follow mode. "
                "Defaults to 5s.",
                "required": False,
            },
            {
                "name": "-exec",
                "help": "Executes a subcommand after initial restore completes. "
                "This flag implies -f and litestream exits when the child exits. "
                "Quote multi-word commands, e.g. -exec 'my-app --readonly'.",
                "required": False,
            },
            {
                "name": "-dry-run",
                "action": "store_true",
                "help": "Print the restore plan and exit without writing a database.",
                "required": False,
            },
            {
                "name": "-force",
                "action": "store_true",
                "help": "Overwrite an existing output database and SQLite sidecar files. "
                "Required to remove sidecar files even when the output database is absent.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON summary on successful restore.",
                "required": False,
            },
            {
                "name": "-integrity-check",
                "help": "Run a post-restore integrity check. One of: none, quick, full. "
                "Defaults to none.",
                "required": False,
            },
        ],
    },
    "status": {
        "description": "Show replication status for databases",
        "arguments": [
            {
                "name": "db_path",
                "nargs": "?",
                "help": "Path to a specific database (optional, shows all if omitted)",
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "version": {
        "description": "Prints the binary version",
        "arguments": [
            {
                "name": "-verbose",
                "action": "store_true",
                "help": "Print detailed build metadata (Go version, commit, build time, OS/arch).",
                "required": False,
            },
        ],
    },
    "wal": {
        "description": "(Deprecated) List available WAL files for a database. Use ltx instead.",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file or replica URL",
            },
            {
                "name": "-level",
                "help": 'Compaction level to list (0-9 or "all"). Defaults to 0.',
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "reset": {
        "description": "Clears local Litestream state for a database, forcing a fresh snapshot",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file",
            },
            {
                "name": "-dry-run",
                "action": "store_true",
                "help": "Print files that would be removed without deleting anything.",
                "required": False,
            },
        ],
    },
}

DAEMON_COMMANDS = {
    "info": {
        "description": "Shows daemon version, PID, and uptime (requires running daemon)",
        "arguments": [
            {
                "name": "-socket",
                "help": "Path to the control socket. Defaults to /var/run/litestream.sock.",
                "required": False,
            },
            {
                "name": "-timeout",
                "type": int,
                "help": "Maximum time to wait in seconds. Defaults to 10.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "list": {
        "description": "Lists databases managed by the daemon (requires running daemon)",
        "arguments": [
            {
                "name": "-socket",
                "help": "Path to the control socket. Defaults to /var/run/litestream.sock.",
                "required": False,
            },
            {
                "name": "-timeout",
                "type": int,
                "help": "Maximum time to wait in seconds. Defaults to 10.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "register": {
        "description": "Dynamically adds a database to the daemon (requires running daemon)",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file or django database alias",
            },
            {
                "name": "-replica",
                "help": "Replica destination URL (e.g., s3://bucket/prefix). Required.",
                "required": True,
            },
            {
                "name": "-socket",
                "help": "Path to the control socket. Defaults to /var/run/litestream.sock.",
                "required": False,
            },
            {
                "name": "-timeout",
                "type": int,
                "help": "Maximum time to wait in seconds. Defaults to 30.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "unregister": {
        "description": "Removes a database from the daemon (requires running daemon)",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file or django database alias",
            },
            {
                "name": "-socket",
                "help": "Path to the control socket. Defaults to /var/run/litestream.sock.",
                "required": False,
            },
            {
                "name": "-timeout",
                "type": int,
                "help": "Maximum time to wait in seconds. Defaults to 30.",
                "required": False,
            },
            {
                "name": "-dry-run",
                "action": "store_true",
                "help": "Preview what would be unregistered without changing the daemon.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "start": {
        "description": "Resumes replication for a stopped database (requires running daemon)",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file or django database alias",
            },
            {
                "name": "-socket",
                "help": "Path to the control socket. Defaults to /var/run/litestream.sock.",
                "required": False,
            },
            {
                "name": "-timeout",
                "type": int,
                "help": "Maximum time to wait in seconds. Defaults to 30.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "stop": {
        "description": "Pauses replication for a database (requires running daemon)",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file or django database alias",
            },
            {
                "name": "-socket",
                "help": "Path to the control socket. Defaults to /var/run/litestream.sock.",
                "required": False,
            },
            {
                "name": "-timeout",
                "type": int,
                "help": "Maximum time to wait in seconds. Defaults to 30.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
    "monitor": {
        "description": "Monitor replication status in real-time (requires running daemon)",
        "arguments": [
            {
                "name": "-socket",
                "help": "Path to the control socket. Defaults to /var/run/litestream.sock.",
                "required": False,
            },
            {
                "name": "-db",
                "help": "Filter events to a specific database path.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw NDJSON without formatting.",
                "required": False,
            },
        ],
    },
    "sync": {
        "description": "Force an immediate sync for a database (requires running daemon)",
        "arguments": [
            {
                "name": "db_path",
                "help": "Path to the SQLite database file or django database alias",
            },
            {
                "name": "-wait",
                "action": "store_true",
                "help": "Block until sync completes including remote replication.",
                "required": False,
            },
            {
                "name": "-timeout",
                "type": int,
                "help": "Maximum time to wait in seconds. Defaults to 30.",
                "required": False,
            },
            {
                "name": "-socket",
                "help": "Path to the control socket. Defaults to /var/run/litestream.sock.",
                "required": False,
            },
            {
                "name": "-json",
                "action": "store_true",
                "help": "Output raw JSON instead of human-readable text.",
                "required": False,
            },
        ],
    },
}


class Command(BaseCommand):
    help = "Litestream is a tool for replicating SQLite databases."

    def add_arguments(self, parser: ArgumentParser) -> None:
        subcommands = parser.add_subparsers(help="subcommands", dest="subcommand")

        subcommands.add_parser(
            "config",
            help="Show the current Litestream configuration",
            description="Show the current Litestream configuration generated from Django settings",
        )

        for ls_cmd, details in LITESTREAM_COMMANDS.items():
            parser = subcommands.add_parser(
                ls_cmd,
                help=details["description"],
                description=details["description"],
            )
            for args in details["arguments"]:
                copied_args = args.copy()
                name = copied_args.pop("name")
                parser.add_argument(name, **copied_args)
            if ls_cmd in NO_EXPAND_ENV_COMMANDS:
                parser.add_argument(
                    "-no-expand-env",
                    action="store_true",
                    help="Disables environment variable expansion in configuration file.",
                    required=False,
                )

        for daemon_cmd, details in DAEMON_COMMANDS.items():
            parser = subcommands.add_parser(
                daemon_cmd,
                help=details["description"],
                description=details["description"],
            )
            for args in details["arguments"]:
                copied_args = args.copy()
                name = copied_args.pop("name")
                parser.add_argument(name, **copied_args)

        verify_cmd = subcommands.add_parser(
            name="verify",
            help="Verify the integrity of backed-up databases",
            description="Verify the integrity of backed-up databases",
        )
        verify_cmd.add_argument(
            "db_path",
            help="Path to the SQLite database file or django database alias",
        )

    def handle(self, *_, **options) -> None:
        if not app_settings.bin_path.exists():
            raise FileNotFoundError(
                f"Litestream binary not found at {app_settings.bin_path}.\n"
                "When installed from a platform-specific wheel, the binary is bundled automatically.\n"
                "Otherwise, set LITESTREAM['bin_path'] to a custom litestream binary path\n"
                "or download it from https://github.com/benbjohnson/litestream/releases"
            )

        if options["subcommand"] == "doctor" and options.get("fix"):
            raise CommandError(
                "`doctor -fix` edits a YAML config file in place, but "
                "django-litestream generates a temporary config from Django "
                "settings. Run `doctor -check-s3` to inspect and pin the region "
                "in LITESTREAM manually."
            )

        if options["subcommand"] == "config":
            with generate_temp_config() as config:
                self.stdout.write(Path(config).read_text())
        elif options["subcommand"] == "version":
            version_args = ["version"]
            if options.get("verbose"):
                version_args.append("-verbose")
            subprocess.run([app_settings.bin_path, *version_args])
        elif options["subcommand"] == "verify":
            with generate_temp_config() as config:
                exit_code, msg = self.verify(
                    _db_location_from_alias(options["db_path"]), config=config
                )
            style = self.style.ERROR if exit_code else self.style.SUCCESS
            self.stdout.write(style(msg))
            exit(exit_code)
        elif not options["subcommand"]:
            self.print_help("manage", "litestream")
        elif options["subcommand"] in DAEMON_COMMANDS:
            ls_args = self.parse_daemon_args(options["subcommand"], options)
            if options["verbosity"] > 2:
                self.stderr.write(f"Options: {options}")
            if options["verbosity"] > 1:
                self.stderr.write(f"Litestream bin: {app_settings.bin_path}")
                self.stderr.write(f"Litestream args: {ls_args}")
            try:
                subprocess.run([app_settings.bin_path, *ls_args], check=False)
            except KeyboardInterrupt:
                self.stdout.write("Litestream command interrupted")
        else:
            with generate_temp_config() as config:
                options["config"] = Path(config)
                ls_args = self.parse_args(options["subcommand"], options)
                if options["verbosity"] > 2:
                    self.stderr.write(f"Options: {options}")
                if options["verbosity"] > 1:
                    self.stderr.write(f"Litestream bin: {app_settings.bin_path}")
                    self.stderr.write(f"Litestream args: {ls_args}")
                try:
                    subprocess.run([app_settings.bin_path, *ls_args], check=False)
                except KeyboardInterrupt:
                    self.stdout.write("Litestream command interrupted")

    def parse_args(self, subcommand: str, options: dict) -> list[str]:
        """This method formats the command line arguments for litestream binary."""
        positionals = []
        optionals = ["-config", str(options["config"])]

        for argument in LITESTREAM_COMMANDS[subcommand]["arguments"]:
            arg_name = argument["name"]
            dest = arg_name.strip("-").replace("-", "_")
            if dest not in options:
                continue
            value = options[dest]
            is_bool = isinstance(value, bool)
            if is_bool and not value:
                continue
            if value is None:
                continue
            if dest in {"db_path", "db"}:
                value = _db_location_from_alias(value)
            if isinstance(value, list):
                value = " ".join(value).strip()

            if arg_name.startswith("-"):
                if is_bool:
                    optionals.append(arg_name)
                else:
                    optionals.extend([arg_name, str(value)])
            else:
                positionals.append(str(value))

        if options.get("no_expand_env") and subcommand in NO_EXPAND_ENV_COMMANDS:
            optionals.append("-no-expand-env")

        return [subcommand, *list(chain(optionals)), *positionals]

    def parse_daemon_args(self, subcommand: str, options: dict) -> list[str]:
        """Format CLI arguments for daemon control IPC commands (no config file needed)."""
        positionals = []
        optionals = []

        for argument in DAEMON_COMMANDS[subcommand]["arguments"]:
            arg_name = argument["name"]
            dest = arg_name.strip("-").replace("-", "_")
            if dest not in options:
                continue
            value = options[dest]
            is_bool = isinstance(value, bool)
            if is_bool and not value:
                continue
            if value is None:
                continue
            if dest in {"db_path", "db"}:
                value = _db_location_from_alias(value)
            if isinstance(value, list):
                value = " ".join(value).strip()

            if arg_name.startswith("-"):
                if is_bool:
                    optionals.append(arg_name)
                else:
                    optionals.extend([arg_name, str(value)])
            else:
                positionals.append(str(value))
        return [subcommand, *list(chain(optionals)), *positionals]

    def verify(self, db_path: str | Path, config: str | Path) -> tuple[int, str]:
        self.stdout.write("Verifying...")
        data = secrets.token_hex(), dt.datetime.now()
        with sqlite3.connect(db_path) as db:
            cursor = db.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS _litestream_verification(id INTEGER PRIMARY KEY, code TEXT, created TEXT) strict;"""
            )
            cursor.execute(
                "INSERT INTO _litestream_verification (code, created) VALUES (?, ?)",
                data,
            )
            db.commit()

        time.sleep(10)

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_db_path = (Path(temp_dir) / db_path).with_suffix(".restored").name
            result = subprocess.run(
                [
                    app_settings.bin_path,
                    "restore",
                    "-config",
                    config,
                    "-o",
                    temp_db_path,
                    db_path,
                ],
                stdout=subprocess.PIPE,
            )
            if result.returncode != 0:
                return result.returncode, "Database restore failed"

            with sqlite3.connect(temp_db_path) as db:
                cursor = db.cursor()
                cursor.execute(
                    "SELECT code, created FROM _litestream_verification WHERE code = ? and created = ?",
                    data,
                )
                row = cursor.fetchone()

        if not row:
            return 1, "Oops! Backup data seems to be out of sync"
        return 0, "All good! Backup data is in sync"


def _db_location_from_alias(alias: str) -> str:
    db_settings = settings.DATABASES.get(alias, {})
    if db_settings.get("ENGINE") == "django.db.backends.sqlite3":
        name = str(db_settings["NAME"])
        if name.startswith((":memory:", "file:", "sqlite://", "sqlite3://")):
            return name
        return str(Path(name).expanduser().resolve())
    return alias


@contextmanager
def generate_temp_config():
    """Generate a temporary litestream config file from Django settings."""
    config = app_settings.litestream_settings()
    dbs = config.get("dbs", [])
    processed_dbs = []
    for user_db in dbs:
        # Keep every database-level option the user provided; the wrapper only
        # resolves `path` aliases and fills in a missing replica.
        db_conf = dict(user_db)
        if "dir" in user_db or "path" not in user_db:
            processed_dbs.append(db_conf)
            continue

        raw_path = user_db["path"]
        alias_settings = settings.DATABASES.get(raw_path)
        if alias_settings is not None:
            if alias_settings.get("ENGINE") != "django.db.backends.sqlite3":
                continue
            path = alias_settings["NAME"]
        else:
            path = raw_path
            named = next(
                (
                    s
                    for s in settings.DATABASES.values()
                    if str(s.get("NAME")) == str(path)
                ),
                None,
            )
            if named is not None and named.get("ENGINE") != (
                "django.db.backends.sqlite3"
            ):
                continue
        db_conf["path"] = str(Path(path).resolve())
        if "replica" not in user_db and "replicas" not in user_db:
            # since we are adding replica config, add global credentials too if missing
            if "access-key-id" not in config:
                config["access-key-id"] = "$LITESTREAM_ACCESS_KEY_ID"
            if "secret-access-key" not in config:
                config["secret-access-key"] = "$LITESTREAM_SECRET_ACCESS_KEY"
            backup_path = Path(path).name
            path_prefix = app_settings.path_prefix.rstrip("/")
            backup_path = f"{path_prefix}/{backup_path}" if path_prefix else backup_path
            db_conf["replica"] = {
                "type": "s3",
                "bucket": "$LITESTREAM_REPLICA_BUCKET",
                "path": backup_path,
            }
        processed_dbs.append(db_conf)

    config["dbs"] = processed_dbs

    if not processed_dbs:
        print("No valid SQLite databases found for Litestream configuration")
        raise sys.exit(1)

    with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
        yaml.dump(config, f, sort_keys=False)
        config_path = f.name

    try:
        yield config_path
    finally:
        Path(config_path).unlink(missing_ok=True)
