# Three-way diff and drift

Buldoz compares three values for every property path:

- **D**, desired: what the program declares now;
- **A**, applied: what Buldoz last sent (kept in the state);
- **O**, observed: what the cloud reports.

| D vs A | A vs O | D vs O | Meaning | Action |
|---|---|---|---|---|
| = | = | | in sync | none |
| ≠ | = | | config change | `update` |
| = | ≠ | | **drift** | `revert` (default), fail with `--strict` |
| ≠ | ≠ | = | converged outside | `record` (state only, no call) |
| ≠ | ≠ | ≠ | change and drift | `update`, drift reported |
| absent | absent | present | owned by others | ignored |

The last row is the important one. A two-way tool (desired vs observed)
cannot tell a field it set from a field someone else set, so "revert drift"
would also wipe what other tools, controllers or people added. Buldoz only
ever reverts paths it applied itself: a tag added by a cost tool, a field a
controller fills in, a default the cloud chose are left alone.

## Revert by default

Since only Buldoz's own fields can be reverted, reverting is the default:

```console
$ bdz plan
Stack hello-dev
  ~ revert          base  (fake:Tagged)
      reason: drift
      size: 3 → 3 (observed 7) [drift]
  strict: drift: base drifted
Plan: 1 revert.
```

Drift is shown before config changes, with the applied value, the observed
value and what will be sent. Each run's summary, kept in the state store,
counts reverts separately from config changes.

What counts as drift:

| Situation | Default | `--strict` |
|---|---|---|
| A field Buldoz set was changed outside | `revert` | fail |
| Same, and the program changed it too | `update` (the program wins), drift reported | fail |
| An owned object was deleted outside | `create`, reason `deleted outside` | fail |
| An extra child in an exclusive collection (a security group rule added by hand) | `delete` | fail |
| An ownership marker or an owned tag removed or changed | `revert` | fail |
| The cloud now matches the program (someone applied the change by hand) | `record`, no call | not drift |
| A path in `ignore_changes`, a write-only path, a secret | never compared | not drift |
| After a [rebuild](state.md#rebuild) (applied values unknown) | `update`, shown as `unverified` | not drift |

## `--strict`

`--strict` computes the same plan, then **fails with exit code 3** if it
has any strict finding: drift, a change that breaks another stack's reads
([stack references](stack-references.md#readers)), or a resource blocked by
an unfinished operation. `bdz plan --strict` writes no plan file; `bdz apply
--strict` makes no cloud call.

```console
$ bdz plan --strict
…
error: --strict: 1 strict finding(s): drift: base drifted
$ echo $?
3
```

Typical uses: a CI gate on the main branch, or a scheduled drift check
(`bdz plan --strict` in a cron job, alert on exit 3).

## Fields someone else manages

When another system legitimately writes a field the program also sets (a
deployment pipeline updating Lambda code, an autoscaler changing a desired
count), tell Buldoz to stop comparing it:

```python
from buldoz import ResourceOptions

service = aws.ecs.Service(
    "web",
    cluster=cluster.arn,          # cluster: an aws.ecs.Cluster
    desired_count=2,
    opts=ResourceOptions(ignore_changes=["desired_count"]),
)
```

`ignore_changes` takes property names as you write them in the program.
There is no per-resource "report but don't revert" policy.

## Freshness

A plan does not read every resource one by one. With the default
`--refresh auto`:

- types that can be **listed by owner tag** are always observed, with one
  paged list call per type, account and region, run in parallel. A stack of
  500 queues costs a handful of calls, not 500;
- other types are read per resource, only when their cached observation is
  older than `max_age` (10 minutes by default).

| `--refresh` | Behaviour |
|---|---|
| `auto` (default) | as above |
| `full` | read every resource, ignore the cache |
| `none` | cache only; the plan is marked `refresh: none`. Refused with `--strict` (drift cannot be asserted from a cache) |

`max_age` is set in `buldoz.toml`, globally or per type:

```toml
[refresh]
max_age = "PT10M"

[refresh.types."aws:AWS::IAM::Role"]
max_age = "PT1H"
```

Other rules:

- `bdz apply` always re-reads the resources it is about to change, whatever
  the mode, and stops on anything that changed since the plan
  ([stale plans](plans.md#stale-plans)).
- `bdz refresh` reads every resource of the stack and stores the
  observations. It does not invalidate plans already approved.
- A failed update clears its resource's cache entry: the next plan reads
  it.
- The plan records, for each observation it used, when it was made and how
  (bulk list, read, cache), so a reviewer can see how fresh the data was.

Specification: [09 Drift policy and freshness](../reference/specs/09-drift.md),
[03 State § Three-way diff](../reference/specs/03-state.md#three-way-diff).
