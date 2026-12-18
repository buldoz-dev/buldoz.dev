# Renames and moves between stacks

Changing a resource's address, or moving it to another stack, never
recreates it if you say where it came from. A move rewrites the
[ownership markers](ownership.md) and moves the state row: no create, no
delete. It is declared in the program and reviewed in a plan, like any
change.

## Rename within a stack

```python
from buldoz import ResourceOptions
from buldoz.providers import fake

fake.Tagged("jobs", size=1, opts=ResourceOptions(aliases=["queue"]))   # was "queue"
```

```console
$ bdz plan
Stack old
  > move            jobs  (fake:Tagged)
      reason: alias of old/queue
      from: old/queue
Plan: 1 move.
```

An alias string is the full previous address in the same stack. `Alias(name=,
parent=, stack=)` gives it in parts, Pulumi style: `name` defaults to the
resource's name and `parent` to its parent. Once applied, the alias is
inert and can stay or go.

## Move to another stack

Both stacks must be in the same state store. **The destination drives**:
the program that will manage the resource declares where it comes from.

```python title="new/main.py (destination)"
from buldoz import Alias, ResourceOptions
from buldoz.providers import fake

fake.Tagged("jobs", size=2, opts=ResourceOptions(aliases=[Alias(name="jobs", stack="old")]))
```

```console
$ bdz plan
Stack new
  > move            jobs  (fake:Tagged)
      reason: alias of old/jobs
      from: old/jobs
  ~ update          jobs  (fake:Tagged)
      reason: config change
      Size: 1 → 2
Plan: 1 move, 1 update.
```

The destination's diff is computed against the source row: the move, then
any change, in one plan.

In the **source**, replace the resource with `moved_out`, so the order in
which CI applies the two stacks does not matter:

```python title="old/main.py (source)"
import buldoz

buldoz.moved_out("jobs", to_stack="new")
```

```console
$ bdz plan          # in old, before the destination applied
Stack old
  … await_move      jobs  (fake:Tagged)
      reason: moving to stack new
Plan: 1 await_move.
$ bdz plan          # after
Stack old
  warning: move complete: jobs is now new/jobs; its moved_out can be removed
No changes.
```

Without `moved_out`, the source plan sees a resource removed from the
program and plans a **delete** if it runs first. After the move, a source
program that still declares the resource fails ("moved to stack new");
it never plans a create.

### Moving many resources

```python
import buldoz
from buldoz import Stack

with buldoz.group("net", moved_from=Stack("legacy", "network")):
    ...   # every resource here gets an alias: net/vpc <- legacy / network/vpc
```

To rename a whole stack, list its previous name in `buldoz.toml`:

```toml
[project]
stack = "shop-{stage}"
previous_stacks = ["demo-{stage}"]   # every resource gets an alias to the same address there
```

## What a move refuses

- another store: release the resource in the source (`retain_on_delete`)
  and adopt it in the destination ([ownership](ownership.md#adopting-existing-resources));
- another type, or another account or region (that would be another
  object);
- a source resource not settled (`creating`, `partial`, `tainted`, an old
  object of a replace still around): finish it first;
- a parent with exclusive children (a security group with its rules) whose
  children do not all move with it;
- a row at the destination address **and** a live alias source: "both
  exist, choose".

A move takes the leases of both stacks and is journaled; a crash in the
middle is finished or rolled back by `bdz recover` from the markers.

There is no `bdz state move` command: moves are reviewed in plans.

Specification: [14 Moves between stacks](../reference/specs/14-stack-moves.md).
