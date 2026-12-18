# Plans

A plan is a **file you can review and apply later**, and apply does exactly
what it says, or less, never more.

```console
$ bdz plan
…
Plan: 2 create, 2 export changes.
Plan hash: sha256:27f7a9b156e743ecfd3442e22dea273c0092efc54090738ea63a145084db9b4c
Plan file: /home/you/hello/.buldoz/plans/hello-dev.27f7a9b156e7.bdz-plan
$ bdz show .buldoz/plans/hello-dev.27f7a9b156e7.bdz-plan     # render it again
$ bdz apply .buldoz/plans/hello-dev.27f7a9b156e7.bdz-plan
```

## The plan file

- One JSON document, named `<stack>.<first 12 hex of its hash>.bdz-plan`,
  written to `.buldoz/plans/` (`--out DIR` to change).
- **Self-sufficient**: apply never runs the program again and needs neither
  the program, the lock file nor the registry on disk. The registry entries
  it uses, the backends' configuration and the expected provider binaries'
  hashes are inside. Plan in one CI job, apply the file in another.
- **Hashed**: its identity is the hash of its content. Apply refuses a file
  whose name does not match its content, and `--expect-hash` pins the exact
  plan a reviewer approved:

    ```sh
    bdz apply hello-dev.27f7a9b156e7.bdz-plan \
        --expect-hash sha256:27f7a9b156e743ecfd3442e22dea273c0092efc54090738ea63a145084db9b4c
    ```

- **Authenticated**: next to the plan, `bdz plan` writes a `.auth` file,
  a MAC of the plan hash under the store's HMAC key. Apply checks it, so a
  plan rewritten and renamed after its new hash is refused. Copy the
  `.auth` file with the plan (CI artifacts). Without it, apply needs
  `--expect-hash`.
- **No secrets in clear**: secret values appear as HMACs; values the
  program needs at apply that derive from secrets travel encrypted under the
  stack's data key, so applying such a plan needs the store's
  [keys](secrets.md#keys).
- Applied once: applying the same plan again exits `4` ("already
  applied").

## Stale plans

Nothing in a plan expires with time. Instead it pins what it relied on:

- the version of **every state row** in the planned stack (not only the
  changed ones);
- a hash of each **observation** an action was computed from;
- an HMAC of each **secret** resolved at plan time;
- rows and exports of **other stacks** it read.

At apply:

1. Any row changed since the plan: **stop before the first cloud call**,
   exit `4` ("stale plan: N rows changed since plan"). Plan again.
2. The resources about to change are re-observed (in bulk). One that
   changed outside since the plan is stopped (`changed since plan`), its
   dependents blocked, the rest proceeds (exit `6`).
3. A secret whose value changed stops the actions using it.

`bdz refresh` between plan and apply does not make a plan stale: it only
updates cached observations.

`bdz apply` without a file plans, shows the plan, asks for confirmation and
applies it in the same process.

## Unknowns and envelopes

Most values are known at plan time: autonames, ARNs and other identities are
derived from the configuration. What remains (an id the cloud assigns to a
resource created in this plan) is listed as **known only after apply**,
with where it goes:

```text
  + create          net/link  (fake:Named)
      reason: new resource
      name: "link-1"
      target: (known after apply: base.arn)
  1 value(s) known only after apply:
    base.arn → net/link.target
  export base_id: added = (known after apply: base.id)
```

If an unknown can force a replacement (it flows into a create-only
property), the plan shows the action as "may replace", so approval covers
it. At apply, when the value is known, the resource is diffed again:

| Result vs what was planned | Behaviour |
|---|---|
| smaller (fewer paths, nothing to do) | do the smaller thing, report it narrowed |
| equal | proceed |
| **larger** (a path not in the plan, a replace not planned) | stop this action (`exceeded`), block its dependents, finish the rest; plan again |

A `protect`ed resource that **might** be replaced is a plan error, not an
apply surprise.

## Actions

| Kind | Meaning |
|---|---|
| `create` | new object |
| `update` | in-place change, limited to the paths shown |
| `replace` | create the new object, then delete the old one, dependents updated in between; delete first when the program sets a fixed name (two objects cannot share it) or with `delete_before_replace` |
| `delete` | remove the object |
| `revert` | undo [drift](drift.md) |
| `record` | state only: the cloud already matches the program |
| `adopt` | take over an existing object ([ownership](ownership.md#adopting-existing-resources)) |
| `move` | an [alias](moves.md): rewrite the markers and move the row, no create or delete |
| `await_move` | source side of a move between stacks: no call, never a delete |
| `release` | `retain_on_delete`: remove the markers, keep the object; an object already deleted outside leaves a `vanished` tombstone |
| `resume` | finish the remaining steps of a partly applied resource |

A plan with `--target PREFIX` covers only those addresses (and leaves the
stack's exports untouched); `bdz destroy` (or `plan`/`apply --destroy`)
plans as if the program declared nothing, each delete with reason
`destroy`.

A resource with `retain_on_delete` whose parent is deleted (a child of the
parent's collection, removed from the program with it) would stay under
the parent and make its delete fail at every apply. The plan is refused,
`plan.retained_child`, naming both: keep the parent, or drop
`retain_on_delete` from the child for one apply.

## Exit codes

| Code | When |
|---|---|
| `2` | `bdz plan --detailed-exitcode` and the plan has changes |
| `3` | `--strict` and the plan has [strict findings](drift.md#--strict) |
| `4` | the plan is stale, or was already applied |
| `5` | another run holds the stack's lease (`--lock-timeout`, default 5 minutes) |
| `6` | apply finished with some actions failed, stopped or blocked |

All codes: [CLI reference](../reference/cli.md#exit-codes).

Specification: [08 Plan artifact and apply semantics](../reference/specs/08-plan.md).
