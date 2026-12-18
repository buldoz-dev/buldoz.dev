# Stack outputs and references

Split infrastructure into stacks (`net`, `app`), and let one read values
from another. Buldoz stores **no output values**: a stack's exports are
pointers, evaluated against the producer's current state when a consumer
reads them. Nothing can go stale, nothing sensitive is copied.

## Exports (producer)

```python title="net/main.py"
from buldoz import export
from buldoz.providers import aws

vpc = aws.ec2.Vpc("vpc", cidr_block="10.0.0.0/16")
export("vpc_id", vpc.vpc_id)
export("cidr", vpc.cidr_block)
```

- At apply, each export's **definition** (a reference to `vpc`'s
  attribute) is stored, never its value. `bdz output` evaluates them now:

    ```console
    $ bdz output
      base_id = tagged-00000001
      base_name = base-srtfzsy
    ```

- Export changes are changes: a plan whose only change is an export is not
  "No changes", and `--detailed-exitcode` exits `2`.
- Only a whole-stack apply writes exports; `--target` leaves them alone.
- Exports are the stack's interface: rename `vpc` (with an
  [alias](moves.md)) and consumers don't change.
- Exporting a sensitive literal is refused; export a `secret_ref(...)` or
  the resource attribute.

## References (consumer)

```python title="app/main.py"
from buldoz import StackReference
from buldoz.providers import aws

net = StackReference("net")
vpc_id = net.get_output("vpc_id")             # preferred: the stable interface
vpc = net.resource("vpc")                     # direct: couples to an address
aws.ec2.SecurityGroup("app", group_description="app", vpc_id=vpc_id)
```

- Both stacks must use the **same state store**. Two projects can share
  one: point their `[store] url` at the same SQLite file or S3 prefix.
- Values are read at synth from the store (no cloud call), with the
  `state_read` [credential phase](providers.md#credentials-per-phase).
- They are **plain values** in the program: usable in `if` and loops.
- `StackReference("org/project/net")` is accepted for Pulumi
  compatibility: the last segment is the stack.
- `get_output_details(name)` returns `.value`, or `.secret_value` for a
  sensitive export.

What was read is recorded in the IR (`stack_reads`), so an upstream change
changes this stack's plan; and the plan pins the producer rows it read, so
an upstream apply between this plan and its apply makes the plan
[stale](plans.md#stale-plans).

| At synth | Result |
|---|---|
| stack or export absent | error: apply the producer first |
| producer resource not finished (`creating`, `partial`) | error naming it |
| producer resource moved to another stack | follows the move, warns you to update the reference |

## Sensitive values

A sensitive export never reaches the consumer's program as a value. It
arrives as a handle (`buldoz-export:net/db_password`,
`buldoz:net/db#["Password"]`) resolved at the consumer's apply:

- a secret the producer was **given** (`secret_ref("ssm:/…")`) resolves to
  the same ref, fetched with the consumer's own credentials;
- a secret the producer's cloud **generated** is stored encrypted under the
  producer stack's key: the consumer needs the keys to decrypt it.

## Readers

Each consumer apply records which exports and resources it read (pointers
only). The producer's plan uses that to warn before breaking a consumer:

```console
$ bdz plan          # in net, after removing the export app reads
Stack net
  export base_id: removed (read by app)
  strict: reader_break: export base_id is read by other stacks
Plan: 0 resource changes, 1 export change.
$ bdz plan --strict
…
error: --strict: 1 strict finding(s): reader_break: export base_id is read by other stacks
$ bdz state readers
  app                      export:base_id  (run 01MA50XN7BJSWT0NAE4WAE8QG7, 2026-12-18T16:49:17Z)
```

The same holds for a delete, replace or move of a resource another stack
reads directly. `bdz state readers --prune` drops entries of stacks that no
longer exist.

## Across stores or tools

For a consumer in another store, or not Buldoz at all, publish the value in
the cloud, as an ordinary resource of the producer:

```python
aws.ssm.Parameter("export-vpc-id", name="/exports/net/vpc-id", type="String", value=vpc.vpc_id)
```

The consumer reads a SecureString parameter with
`secret_ref("ssm:/exports/net/db-password")`. A plain parameter can be read
with a [data source](lock-file.md#data-sources) today; a built-in
`get_parameter`-style lookup is planned.

Specification: [16 Values from other stacks](../reference/specs/16-remote-values.md).
