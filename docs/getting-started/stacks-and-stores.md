# Stacks and state stores

## Stacks

A **stack** is the unit of ownership and locking: one program, deployed
once, is one stack. Every resource Buldoz creates is tagged with its stack,
and an apply holds a lease on the stack (or on the subtrees it touches).

The stack name comes from `buldoz.toml`, templated with config values, so
one program serves several environments:

```toml
[project]
name = "orders"
stack = "orders-{stage}"

[config]
stage = "dev"
batch_size = 10

[env.prod]
config = { stage = "prod", batch_size = 50 }
store = { url = "s3://acme-buldoz-state/orders?region=eu-west-3" }
```

```sh
bdz plan                 # stack orders-dev, local store
bdz -e prod plan         # stack orders-prod, S3 store, batch_size 50
```

`[env.<name>]` overlays any table of the file: a value replaces, a table
merges key by key. The stack can also be given with `-s` or `BULDOZ_STACK`.
Precedence: CLI flag › environment variable › `[env.<name>]` › top level ›
default. See [Configuration](../reference/configuration.md).

Programs read their stack and project with `buldoz.get_stack()` and
`buldoz.get_project()`. Several stacks can share one store; a stack reads
another's exports with a [`StackReference`](../concepts/stack-references.md).
Renaming a stack keeps its resources: list the old name in
`project.previous_stacks` ([Moves](../concepts/moves.md)).

## State stores

The state store holds each stack's rows (what Buldoz applied and last
observed), the journal of operations in flight, leases, run records,
exports and the store's keys. Two implementations:

| Store | URL | For |
|---|---|---|
| SQLite | `sqlite:<path>` (default `sqlite:.buldoz/state.db`, relative to the project) | one machine: development, tutorials |
| S3 | `s3://<bucket>/<prefix>?region=<region>` (`&endpoint=<url>` for S3-compatible servers) | teams and CI |

Set it in `buldoz.toml` (`[store] url`), with `--store` or with
`BULDOZ_STORE`.

A SQLite store is created on first use. An S3 store is created explicitly,
once:

```sh
bdz --store "s3://acme-buldoz-state/orders?region=eu-west-3" state init
```

- The S3 store uses only create-only writes (`If-None-Match`), so it needs
  no DynamoDB table and works on S3-compatible servers. It refuses a bucket
  without default encryption.
- Store access uses the standard AWS credential chain of the `bdz` process
  (environment, profile, instance role), not the per-phase identities of the
  providers.
- The store has an id, created by `state init`. It is written on every
  resource Buldoz owns (`buldoz:managed-by` tag), so two installations using
  the same stack name in one account never claim each other's resources.

### Encryption keys

Sensitive values never reach the store in clear: secrets you pass are
stored as HMACs; values Buldoz must recover (generated secrets, write-only
inputs such as Lambda inline code) are encrypted with a per-stack data key.
Create the keys when you create the store:

```sh
export BULDOZ_PASSPHRASE=...           # key-encryption passphrase (argon2id)
bdz state init --kek passphrase        # store, HMAC key and this stack's data key
bdz state keys init -s other-stack     # another stack's data key
```

On a local store, the first `bdz plan` that needs the keys creates them
(passphrase from `BULDOZ_PASSPHRASE`, or typed twice), and `state init
--kek passphrase` adds them to a store created without.

From the CLI, the passphrase is the only key-encryption key so far; KMS
keys are specified (`[store] keks`) but not wired to `state init` yet.
`--encryption full` seals whole rows, not only sensitive fields. Details:
[Secrets](../concepts/secrets.md).

### Moving and repairing state

| Command | Does |
|---|---|
| `bdz state copy --to <url>` | copy the stack's state (`--all`: every stack) into an empty store, same store id: SQLite to S3, for instance |
| `bdz state rebuild` | rebuild rows from the cloud's ownership tags ([State](../concepts/state.md#rebuild)) |
| `bdz recover` | finish or roll back operations an interrupted run left open |
| `bdz state forget <address>` | drop a row, leave the object in the cloud |
| `bdz refresh` | re-read every resource and update the cached observations |

The `.buldoz/` directory also holds plan files (`.buldoz/plans`). It is
local: commit `buldoz.toml`, `buldoz.lock` and your program, never
`.buldoz/`.
