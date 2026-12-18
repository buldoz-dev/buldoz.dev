# Secrets and sensitive values

Secrets never reach the git repository, the plan files, the logs or the
state in clear. What is stored instead depends on where the secret comes
from.

## Passing a secret

Refer to a secret, don't paste it:

```python
import buldoz
from buldoz import Config, secret_ref
from buldoz.providers import aws

config = Config()

fn = aws.lambda_.Function(
    "api",
    # …
    environment={"variables": {
        "DB_PASSWORD": secret_ref("ssm:/demo/db-password"),   # read at apply
        "API_TOKEN": config.require_secret("api_token"),      # from buldoz.toml
    }},
)
```

```toml title="buldoz.toml"
[config]
api_token = { secret = "secretsmanager:demo/api-token" }
```

Secret references:

| Ref | Resolved from |
|---|---|
| `ssm:/path` | an SSM parameter (SecureString), through the AWS provider |
| `secretsmanager:name` | a Secrets Manager secret, through the AWS provider |
| `ssm:<backend>@/path` | same, through a given provider instance (several AWS accounts) |
| `env:NAME` | the environment variable `NAME` of the `bdz` process; for local runs |
| `buldoz:<stack>/<address>#["Path"]`, `buldoz-export:<stack>/<name>` | another stack's sensitive attribute or export ([stack references](stack-references.md#sensitive-values)) |

A ref is resolved when needed (plan and apply, the `secrets`
[credential phase](providers.md#credentials-per-phase)), held in memory for
the run, and never written anywhere.

`Config().get_secret()` / `require_secret()` return a secret ref; reading a
secret config key with `get()` is an error, so it cannot leak by accident.

## What makes a value sensitive

- a secret ref, or a literal marked with `Output.secret(value)`;
- a property the provider marks sensitive or write-only (a database master
  password, an IAM access key's secret);
- anything derived from one: an f-string, `Output.format`, `.apply`, a
  `cel` expression over it;
- a value read from another stack where it is sensitive.

The mark holds at any depth: one secret among a Lambda's environment
variables is sensitive at that path, the other variables stay plain.

It is removed only explicitly, with `buldoz.nonsensitive(value)`; every
use is listed in the plan with its file and line.

## What is stored

| Kind | Example | Stored as |
|---|---|---|
| **given**: Buldoz can fetch it again | `secret_ref(…)`, `require_secret`, a password you pass | an **HMAC** plus the ref; never the value |
| **generated**: the cloud returns it once | a generated password or key secret | an **encrypted field** (AES-256-GCM under the stack's data key), or written to a **sink** |
| **echoed**: a given secret read back | a Lambda environment variable | the same HMAC as the input |

The HMAC lets the planner see that a secret changed without storing it: a
plan shows the change, never the value. Diffing never decrypts.

A **sink** writes a generated secret to a secret store at apply, so it
lives in one place with its own access control. It is a keyword on the
resource, naming the attribute and where to write it:
`sinks={"<attribute>": "ssm:/ci/generated-secret"}`. The AWS provider
serves `ssm:` sinks (SecureString parameters). Dependents then use the
value as an ordinary given secret.

Everywhere else (plan files, `bdz show`, logs, `--json` events, provider
error messages), sensitive values print as `(sensitive)`; the engine also
redacts their base64, URL-encoded and JSON-escaped forms. The lock file
never holds one.

## Keys

Encrypted fields need **store keys**: one data key per stack and a
store-wide HMAC key, kept in the store **wrapped** by a key-encryption key
(KEK). Today the KEK available from the CLI is a **passphrase**:

```console
$ export BULDOZ_PASSPHRASE='…'         # from your password manager or CI secret
$ bdz state init --kek passphrase
Store initialized: sqlite:/home/you/hello/.buldoz/state.db (store id yejlf23iacel3l6d4j6bugntym)
$ bdz state keys list
mode: fields
  created_at=…  kek=passphrase:argon2id:/A64mvdQZSbQ3KyoqdMHlQ==  key_id=hello-dev-key-1  stack=hello-dev  status=active
  created_at=…  kek=passphrase:argon2id:/A64mvdQZSbQ3KyoqdMHlQ==  key_id=hmac-key-1  location=meta  status=active
```

`state init --kek passphrase` creates the store's HMAC key and the
project's stack data key; another stack of the store gets its own with
`bdz state keys init -s <stack>`. You rarely need to run it first:

- on a new local store, the first `bdz plan` that must seal a value creates
  the same keys, with `BULDOZ_PASSPHRASE` or a passphrase typed twice
  ([Deploy to AWS](../getting-started/aws.md#secrets-and-lambda-code-need-store-keys));
- on a store that exists without keys, `state init --kek passphrase` adds
  them:

    ```console
    $ bdz state init --kek passphrase
    Store keys added to sqlite:/home/you/hello/.buldoz/state.db (store id e3svsmmwdwcjc46rn5bwnm2viy, passphrase KEK, mode fields). Values compared through their HMAC (secrets, write-only and sensitive values) show as changed once: the next apply sends them again, same values.
    ```

The passphrase itself is never stored (the `kek` value is its argon2id
salt). Every later command that needs the keys (plan files with sealed
values, apply, `bdz output --reveal`, `bdz state show --reveal`) reads
`BULDOZ_PASSPHRASE`, or asks for it on a terminal.

| Command | Does |
|---|---|
| `bdz state keys rotate` | new active data key for the stack (`--hmac`: a new HMAC key); the old key is retired but stays readable |
| `bdz state rekey` | re-encrypt now under the active key (otherwise on the next write) |
| `bdz state keys delete <id>` | delete a retired key; refused while anything may still reference it |
| `bdz state hmac-audit` | retired HMAC keys still referenced |

!!! note "Planned"
    AWS KMS keys as KEK (`kms:` KEKs served by the provider, with an
    encryption context per stack so `kms:Decrypt` can be granted per team)
    are specified and implemented in the engine's key code but not wired to
    the CLI yet: `--kek` accepts only `passphrase`. `age` recipients are
    not implemented.

### Without keys

A store without keys works, for local development: given secrets are
HMACed with a random per-store key kept in the store, and generated secrets
are only kept through a sink. Two limits:

- a plan that must carry a secret-derived value to the apply cannot be
  written to a file (`planfile.sensitive_literal`; on a new local store
  the plan creates the keys instead); `bdz apply --yes` (plan and apply in
  one process) still works;
- anyone who can read the store can test guesses against the HMACs.

Set up keys before using a shared store.

## Whole-state encryption

A store created with `bdz state init --kek passphrase --encryption full`
encrypts each row, journal entry, export and reader list whole, keeping in clear only what indexing needs (stack, address, pid,
status). Without the stack's key, `state list` then shows addresses only,
and `plan` needs the keys. The default mode, `fields`, encrypts only the
sensitive fields.

Independently, the S3 store refuses a bucket without default encryption,
and the SQLite store zeroes deleted data (`secure_delete`).

## Plans without the secrets phase

`bdz plan --no-secrets` plans without reading any secret or key, for a job
that must not see them (a pull request from a fork, for instance). Every
value compared through an HMAC is planned as unknown and settled at apply.
Such a plan cannot be written to a file if it must carry a sensitive
literal.

Specification: [15 Secrets and encryption](../reference/specs/15-secrets.md),
[10 Credentials § Plan without secrets](../reference/specs/10-credentials.md#plan-without-secrets).
