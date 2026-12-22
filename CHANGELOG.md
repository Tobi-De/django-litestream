# Changelog

All notable changes to this project will be documented in this file.

This project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.5.21] - 2026-12-22

### 🐛 Bug Fixes

- Update to Litestream v0.5.21

### 📚 Documentation

- Document single-string -exec quoting for replicate and restore

## [0.5.20] - 2026-12-22

### 🐛 Bug Fixes

- Update to Litestream v0.5.20

## [0.5.19] - 2026-12-22

### 🐛 Bug Fixes

- Update to Litestream v0.5.19

### ⚙️ Miscellaneous Tasks

- Replace retired macOS runner images

## [0.5.18.post3] - 2026-11-26

### 🐛 Bug Fixes

- *(cli)* Align command flags with Litestream v0.5.18
- *(vfs)* Pass replica_url per connection instead of a global env var

### 📚 Documentation

- Document daemon socket, restore/ltx flags and per-connection VFS config

### 🧪 Testing

- Cover every Litestream v0.5.18 config key round-trip

### ⚙️ Miscellaneous Tasks

- Install the litestream binary before running tests

## [0.5.18.post2] - 2026-11-05

### 🐛 Bug Fixes

- Preserve per-database options and forward all config keys

## [0.5.18.post1] - 2026-11-05

### 🐛 Bug Fixes

- Update to Litestream v0.5.18

## [0.5.18] - 2026-11-04

### 🚀 Features

- *(config)* Forward sync-interval, l0-retention and retention settings

## [0.5.16] - 2026-08-08

### 🐛 Bug Fixes

- Set LITESTREAM_REPLICA_URL before loading VFS extension

### 🚜 Refactor

- Use upstream litestream-vfs package for VFS extension

### ⚙️ Miscellaneous Tasks

- Update to Litestream v0.5.16

## [0.5.15] - 2026-08-08

### 🐛 Bug Fixes

- Harden auto-bump workflow against version-string corruption
- Remove non-existent mcp command

### ⚙️ Miscellaneous Tasks

- Update to Litestream v0.5.14 (#12)
- Update to Litestream v0.5.15
- Sync uv.lock for v0.5.15

## [0.5.12] - 2026-06-10

### 🐛 Bug Fixes

- Litestream vfs fix attempt

### ⚙️ Miscellaneous Tasks

- Update to Litestream v0.5.12 (#10)

## [0.5.11.post6] - 2026-06-07

### 🐛 Bug Fixes

- Use SELECT load_extension() to pass correct VFS entry point

## [0.5.11.post5] - 2026-06-07

### 🐛 Bug Fixes

- Use ctypes to load VFS with correct entry point sqlite3_litestreamvfs_init

## [0.5.11.post4] - 2026-06-07

### 🐛 Bug Fixes

- Strip replica url it before passing to the parent

## [0.5.11.post3] - 2026-06-07

### 🐛 Bug Fixes

- VFS backend as package with base.py for Django 6.x
- Use ctypes to load VFS extension with correct entry point

## [0.5.11.post2] - 2026-06-07

### 🐛 Bug Fixes

- Add --no-vfs to platform tests, verify vfs import
- Restructure VFS backend as a package with base.py for Django 6.x

### ⚙️ Miscellaneous Tasks

- Simplified platform tests

## [0.5.11.post1] - 2026-06-07

### 🐛 Bug Fixes

- Vfs package not importable
- Vfs platform wheels include python code, bump-post recipe
- Build VFS pure wheel before binaries in publish workflow
- Add data/ directory entries to RECORD
- Vfs platform wheels include python code, use ~= pin, bump-vfs-together

### 🧪 Testing

- Add more tests

### ⚙️ Miscellaneous Tasks

- Run tests on push

## [0.5.11] - 2026-06-07

### 🚀 Features

- Update to Litestream v0.5.11 and add missing upstream commands
- Install vfs via extra
- Create GitHub release on tag push

### 🐛 Bug Fixes

- Remove unsupported armv6/armv7 tags, add RECORD SHA256 hashes

### 📚 Documentation

- Trim readme

### ⚙️ Miscellaneous Tasks

- [**breaking**] Rebundle as platform-specific wheels, split VFS into standalone package
- Directories layout cleanup
- Directories layout cleanup

## [0.6.0] - 2026-03-31

### 🚀 Features

- Vfs integration (#9)

## [0.5.2] - 2025-11-02

### 🐛 Bug Fixes

- Resolve db absolute path

## [0.5.1] - 2025-11-02

### 📚 Documentation

- Bettter default config in readme

## [0.5.0] - 2025-11-02

### 🚀 Features

- Upgrade to Litestream 0.5
- Auto generate and feed config to the litestream bin

### 🚜 Refactor

- Auto download bin without using litestream-bin

### 📚 Documentation

- Update readme in regards to new changes

### ⚙️ Miscellaneous Tasks

- Move to uv

## [0.3.1] - 2024-12-30

### 🐛 Bug Fixes

- Ensure `db_path` to be `Path` object (#4)

## [0.3.0] - 2024-08-19

### 🚀 Features

- Add path_prefix

## [0.2.0] - 2024-08-18

### 🚀 Features

- Add verify command (#3)

## [0.1.6] - 2024-08-16

### 🧪 Testing

- Add basic tests

### ⚙️ Miscellaneous Tasks

- Add setup recipe

## [0.1.5] - 2024-08-15

### 🐛 Bug Fixes

- Relying on sys.args can cause issues

## [0.1.4] - 2024-08-15

### 🚜 Refactor

- Properly parse args
- Move init to class method

## [0.1.2] - 2024-08-11

### 📚 Documentation

- Add anze blog post
- Improve wording and remove bad code example
- Add note on alternate env variables

## [0.1.1] - 2024-08-11

### 🚀 Features

- Add support for litestream logging and metrics

### 🐛 Bug Fixes

- Exec is optional

### 📚 Documentation

- Minimal doc

## [0.1.0] - 2024-08-11

### 🐛 Bug Fixes

- Broken exec argument
- Missing argument to wal

### 🚜 Refactor

- Remove useless code
- Extend is more explicit

### ⚙️ Miscellaneous Tasks

- Configure bumpver and cliff

<!-- generated by git-cliff -->
