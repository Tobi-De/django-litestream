set dotenv-load

# List all available commands
_default:
    @just --list --unsorted

@install:
    uv sync

@test:
    uv run --extra vfs pytest

@fmt:
    just --fmt --unstable
    uvx prek run -a

# Build platform-specific binary wheels (run 'uv build' and 'uv build django_litestream_vfs' first)
build-bin:
    uv build && uv build django_litestream_vfs && python scripts/build_binaries.py

@dj *ARGS:
    cd demo && uv run python manage.py {{ ARGS }}

@run-demo:
    cd demo && uv run python manage.py runserver

logchanges *ARGS:
    uvx git-cliff --output CHANGELOG.md {{ ARGS }}

# Serve documentation with auto-reload
@docs-serve:
    uv run --group docs sphinx-autobuild docs docs/_build/html  --port 8002 --watch docs --open-browser

# Release the current version (no version bump — for when the version is already set, e.g. by the update-litestream action)
@release:
    #!/usr/bin/env bash
    set -euo pipefail
    version="$(uvx bump-my-version show current_version)"
    git fetch --tags origin
    if git rev-parse "v${version}" >/dev/null 2>&1; then
        echo "Tag v${version} already exists. Skipping."
        exit 1
    fi
    just logchanges --tag "v${version}"
    [ -z "$(git status --porcelain)" ] && { echo "No changes to commit."; git push; exit 0; }
    git add -A
    git commit -m "Generate changelog for version ${version}"
    git tag -f "v${version}"
    git push && git push --tags

# Bump project version and update changelog
bumpver VERSION:
    #!/usr/bin/env bash
    set -euo pipefail
    uvx bump-my-version bump {{ VERSION }}
    just logchanges
    [ -z "$(git status --porcelain)" ] && { echo "No changes to commit."; git push && git push --tags; exit 0; }
    version="$(uvx bump-my-version show current_version)"
    git add -A
    git commit -m "Generate changelog for version ${version}"
    git tag -f "v${version}"
    git push && git push --tags

# Bump post-release version (0.5.11 → 0.5.11.post1)
# Use for wrapper-only fixes when litestream upstream hasn't changed.
# Does NOT bump VFS package (VFS version stays locked to upstream litestream).
bump-post:
    uvx bump-my-version bump post_n
    git push && git push --tags
