# Lookups and the lock file

A program sometimes needs facts from outside: an existing VPC, a list of
office IP ranges kept in another system. Buldoz resolves such values
**once**, pins them in `buldoz.lock` next to the program, and replays them
on every later synth. A plan never changes because an outside answer
changed silently: the change shows as a lock file diff.

Commit `buldoz.lock`.

## What reads outside the program

| API | Reads | Status |
|---|---|---|
| `buldoz.inventory(type, filter=None, provider=None)` | existing resources of a type that **no stack manages**, through the provider, as `[{pid, properties, tags}]` | works (AWS provider and fake) |
| `@buldoz.data_source` | any code of yours, run by the engine outside the synth sandbox (network allowed) | works |
| `buldoz.lookup(kind, args, provider=None)` | a provider function (`aws.ec2.get_ami`-style) | **planned**: the API exists, no provider serves lookups yet |
| `aws.ec2.Vpc.get(name, id)` (`Resource.get`) | one existing resource with its attributes as outputs | **planned** |
| `StackReference(...)` | another Buldoz stack's exports | works, but live, not pinned: see [stack references](stack-references.md) |

The program itself cannot reach the network: synth runs in a sandbox that
blocks sockets and subprocesses ([IR](ir.md)). These APIs are how outside
facts get in.

### Inventory

```python
import buldoz

queues = buldoz.inventory("aws:AWS::SQS::Queue", {"tags": {"team": "web"}})
legacy_arns = sorted(q["properties"]["Arn"] for q in queues)
```

The type is the registry type (`aws:AWS::SQS::Queue`), as listed in the
[AWS type reference](../reference/aws-types.md). The filter narrows by
`tags` (all must match) or `by_ids` (primary identifiers). Objects carrying
Buldoz ownership markers are never returned. Reads use the `resolve`
[credential phase](providers.md#credentials-per-phase).

### Data sources

```python title="sources.py"
import buldoz

@buldoz.data_source
def office_cidrs(*, team: str) -> list[str]:
    # runs in the engine's worker process: network and files allowed
    return [f"10.{len(team)}.0.0/16"]
```

```python title="main.py"
from sources import office_cidrs

cidrs = office_cidrs(team="web")      # keyword arguments only
```

Rules:

- define it at the top level of a module of the project (not the entry
  module), decorated with `@buldoz.data_source`; the engine runs only
  functions it can see carrying that decorator;
- arguments by keyword; they, with a hash of the module's source, form the
  lock key, so **editing the module invalidates its entries**;
- the result must be JSON, and must not be sensitive (return a
  `secret_ref` instead).

## The lock file

After the first plan of the example above:

```json title="buldoz.lock"
{
  "entries": {
    "sha256:1007ea62…": {
      "args": { "team": "web" },
      "kind": "data:sources:office_cidrs",
      "resolved_at": "2026-12-18T16:48:15Z",
      "source": { "hash": "sha256:3427009f…", "module": "sources:office_cidrs" },
      "value": ["10.3.0.0/16"]
    },
    "sha256:c303a98a…": {
      "args": {},
      "backend": { "account": "000000000001", "kind": "fake", "partition": "fake", "region": "eu-west-3" },
      "kind": "inventory:fake:Tagged",
      "resolved_at": "2026-12-18T16:48:15Z",
      "value": { "items": [] }
    }
  },
  "lock_version": 1,
  "registries": {
    "fake": { "root": "sha256:844cd5a2…", "version": "2026.12.0" }
  }
}
```

- `entries`: one per distinct call (kind, provider instance, arguments).
  Entries never expire on their own.
- `registries`: the [registry](providers.md#registries) bundle each
  namespace was planned with (version and content hash).
- `providers`: for Terraform providers, the binary's version and hash per
  platform.
- No secret is ever written to it.

## Resolve mode and `--locked`

| Mode | On a call not in the lock file |
|---|---|
| resolve (default, local) | resolve it, write the entry, continue |
| strict (`--locked` or `BULDOZ_LOCKED=1`, for CI) | fail with `LockMiss` and the program line; write nothing |

```console
$ bdz --locked plan
error: SynthError: LockMiss: data:sources:office_cidrs is not in buldoz.lock at main.py:5 (run without --locked to resolve it)
```

In CI, plan with `--locked`: a plan then depends only on committed files.

## Commands

| Command | Does |
|---|---|
| `bdz lock verify` | synth in strict mode: fails if any call is missing from the lock file |
| `bdz lock refresh [--kind KIND]` | re-resolve entries (all, or one kind: `inventory:…`, `data:…`, `lookup:…`) |
| `bdz lock prune` | drop entries no synth uses any more |
| `bdz registry upgrade` | move a registry pin ([providers](providers.md#registries)) |

Specification: [06 Synth RPC § Lock file](../reference/specs/06-synth-rpc.md#lock-file).
