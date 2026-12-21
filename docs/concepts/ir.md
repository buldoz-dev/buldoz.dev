# The IR

The program's only output is the **IR** (intermediate representation): a
JSON document describing the stack's resources, the references between
them, its exports and what the program read from outside. No callbacks, no
unresolved placeholders, no secrets. The planner, `bdz show` and every
later step read the IR, never your program.

See it with `bdz synth`:

```console
$ bdz synth --out ir.json
IR written to ir.json
```

```json
{
  "ir_version": "0.1",
  "stack": "hello-dev",
  "backends": {
    "fake.default": {"kind": "fake", "config": {"account": "000000000001", "partition": "fake", "region": "eu-west-3"}}
  },
  "resources": [
    {
      "address": "net/link",
      "type": "fake:Named",
      "backend": "fake.default",
      "properties": {"Name": "link-1", "Target": {"$t": "ref", "address": "base", "path": ["Arn"]}},
      "origin": {"file": "main.py", "line": 9}
    }
  ],
  "outputs": {"base_id": {"$t": "ref", "address": "base", "path": ["Id"]}},
  "lock_hash": "sha256:…",
  "registries": {"fake": "sha256:…"}
}
```

(Abridged.) What to notice:

- **Addresses**, not URNs: `net/link` is the resource's stable name in its
  stack, built from the names you give and the components around them. An
  address has no type: two resources of different types cannot share one.
- **Properties use the registry's names** (CloudFormation's for AWS); the
  Python SDK maps them to and from `snake_case`.
- **References are values**: `{"$t": "ref", …}` points at another
  resource's attribute; the edges of the dependency graph are derived from
  them. Other tagged values: `interp` (a string built from references, what
  an f-string produces), `cel` (an expression the engine evaluates),
  `secret` (a reference to a secret, never its value), `autoname`.
- **Backends carry no credentials.** A backend is a provider instance with
  its configuration (partition, account, region); who runs it is decided
  per phase at run time, so the IR and the plan do not depend on it.
- **It is deterministic.** Resources are sorted by address, values are
  canonical JSON (RFC 8785), and the program runs with
  `PYTHONHASHSEED=0` under a guard (a PEP 578 audit hook) that refuses
  network access, subprocesses and file writes outside a temporary
  directory: outside data comes through the engine's APIs instead. The
  guard keeps synth deterministic and free of side effects; it is not a
  security boundary for untrusted programs. Two synths of the same program
  give the same **semantic hash**, so the same plan.

Why it matters to you:

- The program runs **once, before anything is deployed**, so values that
  only exist after apply (a new queue's URL) are references in the IR,
  resolved by the engine at apply time. `Output.apply` runs your function on
  values already known at plan time and traces it otherwise
  ([Python SDK](../guides/python-sdk.md#outputs)).
- Other front-ends produce the same IR
  ([TypeScript](../guides/typescript-sdk.md), in preview, runs under Deno);
  stacks in different languages can read each other.

Specification: [01 IR](../reference/specs/01-ir.md), and
[06 Synth RPC](../reference/specs/06-synth-rpc.md) for the sandbox.
