# Concepts

What Buldoz does when you run `bdz plan` and `bdz apply`, and why.

## A run, step by step

```text
 program ──synth──▶ IR ──resolve──▶ pinned IR ──observe──▶ observations ──plan──▶ plan ──apply──▶ cloud
 main.py   (sandboxed)   (registry,   (types, names)   (bulk lists,      (three-way   (file,     (journaled,
                          lock file)                    cached reads)     diff)        hashed)    leased)
```

1. **Synth.** Your program runs once, in a sandboxed subprocess, and emits
   the [IR](ir.md): a JSON graph of resources, references and exports.
   Lookups and values from other stacks reach it through the engine, pinned
   in the [lock file](lock-file.md) or recorded in the IR.
2. **Resolve.** The engine checks the IR against the registry (the
   per-type metadata of each provider), pins every type to a registry
   revision, and resolves [autonames](../guides/python-sdk.md#autonaming).
3. **Observe.** The engine asks the providers what exists: listed in bulk
   per type where possible, read one by one only when the cache is stale
   ([freshness](drift.md#freshness)).
4. **Plan.** A [three-way diff](drift.md) of what the program wants, what
   Buldoz last applied and what the cloud reports gives the actions: create,
   update, replace, revert, delete, move. The result is a hashed
   [plan file](plans.md).
5. **Apply.** The executor runs the plan's actions in dependency order,
   under a lease, writing a [journal](state.md#journal-and-recover) entry
   before every call so a crash can be recovered.

`bdz plan` writes nothing to the state (on a new local store, it may create
the [store keys](secrets.md#keys) its plan file needs); only `apply`,
`refresh`, `recover` and the `state` commands do.

## The pages

| Page | Covers |
|---|---|
| [The IR](ir.md) | the program's only output, and why the engine never reads your code |
| [Stacks and ownership](ownership.md) | ownership tags, addresses, physical identities, adoption |
| [Three-way diff and drift](drift.md) | how changes are classified, drift reverted, `--strict`, freshness |
| [State, journal, recover](state.md) | what the store keeps, crash recovery, rebuilding from the cloud |
| [Plans](plans.md) | plan files as hashed contracts, staleness, unknowns |
| [Secrets](secrets.md) | sensitive values, HMACs, encryption, redaction |
| [Lookups and the lock file](lock-file.md) | values from outside the program, pinned |
| [Values from other stacks](stack-references.md) | exports as pointers, `StackReference`, readers |
| [Moves](moves.md) | renaming and moving resources without recreating them |
| [Providers](providers.md) | native and Terraform providers, the wire protocol, credentials per phase |

The normative versions are the [specifications](../reference/specs/index.md).
