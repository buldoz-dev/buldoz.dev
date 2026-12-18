# First stack, without a cloud

The engine ships a **fake cloud**: a small daemon that behaves like a cloud
API (objects, tags, errors, lists), and a **fake provider** that speaks to it.
The engine's own test suite runs against them. Here they let you try the
whole workflow, drift and state loss included, with no account and no
credentials.

You need the [engine installed](install.md). Everything below was run as
written; only hashes, ids and paths differ on your machine.

## 1. Start the fake cloud

```sh
export ENGINE=~/buldoz-src/buldoz          # your engine checkout
source $ENGINE/.venv/bin/activate
python -m buldoz_fake.daemon --socket /tmp/fake-cloud.sock \
    --registry $ENGINE/docs/specs/m0/fake-registry &
```

The registry (`fake-registry`) describes the fake cloud's resource types,
the way the AWS registry describes AWS's.

## 2. Create a project

```console
$ mkdir hello && cd hello
$ bdz init
Initialized hello in /home/you/hello (buldoz.toml, main.py, .gitignore)
```

`bdz init` writes a starting `buldoz.toml` (its AWS lines commented out), a
`main.py` and a `.gitignore` entry. Point the configuration at the fake
cloud:

```sh
cat > buldoz.toml <<EOF
[project]
name = "hello"
entry = "main.py"
stack = "hello-{stage}"

[config]
stage = "dev"
"fake:account" = "000000000001"
"fake:region" = "eu-west-3"

[store]
url = "sqlite:.buldoz/state.db"

[registries]
fake = { path = "$ENGINE/docs/specs/m0/fake-registry" }

[providers]
fake = { command = ["python", "-m", "buldoz_fake.provider"], env = { BULDOZ_FAKE_SOCKET = "/tmp/fake-cloud.sock", BULDOZ_FAKE_REGISTRY = "$ENGINE/docs/specs/m0/fake-registry" } }
EOF
```

- `stack = "hello-{stage}"`: the stack name, templated with config values:
  `hello-dev` here.
- `"fake:account"` and `"fake:region"` configure the default `fake`
  provider, like `"aws:account"` and `"aws:region"` for AWS.
- The state goes to a local SQLite file under `.buldoz/` (git-ignored by
  `bdz init`).

Now the program, `main.py`:

```python title="main.py"
import buldoz
from buldoz import Config, export
from buldoz.providers import fake

config = Config()

base = fake.Tagged("base", size=config.get_int("size", 1), tags={"stage": config.require("stage")})
with buldoz.group("net"):
    fake.Named("link", name="link-1", target=base.arn)

export("base_id", base.id)
export("base_name", base.name)
```

- The first argument is the resource's **address** in the stack: `base`,
  and `net/link` (the `group` adds a prefix).
- `base` sets no `name`: Buldoz **autonames** it from the address with a
  deterministic suffix, known at plan time.
- `target=base.arn` is a reference: `link` depends on `base`.
- `export` publishes values other stacks (and `bdz output`) can read.

## 3. Plan and apply

```console
$ bdz plan
Stack hello-dev
  + create          base  (fake:Tagged)
      reason: new resource
      name: "base-22itrm3"
      size: 1
      tags.stage: "dev"
  + create          net/link  (fake:Named)
      reason: new resource
      name: "link-1"
      target: (known after apply: base.arn)
  1 value(s) known only after apply:
    base.arn → net/link.target
  export base_id: added = (known after apply: base.id)
  export base_name: added = base-22itrm3
Plan: 2 create, 2 export changes.
Plan hash: sha256:27f7a9b156e743ecfd3442e22dea273c0092efc54090738ea63a145084db9b4c
Plan file: /home/you/hello/.buldoz/plans/hello-dev.27f7a9b156e7.bdz-plan
```

`bdz plan` runs your program, observes the cloud and computes the changes.
It writes nothing to the state; it writes a **plan file**, which
`bdz apply <file>` would apply exactly.

- A create lists the inputs it sends, spelled as in the program
  (`tags.stage`). The ownership tags Buldoz adds are not shown, secrets show
  as `(sensitive)`, and a long list is folded after 12 lines (`bdz plan -v`
  shows all).
- `base-22itrm3` is the autoname, already known. The ARN is not: it is
  named, with where it goes (`base.arn → net/link.target`).
- Exports show their value when the plan knows it.

Here, plan and apply in one go:

```console
$ bdz apply --yes
Stack hello-dev
  + create          base  (fake:Tagged)
  …
Plan: 2 create, 2 export changes.
Plan hash: sha256:9f4134b2d60a4d160855474ac3c6ca0c11242b014638d32f650e781e0ea064e6
  done      create base (44 ms)
  done      create net/link (8 ms)
Exports written: base_id (added), base_name (added).
Outputs:
  base_id = tagged-00000001
  base_name = base-22itrm3
Apply finished.
```

Without `--yes`, `bdz apply` shows the plan and asks you to type `yes`. Each
action prints one line as it ends, with its duration; the apply ends with
the stack's outputs.

