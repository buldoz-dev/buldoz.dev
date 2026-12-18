# Continuous reconciliation (preview)

!!! warning "Preview"
    The reconciler is being built (milestone M6). What exists today
    (M6.1): enrollment, one iteration at a time from the CLI, a local
    queue and scheduler, status records. Policy (holds, gates, approvals)
    comes with M6.2, and the managed runtime (AWS queue, scheduler and
    workers) with M6.6. Specification:
    [17 Reconciler](../reference/specs/17-reconciler.md).

The reconciler keeps a stack converged on a git branch: each **iteration**
fetches the branch's head, and runs the program at that revision through
recover, synth, plan and apply, as `bdz apply` does. Nothing is applied
that a plan did not show.

## Enroll a stack

A stack is reconciled from a git repository holding its project
(`buldoz.toml`, the program and the committed `buldoz.lock`). Enrollment
is recorded in the store:

```console
$ bdz reconcile enroll -s hello-dev --source ~/infra
Enrolled hello-dev: /home/you/infra main . (lock repo)
$ bdz reconcile status
  hello-dev                enrolled, no iteration yet
```

- `--source`: a repository URL or a local path; `--ref` (default `main`)
  and `--path` (the directory of `buldoz.toml`, default the root).
- `--lock repo`: the committed `buldoz.lock`, read strictly; a lookup it
  does not answer ends the iteration in `Error`.
- The store is the one of the project around you (`--store` to name
  another). The program, its configuration and its stack come from the
  enrolled revision only, never from your working copy or `BULDOZ_*`
  variables.

## Run an iteration

```console
$ bdz reconcile -s hello-dev --once
  done      create base (5 ms)
  done      create net/link (18 ms)
Exports written: base_id (added), base_name (added).
Apply finished.
Reconciled hello-dev at fd8c91ae9987 (run 01MA56J81ACX3BCWRR9ZA8REXE): finished
$ bdz reconcile status
  hello-dev                Synced      Unknown   desired fd8c91ae9987 applied fd8c91ae9987 last finished (manual, 2026-12-18T18:27:55Z)
```

After a new commit, `--dry-run` goes as far as the plan and writes
nothing:

```console
$ bdz reconcile -s hello-dev --once --dry-run
Stack hello-dev
  ~ update          base  (fake:Tagged)
      reason: config change
      size: 1 → 2
Plan: 1 update.
Plan hash: sha256:88ce26bc44672d4fd399f6582f6d5ffc9963b7219fd74aa3ef4c4d333f232c29
Dry run of hello-dev at 3ff8e8029d18: holds none, gate no policy before M6.2. Nothing written.
```

The status shows the revision wanted (`desired`) and the one last applied,
the outcome of the last iteration and its trigger; `health` stays
`Unknown` until M6.5. `--json` gives the whole record.

## Triggers and the queue

An iteration's trigger is `--trigger` (default `{"kind": "manual"}`). With
a queue, iterations are coalesced per stack and a periodic `resync` is
scheduled after each one:

```sh
bdz reconcile -s hello-dev --once --trigger '{"kind": "source"}' --queue sqlite:.buldoz/queue.db
bdz reconcile --once --trigger-from-queue --queue sqlite:.buldoz/queue.db   # a worker: one batch, then exit
```

The SQLite queue is shared by the workers of one machine. `--once` is
required: a long-running reconciler is the managed runtime, still to come.

## Policy in `buldoz.toml`

The rest of the policy lives with the program, under `[reconcile]`, and is
read at the reconciled revision:

```toml
[reconcile]
resync = "PT1H"          # periodic iteration
full_resync = "PT24H"    # periodic iteration with a full refresh
```

A setting the reconciler cannot enforce yet stops the iteration before it
plans, rather than being ignored:

```console
$ bdz reconcile -s hello-dev --once
error: hello-dev: policy prune = false needs holds and gates (M6.2): nothing is applied until then
$ bdz reconcile status
  hello-dev                Error       Unknown   desired 7285afb37661 applied 3ff8e8029d18 last error (manual, 2026-12-18T18:27:57Z)
                           policy prune = false needs holds and gates (M6.2): nothing is applied until then
```

| Planned | Milestone |
|---|---|
| `prune = false`, `self_heal = false`, `sync = "manual"`: hold deletes, drift reverts, or every plan; a CEL `gate`; `bdz approve` / `bdz reject` of stored plans | M6.2 |
| iterations longer than one invocation (yield and continue) | M6.3 |
| fan-out: a stack's consumers iterate after it changes an export | M6.4 |
| health, failure budget and suspension, `lock = managed` | M6.5 |
| the managed runtime on AWS (SQS, EventBridge, Lambda or Fargate workers, webhooks) | M6.6 |

`bdz reconcile unenroll -s hello-dev` stops reconciling a stack; its
resources and state are untouched.
