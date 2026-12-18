# Contributing

Issues and pull requests are welcome on each repository:
[buldoz](https://github.com/buldoz-dev/buldoz),
[buldoz-python](https://github.com/buldoz-dev/buldoz-python),
[buldoz-aws](https://github.com/buldoz-dev/buldoz-aws), and
[buldoz.dev](https://github.com/buldoz-dev/buldoz.dev) for this site.

## Where a change goes

| Change | Repository |
|---|---|
| a contract: spec, JSON schema, proto, test vector | buldoz first, then synced into buldoz-python (`scripts/sync_contracts.py`), then the engine's `BULDOZ_PYTHON_REV` bumped |
| engine behaviour, CLI, state store, fake provider | buldoz |
| the SDK, canonical JSON, IR model, provider SDK | buldoz-python |
| AWS types, mappings, normalizers | buldoz-aws |
| a behaviour a real provider showed | buldoz-aws, **and** the fake provider learns it with an engine test in buldoz: the engine never depends on a provider |

Specs mark open choices as **(proposal)** and the ones most worth
challenging with ◆: that is where review helps most.

## Building and testing

Python 3.13 and [uv](https://docs.astral.sh/uv/); the repositories side by
side, at the pinned commits ([install](../getting-started/install.md)).

=== "buldoz (engine)"

    ```sh
    uv sync
    uv run pytest -n auto --dist loadgroup   # unit tests + conformance suite, in parallel
    uv run pytest -m perf conformance/perf   # performance guard (serial)
    uvx ruff check packages conformance bench
    ```

    The S3 store tests use a local VersityGW server, as CI does.

=== "buldoz-python"

    ```sh
    uv sync
    uv run pytest
    uvx ruff check .
    ```

=== "buldoz-aws"

    ```sh
    podman run -d --name buldoz-floci -p 127.0.0.1:19566:4566 docker.io/floci/floci:2.6.0
    uv sync
    BULDOZ_TEST_FLOCI_ENDPOINT=http://127.0.0.1:19566 uv run pytest -n 4 --dist loadgroup -m "not timing"
    uv run pytest -m timing
    uvx ruff check .
    uv run python -m buldoz_aws.registry.build          # after registry changes
    uv run python -m buldoz_aws.registry.build --check  # does a clean build give the recorded report?
    ```

The conformance suite reaches the engine only through its adapter (the CLI
with `--json`, the fake cloud's control API, the store's own interface):
keep it that way, it is what a second engine implementation will be
checked against.

## This site

```sh
git clone https://github.com/buldoz-dev/buldoz.dev.git
cd buldoz.dev
uv run mkdocs serve
```

Pages are Markdown under `docs/`. The CLI reference, the AWS type list and
the specifications are generated at build time from the code repositories
(see the site's README); fix those in the code, then bump `REVS`.
