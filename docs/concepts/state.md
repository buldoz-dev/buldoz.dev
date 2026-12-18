# State, journal and recover

The state store keeps what the cloud cannot tell: what Buldoz last applied,
an audit trail, and the operations in flight. Most of it is a **cache** the
cloud can refill; a few parts are **authoritative**.

| Table | Kind | Holds |
|---|---|---|
| `meta` | authoritative | the store id (the `buldoz:managed-by` marker), key metadata, settings |
| `resources` | cache (mostly) | one row per resource: address, type, pid, status, applied inputs, last observation, lifecycle, dependencies |
| `journal` | authoritative | one entry per cloud mutation: intent, outcome |
| `locks` | authoritative while held | one lease record per stack |
| `runs` | authoritative | one record per command that wrote: plan hash, inputs, who ran it, summary |
| `exports` | authoritative | each stack's [exports](stack-references.md), as definitions (pointers), never values |
| `readers` | cache | which stacks read which exports and resources |

Stores: SQLite (`sqlite:<path>`, the default) or S3
(`s3://<bucket>/<prefix>?region=<region>`); see
[Stacks and state stores](../getting-started/stacks-and-stores.md). Both
implement the same operations: conditional writes, leases with fencing
tokens, and a store clock.

Inspect it:

```console
$ bdz state list
  base                                     live      fake:Tagged  fake/fake/000000000001/eu-west-3/fake:Tagged/{"Id":"tagged-00000001"}
  net/link                                 live      fake:Named  fake/fake/000000000001/-/fake:Named/{"Name":"link-1"}
$ bdz state show base          # one row (--reveal: sensitive values in clear)
$ bdz show base                # applied vs observed, and where it is declared
```

## Leases

Every command that writes takes an **exclusive lease** on the stack (or the
`--target` subtrees) and renews it while it runs. A second `bdz apply` on
the same stack waits up to `--lock-timeout` (default 5 minutes), then exits
`5`. Each lease carries a fencing token checked on every write, so a run
that lost its lease (paused laptop, network split) cannot overwrite the
next one's work.

`plan`, `show`, `output`, `whoami` and the read-only `state` commands take
no lease and write nothing.

## Journal and recover

Every cloud mutation follows one order:

```text
1. journal: intent          (what is about to be sent, with a client token)
2. cloud call
3. journal: pending         (long-running operation token, if any)
4. state row: applied inputs, observation
5. journal: done | failed
```

A crash (or `kill -9`, or a lost network) can happen between any two
steps; the engine's conformance suite injects one at each point. The
journal entry left open says what was being done, and **recover** finishes
or rolls it back from what the cloud shows:

| Open entry | Recover |
|---|---|
| create | look for the object: by its derived identity, the identifier journaled, the ownership markers, the client token, the natural name. Found and proven ours: record it. Not found: abandoned (the next plan creates it). |
| update | observe; the cloud has the intended values: done; otherwise abandoned (the next plan sends them again) |
| delete | observe; gone: done; still there: back to live |
| long-running operation | poll its token, then as above |

Recover never calls the cloud's write APIs: it observes, polls and fixes
the state. A create that could not be found by any means is abandoned
**with an orphan-suspect report**: unowned objects of that type created in
the same time window are listed, never deleted automatically.

When a create failed in a way that may have left an object behind, on a
type where nothing could find it again (no client token, natural key or
derived identity, its tags not written), the apply does not retry it: the
plan marks the resource **possible orphan** until `bdz recover` has listed
the suspects for a person to check; the next plan creates it.

`bdz apply` recovers the stack before doing anything else. `bdz plan`
writes nothing, so it does not recover: it lists the resources blocked by
an unfinished operation and tells you to run `bdz recover` (or apply).
Under `--strict`, blocked resources are a strict finding (exit `3`).

```sh
bdz recover        # finish or roll back interrupted operations, nothing else
```

Replacements are journaled the same way: the row keeps tracking the old
object until the new one is confirmed, and an old object left behind by a
crash (a **deposed** object) is deleted by the next apply.

## Rebuild

Lost the state? The cloud still knows what is yours, through the
[ownership markers](ownership.md). Create an empty store with the **same
store id** (the value of the `buldoz:managed-by` tag), then rebuild:

```sh
bdz state init --store-id b2okmile2zcxuu7zk5czf2h4me
bdz state rebuild --dry-run      # report only
bdz state rebuild
```

```console
Rebuild rebuilt: 2 row(s) written, 0 kept, 0 conflict(s), 0 vanished
Exports not restored by rebuild: base_id (added), base_name (added). The next `bdz apply` writes them (`bdz plan` lists them as export changes).
```

How it works:

1. For each type of the stack's registries that can be listed by owner,
   list the objects carrying the stack's markers. A provider with a tag
   index (AWS: the Resource Groups Tagging API) is asked first which types
   hold any, so only those are listed (`--no-owner-index` lists them all).
2. Walk the exclusive collections of the parents found (security group
   rules, for example), and find the types without tags by their natural
   name, using the program (`--no-program` to rebuild from markers only).
3. Write the rows with the observation filled in and the applied inputs
   **unknown**: the next plan compares the program with the cloud
   (two-way) and shows such differences as `unverified` updates.

It never guesses: an address claimed by two objects is reported as a
conflict, and rows whose object is not found are reported `vanished`, not
deleted (`--prune` drops them). A rebuild does not block applies while it
searches the cloud.

What a rebuild cannot restore, and says so: values the cloud never returns
(write-only inputs, provider-private data), state-only resources, deletion
history, and exports (the next apply writes them again).

The same works for one resource you dropped by mistake: `bdz state forget
<address>` removes a row and leaves the cloud and the markers alone, so the
next `bdz state rebuild` finds it again.

## Other state commands

| Command | Does |
|---|---|
| `bdz state copy --to URL [--all]` | copy the stack's (or every stack's) state to an empty store with the same store id, without touching the cloud: moving from SQLite to S3, for instance |
| `bdz state migrate` | migrate every row to the current schema now (rows are otherwise migrated lazily) |
| `bdz state keys …`, `bdz state rekey`, `bdz state hmac-audit` | [encryption keys](secrets.md#keys) |
| `bdz state readers` | which stacks read this one ([stack references](stack-references.md#readers)) |
| `bdz state history ADDRESS` | planned: the command exists but is not implemented yet |
| `bdz state release ADDRESS` | planned: remove the markers and keep the object (today: `retain_on_delete` and remove it from the program) |

Specification: [03 State](../reference/specs/03-state.md),
[04 State store](../reference/specs/04-state-store.md).
