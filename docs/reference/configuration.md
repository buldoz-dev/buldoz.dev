# Configuration: `buldoz.toml`

Every `bdz` command reads `buldoz.toml` from the current directory or its
nearest parent (`-C DIR` to point elsewhere). Commit it, with
`buldoz.lock`.

```text
myinfra/
  buldoz.toml        project configuration (committed)
  buldoz.lock        lookup, provider and registry pins (committed)
  main.py            entry
  .buldoz/           local only, git-ignored: state.db (SQLite store), plans/
```

## Full example

```toml
[project]
name = "shop"                     # buldoz.get_project(); default: the directory's name
runtime = "python"                # the only runtime so far
entry = "main.py"                 # default main.py
stack = "shop-{stage}"            # templated with config values
previous_stacks = ["demo-{stage}"]   # stack rename: aliases to the old stack (Moves)

[config]                          # Config().get / require
stage = "dev"
memory_size = 256
"aws:region" = "eu-west-3"        # the default aws provider
"aws:account" = "123456789012"    # required for aws
api_token = { secret = "ssm:/shop/api-token" }   # Config().require_secret("api_token")

[store]
url = "sqlite:.buldoz/state.db"   # default; or "s3://bucket/prefix?region=eu-west-3"
keks = []                         # KEK URIs this project trusts in the store's key records

[registries]
aws = "2026.12"                   # bundle version shipped by the installed provider
# fake = { path = "../fake-registry" }

[providers]
aws = { source = "buldoz/aws" }

[refresh]
max_age = "PT10M"
[refresh.types."aws:AWS::IAM::Role"]
max_age = "PT1H"

[synth]
timeout = "PT2M"

[credentials.default]
source = "ambient"

[reconcile]                       # read by the reconciler (preview)
resync = "PT1H"

[env.prod]                        # selected with -e prod or BULDOZ_ENV=prod
config = { stage = "prod", memory_size = 1024 }
store = { url = "s3://acme-buldoz-state/shop?region=eu-west-3" }
```

Unknown sections are an error.

## `[project]`

