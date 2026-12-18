# Stacks and ownership

The cloud, not the state file, is the source of truth for **what exists and
who owns it**. Buldoz writes three ownership markers on every resource it
creates, as tags where the type supports them:

| Tag (AWS) | Value |
|---|---|
| `buldoz:managed-by` | the store id (random, created with the store) |
| `buldoz:stack` | the stack |
| `buldoz:address` | the resource's address in the stack |

A resource is **ours** only if all three match. The same stack name in
another installation (another store) is someone else's: Buldoz never
adopts or deletes it unless you say so.

What this gives you:

- **State can be rebuilt.** `bdz state rebuild` finds a stack's objects by
  their markers and recreates the rows ([State](state.md#rebuild)).
- **Crashes are recoverable.** An object created just before a crash is
  found by its markers (or the journaled identifier), never created twice
  ([Recover](state.md#journal-and-recover)).
- **Foreign tags are safe.** Buldoz removes only the tags it wrote itself
  (the markers and the tags your program set); tags added by other tools
  stay.
- **Ownership markers count against the type's tag budget** (50 on AWS):
  `validate` checks it before any call. Setting a `buldoz:` tag in your
  program is an error.

Markers are written by each provider's ownership codec: verbatim when the
cloud accepts the value, as a fixed-length digest otherwise (GCP labels,
for instance, later). Types without tags use other strategies the registry
declares per type: a natural key (the name is the identity), membership in
an exclusive collection owned by a tagged parent (security group rules), or
state only.

## Addresses and physical identities

- The **address** (`net/vpc`, `web/subnet:eu-west-3a`) is the logical,
  provider-independent name you control. Changing it recreates the resource
  unless you declare an [alias](moves.md).
- The **physical identity** (pid) is what the object is in the cloud:
  `aws/<partition>/<account>/<region>/<type>/<primary identifier>`. The
  account and region come from the backend configuration, which is why
  `aws:account` is required: identities are known at plan time.

## Adopting existing resources

To take over a resource created outside Buldoz, declare it with
`import_` (Pulumi's name):

```python
from buldoz import Adopt, ResourceOptions
from buldoz.providers import aws

legacy = aws.sqs.Queue(
    "legacy-orders",
    queue_name="legacy-orders",
    opts=ResourceOptions(import_="https://sqs.eu-west-3.amazonaws.com/123456789012/legacy-orders"),
)
```

The plan shows an `adopt` action; the apply writes the markers. Plain
`import_=<id>` fails if the object does not exist; `Adopt(id,
if_missing="create")` creates it then. Adopting an object that carries
another store's markers needs `Adopt(id, takeover=True)`. Adoption has no
CLI command: it is declared in the program and reviewed in a plan like any
change.

To stop managing a resource without deleting it, set
`retain_on_delete=True` and remove it from the program: the markers are
removed, the object stays. `bdz state forget <address>` drops only the row
(the markers stay, so a rebuild would find it again).

Specification: [03 State § Ownership markers](../reference/specs/03-state.md#ownership-markers),
[02 Registry § Ownership strategy](../reference/specs/02-registry.md#ownership-strategy).
