# Architecture

## Repositories

| Repository | Contents | Depends on |
|---|---|---|
| [buldoz](https://github.com/buldoz-dev/buldoz) | the engine and `bdz` CLI, the state stores, the registry build tool, the fake cloud and provider, the conformance suite, and the **contracts**: specs, JSON schemas, protos, test vectors | buldoz-python, at the commit in `BULDOZ_PYTHON_REV` |
| [buldoz-python](https://github.com/buldoz-dev/buldoz-python) | the `buldoz` SDK (front-end and synth runtime), `buldoz-core` (canonical JSON, hashing, IR model, registry bundles), `buldoz-provider` (go-plugin, tfplugin5/6 and extension stubs, provider SDK, installer) | copies of the contracts (`CONTRACTS_REV`), never the engine |
| [buldoz-aws](https://github.com/buldoz-dev/buldoz-aws) | the AWS provider (native mappings, Cloud Control tier), its registry sources and build, the fault-injection proxy, the AWS conformance suite, the `tfaws` packaging of `hashicorp/aws` | the engine at `BULDOZ_REV` (and buldoz-python at that engine's pin) |
| [buldoz-javascript](https://github.com/buldoz-dev/buldoz-javascript) | the TypeScript/JavaScript SDK (preview), run under Deno | copies of the contracts (`CONTRACTS_REV`) |
| [buldoz-testinfra](https://github.com/buldoz-dev/buldoz-testinfra) | the real-AWS nightly's infrastructure: Buldoz stacks, applied nightly by CI | buldoz-aws |

Contracts are canonical in the engine repository; language repositories
carry byte-for-byte copies and the engine's suite checks them. The engine
never depends on a provider: when a real provider reveals a behaviour the
engine must handle, the fake provider learns to reproduce it and an engine
test covers it.

## Engine packages

| Package | |
|---|---|
| `buldoz-engine` | synth host, lock file, resolver, planner, observation, executor, recover, rebuild, the CLI, the reconciler (preview) |
| `buldoz-store` | the state store interface, SQLite and S3 implementations |
| `buldoz-registry` | the registry build tool: layers, overrides, provenance, CloudFormation import |
| `buldoz-fake` | the fake cloud daemon and the fake provider |

## Pipeline

```text
 program ──synth──▶ IR ──resolve──▶ pinned IR ──observe──▶ observations ──plan──▶ plan ──apply──▶ cloud
```

| Step | Where | In | Out |
|---|---|---|---|
| synth | the `buldoz` SDK, in a sandboxed subprocess; RPC to the engine for lookups, data sources, other stacks' values, known values | the program, `buldoz.toml` config | the [IR](../concepts/ir.md) (canonical JSON) |
| resolve | engine | IR, registry bundles, lock file | types pinned, autonames and derived identities computed |
| observe | engine ↔ providers (gRPC) | state rows, freshness rules | observations: bulk lists by owner tag, reads by id, cache |
| plan | engine | desired, applied, observed | actions (three-way diff), preconditions, unknowns with envelopes: the [plan file](../concepts/plans.md) |
| apply | engine ↔ providers, state store | plan file | journaled cloud calls under a lease; rows, runs, exports |

Each boundary has a spec: the IR (01), the synth RPC (06), the backend
contract and wire protocol (05), the plan artifact (08), the state (03) and
store (04). Anything on one side can be replaced if it honours its
contract: the [TypeScript front-end](../guides/typescript-sdk.md) producing
the same IR, a Terraform provider instead of a native one.

## Providers

A provider is a separate process. The engine starts it with the go-plugin
handshake and speaks `tfplugin6`/`tfplugin5` plus, for Buldoz providers,
the `buldoz.v1.Extension` gRPC service. One client in the engine serves
both; a plain Terraform provider is the same thing with the extension
missing. See [providers](../concepts/providers.md).

Registries are content-hashed bundles, loaded per type: a plan only reads
the entries of the types it uses, which keeps startup fast with 1,700 AWS
types.

## The conformance suite

The suite drives the engine from outside, as a subprocess with `--json`,
and talks to the fake cloud and the store through their own interfaces. It
injects crashes at every point of the write protocol, runs against SQLite
and S3 stores, with the provider extension on and off. The engine is a
Python prototype; the suite is written so that a second implementation
(a Rust engine is planned) can be checked against the same tests.

## Performance

Measured by the engine's benchmark (fake cloud, one laptop):

| | |
|---|---|
| `bdz --help` | about 50 ms |
| no-change plan, 1,000 resources | about 0.7 s |
| no-change plan, 5,000 resources | about 2.2 s |

Details and the guards that keep them: the engine's
[perf plan](https://github.com/buldoz-dev/buldoz/blob/main/docs/plan/perf.md).
