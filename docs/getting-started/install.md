# Install

Buldoz is not on PyPI yet (the `buldoz` name there is held by a
placeholder). You install it from its git repositories with
[uv](https://docs.astral.sh/uv/), which also fetches the Python it needs.

**Requirements:** git, uv and Linux (what CI runs; other Unix systems are
untested). Python 3.13, which uv installs if missing. `gpg` only to install
Terraform providers.

Buldoz is three repositories, checked out side by side (the workspaces
refer to each other as `../buldoz`, `../buldoz-python`):

| Repository | What |
|---|---|
| [buldoz](https://github.com/buldoz-dev/buldoz) | the engine, the `bdz` CLI, the state stores, the fake cloud |
| [buldoz-python](https://github.com/buldoz-dev/buldoz-python) | the Python SDK `buldoz`, and the libraries engine and providers share |
| [buldoz-aws](https://github.com/buldoz-dev/buldoz-aws) | the native AWS provider |

## The engine alone

Enough for the [fake-cloud tutorial](first-stack.md):

```sh
mkdir buldoz-src && cd buldoz-src
git clone https://github.com/buldoz-dev/buldoz.git
git clone https://github.com/buldoz-dev/buldoz-python.git
git -C buldoz-python checkout "$(cat buldoz/BULDOZ_PYTHON_REV)"   # the SDK commit the engine is tested with
cd buldoz
uv sync
uv run bdz --version
```

```console
bdz 0.1.0 (buldoz-engine, python)
```

## With the AWS provider

The AWS provider's workspace contains the engine and the SDK too. Check out
the engine commit the provider is tested against (`BULDOZ_REV`), then build
the provider's registry bundle (the AWS type metadata, about 30 MB, built
from the repository in a few seconds):

```sh
mkdir buldoz-src && cd buldoz-src
git clone https://github.com/buldoz-dev/buldoz-aws.git
git clone https://github.com/buldoz-dev/buldoz.git
git clone https://github.com/buldoz-dev/buldoz-python.git
git -C buldoz checkout "$(cat buldoz-aws/BULDOZ_REV)"
git -C buldoz-python checkout "$(cat buldoz/BULDOZ_PYTHON_REV)"
cd buldoz-aws
uv sync
uv run python -m buldoz_aws.registry.build
uv run bdz --version
```

## Using `bdz` in your projects

Your infrastructure projects live anywhere. Activate the environment you
synced (`buldoz/.venv`, or `buldoz-aws/.venv` for AWS) so `bdz`, `buldoz`
and the providers are on your path:

```sh
source ~/buldoz-src/buldoz-aws/.venv/bin/activate
cd ~/infra/my-project
bdz plan
```

`uv run --project ~/buldoz-src/buldoz-aws bdz plan` works too, without
activating anything.

Programs can also be written in TypeScript or JavaScript (preview, run
under Deno): see the [TypeScript SDK](../guides/typescript-sdk.md).

!!! tip "Editor support"
    `bdz sdk stubs` writes typed stubs (`typings/`) for the registries your
    project pins: every class, property and attribute, with their types.
    Pyright picks them up from `typings/`; for mypy set `MYPYPATH=typings`.

## Updating

`git pull` in each repository (keeping the pins above), then `uv sync`, and
rebuild the AWS bundle after a buldoz-aws update. There are no stable
releases yet: formats (state, plans, lock file) carry versions and are
migrated forward, but expect changes.