```console
$ bdz plan
Stack hello-dev
No changes.
…
$ bdz output
  base_id = tagged-00000001
  base_name = base-22itrm3
$ bdz state list
  base                                     live      fake:Tagged  fake/fake/000000000001/eu-west-3/fake:Tagged/{"Id":"tagged-00000001"}
  net/link                                 live      fake:Named  fake/fake/000000000001/-/fake:Named/{"Name":"link-1"}
```
`bdz show base` prints the resource's
state: what Buldoz applied, what it observed, and where in the program it
was declared.

## 4. Change something

Config values can be overridden for one command with `-c`:

```console
$ bdz plan -c size=3
Stack hello-dev
  ~ update          base  (fake:Tagged)
      reason: config change
      size: 1 → 3
Plan: 1 update.
…
```

`-c` holds for that command only. To keep the change, put it in
`buldoz.toml`, under `[config]`: `size = 3`. Then:

```console
$ bdz apply --yes
…
  done      update base (5 ms)
Outputs:
  base_id = tagged-00000001
  base_name = base-22itrm3
Apply finished.
$ bdz plan --detailed-exitcode
Stack hello-dev
No changes.
…
```

`--detailed-exitcode` makes `plan` exit `2` when there are changes: handy
in scripts.

## 5. Drift

Change the object behind Buldoz's back, as someone with console access
would. The fake cloud has a control API for that:

```sh
python - <<'EOF'
from buldoz_fake.client import FakeCloudClient

with FakeCloudClient("/tmp/fake-cloud.sock") as cloud:
    [obj] = cloud.control("objects", type="fake:Tagged")
    cloud.control("mutate", pid=obj["pid"], patch={"Size": 7})
EOF
```

```console
$ bdz plan
Stack hello-dev
  ~ revert          base  (fake:Tagged)
      reason: drift
      size: 3 → 3 (observed 7) [drift]
  strict: drift: base drifted
Plan: 1 revert.
…
```

The program says 3, Buldoz last applied 3, the cloud says 7: that is
**drift**, and the default is to revert it. In CI you may prefer to stop
instead:

```console
$ bdz plan --strict
…
error: --strict: 1 strict finding(s): drift: base drifted
$ echo $?
3
```

`bdz apply --yes` reverts it (`done      revert base (6 ms)`). A change made outside
to a field Buldoz never set would not be touched: see
[Three-way diff and drift](../concepts/drift.md).

## 6. Lose the state, rebuild it

Every object Buldoz owns carries three ownership tags:

```console
$ python - <<'EOF'
from buldoz_fake.client import FakeCloudClient

with FakeCloudClient("/tmp/fake-cloud.sock") as cloud:
    [obj] = cloud.control("objects", type="fake:Tagged")
    for tag in obj["properties"]["Tags"]:
        print(tag["Key"], "=", tag["Value"])
EOF
buldoz:address = base
buldoz:managed-by = ybm3cjuzeohdackgoznsldtbo4
buldoz:stack = hello-dev
stage = dev
```

`buldoz:managed-by` is the **store id**. Delete the state, create an empty
store with the same id, and rebuild:

```console
$ rm -rf .buldoz
$ bdz state init --store-id ybm3cjuzeohdackgoznsldtbo4
Store initialized: sqlite:/home/you/hello/.buldoz/state.db (store id ybm3cjuzeohdackgoznsldtbo4)
$ bdz state rebuild
Rebuild rebuilt: 2 row(s) written, 0 kept, 0 conflict(s), 0 vanished
Exports not restored by rebuild: base_id (added), base_name (added). The next `bdz apply` writes them (`bdz plan` lists them as export changes).
$ bdz plan
Stack hello-dev
  export base_id: added = tagged-00000001
  export base_name: added = base-22itrm3
Plan: 0 resource changes, 2 export changes.
…
```

Both resources are back, nothing to recreate. Exports are never restored by
a rebuild (they are written by a reviewed apply); `bdz apply --yes` writes
them again.

## 7. Clean up

```console
$ bdz destroy --yes
Stack hello-dev
  - delete          base  (fake:Tagged)
      reason: destroy
  - delete          net/link  (fake:Named)
      reason: destroy
  export base_id: removed
  export base_name: removed
Plan: 2 delete, 2 export changes.
Plan hash: sha256:c5b1761061872126d54d5b72dfb5fbfed472a7c4dfd162e0061a1d392f070240
  done      delete net/link (4 ms)
  done      delete base (19 ms)
Exports written: base_id (removed), base_name (removed).
Apply finished.
$ kill %1        # the fake cloud
```

`bdz destroy` plans the deletion of every resource of the stack (`--target`
narrows it) and asks before applying, like `bdz apply --destroy`, which
still exists. If the program no longer runs, an interactive `bdz destroy`
says why and offers to destroy from the stack's state instead;
`--from-state` does that directly, and is required with `--yes`.

Next: [deploy the same way to AWS](aws.md).