| Key | Default | |
|---|---|---|
| `name` | the directory's name | `buldoz.get_project()` |
| `runtime` | `python` | the front-end; only `python` exists |
| `entry` | `main.py` | the program, relative to the project root |
| `stack` | required (or `-s` / `BULDOZ_STACK`) | the stack name; `{key}` is replaced by config value `key` |
| `previous_stacks` | `[]` | earlier names of this stack, templated the same way: every resource gets an alias there ([moves](../concepts/moves.md#moving-many-resources)) |

Stack names: letters, digits, `-`, `_`, `.`.

## `[config]`

Values for `Config()`. Keys without a namespace belong to the project;
`"aws:region"` belongs to `Config("aws")` and configures the default `aws`
provider:

| Key | |
|---|---|
| `aws:region` | region of the default provider |
| `aws:account` | **required**: the account; every phase's credentials are checked against it |
| `aws:default_tags` | tags merged into every taggable resource (resource tags win) |
| `aws:partition` | `aws` by default |

A value written `{ secret = "<ref>" }` is a [secret ref](../concepts/secrets.md#passing-a-secret),
returned only by `get_secret` / `require_secret`.

Overrides, highest first: `-c key=value` (repeatable), `BULDOZ_CONFIG_<KEY>`
variables, `[env.<name>]`, `[config]`. Values from `-c` and variables are
text (use `get_int`, `get_bool`…); an inline TOML table or array is parsed
(`-c 'token={ secret = "env:TOKEN" }'`). In variable names `__` stands for
`:` and the key is lower-cased: `BULDOZ_CONFIG_AWS__ACCOUNT` sets
`aws:account`.

## `[store]`

| Key | Default | |
|---|---|---|
| `url` | `sqlite:.buldoz/state.db` | `sqlite:<path>` (relative to the project root) or `s3://<bucket>/<prefix>?region=<region>[&endpoint=<url>]` |
| `keks` | `[]` | KEK URIs this project accepts in the store's key records (`kms:…`); passphrase KEKs need no entry |

An S3 store is created with `bdz --store s3://… state init` (`--shards N`,
default 16) and uses the standard AWS credential chain of the `bdz`
process. The bucket must have default encryption. See
[stacks and stores](../getting-started/stacks-and-stores.md).

## `[registries]`

`<namespace> = <value>`, one per type namespace the program uses:

| Value | Bundle |
|---|---|
| `"2026.12"` | the bundle shipped by the installed `buldoz_<namespace>` package whose version is, or starts with, this; else `~/.cache/buldoz/registries/<namespace>/<version>` |
| `{ path = "dir" }`, or a string naming a directory | that bundle directory (relative to the project root) |

The bundle's root hash is pinned in `buldoz.lock`; `bdz registry upgrade
<namespace> [version]` moves the pin.

## `[providers]`

`<kind> = { … }`: the key is the type namespace.

| Key | |
|---|---|
| `source` | `"buldoz/<name>"`: a native provider, the Python package `buldoz_<name>`; or `"<host>/<namespace>/<name>"`: a Terraform provider |
| `version` | exact version; required for Terraform providers |
| `signing_keys` | extra OpenPGP fingerprints accepted for a Terraform provider's `SHA256SUMS` |
| `command` | instead of `source`: a command to start (`["python", "-m", "…"]`) |
| `env` | variables set for the provider process |
| `pass_env` | variables passed from your environment: names, or prefixes ending in `*` (`["AWS_*", "TF_LOG"]`) |

A provider process gets only an allowlist of your environment (`PATH`,
`HOME`, `USER`, `TMPDIR`, `TZ`, `LANG`, `LC_*`, proxy and CA variables),
then `pass_env`, then `env`. A provider named `aws` gets `AWS_*` by
default. `BULDOZ_PASSPHRASE` is never passed. See
[providers](../concepts/providers.md).

## `[refresh]`

| Key | Default | |
|---|---|---|
| `max_age` | `PT10M` | how old a cached observation may be, for types read one by one |
| `types."<type>".max_age` | | per type |

Durations are ISO 8601 (`PT10M`, `PT1H`). See [freshness](../concepts/drift.md#freshness).

## `[synth]`

| Key | Default | |
|---|---|---|
| `timeout` | `PT2M` | how long the program may run |

## `[credentials]`

`[credentials.<provider id>.<phase>]`, with `default` for any provider id
or any phase. Provider ids: `aws.default`, `aws.<name>`. Phases:
`resolve`, `observe`, `secrets`, `apply`.

| Key | |
|---|---|
| `source` | `ambient` (default), `file`, `static`; `profile:<name>`, `web_identity`, `assume_role` are planned and refused today |
| `path` | `file`: a JSON object of credentials, re-read on refresh |
| `credentials` | `static`: the credentials table |

See [credentials per phase](../concepts/providers.md#credentials-per-phase).

## `[reconcile]`

Read by the [reconciler](../guides/reconcile.md) (preview), from the
revision it reconciles; other commands ignore it.

| Key | Default | |
|---|---|---|
| `resync` | `PT1H` | periodic iteration |
| `full_resync` | `PT24H` | an iteration refreshes `full` when the last full refresh is older |
| `sync`, `prune`, `self_heal`, `gate` | `auto`, `true`, `true`, none | policy, planned (M6.2): any other value stops the iteration in `Error` |

Unknown keys stop the iteration too.

## `[env.<name>]`

An overlay on everything above, selected with `-e <name>` or
`BULDOZ_ENV`. Tables merge key by key; a value replaces.

```toml
[env.prod]
config = { stage = "prod" }
store = { url = "s3://acme-buldoz-state/shop?region=eu-west-3" }

[env.prod.credentials."aws.default".apply]
source = "file"
path = "/run/ci/apply-creds.json"
```

## Environment variables

| Variable | |
|---|---|
| `BULDOZ_ENV` | `-e` |
| `BULDOZ_STACK` | `-s` |
| `BULDOZ_STORE` | `--store` |
| `BULDOZ_LOCKED=1` | `--locked` |
| `BULDOZ_CONFIG_<KEY>` | a config value |
| `BULDOZ_PASSPHRASE` | the passphrase of the store keys |
| `BULDOZ_PLAIN_OVERLAYS` | directories holding plain Terraform provider overlays (`<kind>.json`) |
| `BULDOZ_SCHEMA_CACHE` | Terraform provider schema cache directory (default `~/.cache/buldoz/schemas`) |
| `BULDOZ_SYNTH_TRACEBACK=1` | full Python tracebacks on synth errors |
| `BULDOZ_SYNTH_KEEP_TMP=1` | keep synth's temporary directory |
| `BULDOZ_PERF=<file>` | write timing spans of the run to a file |
| `BULDOZ_AWS_OWNED_TYPES` | AWS provider: `aws`, `off`, or a list of namespaces trusted for the tag index |

Precedence for every setting: flag, then variable, then `[env.<name>]`,
then the top level, then the default.

Specification: [13 CLI and project configuration](specs/13-cli-config.md).
