# Python SDK

The `buldoz` package follows Pulumi's Python API (`ResourceOptions`,
`ComponentResource`, `Config`, `export`, `StackReference`, `Output`), so
code and habits carry over. What differs is listed in
[Coming from Pulumi](from-pulumi.md).

```python
import buldoz
from buldoz import ComponentResource, Config, Output, ResourceOptions, StackReference, export
from buldoz.providers import aws
```

The program runs **once, at synth**, before anything is deployed, in a
sandbox without network or subprocesses. It only declares resources; the
engine does the rest.

## Resources

```python
queue = aws.sqs.Queue("jobs", visibility_timeout=60)
bucket = aws.s3.Bucket("uploads", tags={"team": "web"})
fn = aws.lambda_.Function(...)            # Python keywords get a trailing _
```

- One class per registry type, by service: `aws.sqs.Queue` is
  `aws:AWS::SQS::Queue`. All types: [AWS type reference](../reference/aws-types.md).
- `Type(name, args=None, opts=None, *, key=None, **properties)`, as in
  Pulumi: properties as keywords or an `args` dict.
- **Property names are CloudFormation's, in snake_case**
  (`message_retention_period`, `bucket_name`, `vpc_id`). Nested structures
  are dicts with snake_case keys (`redrive_policy={"dead_letter_target_arn":
  dlq.arn, "max_receive_count": 5}`).
- Unknown names, missing required properties and wrong literal types fail
  at the call, all at once, with a "did you mean".
- Attributes are `Output`s: `queue.arn`, `queue.queue_url`. `.id` is the
  primary identifier (bucket name, queue URL, `vpc-…`).

### Addresses

The first argument is the resource's **address** in the stack: its
identity for Buldoz. It does not include the type, so two resources of a
stack cannot share a name. `key=` adds a key: `aws.ec2.Subnet("private",
key="a", …)` is `private:a`. Components and groups add a prefix.

Changing an address recreates the resource, unless an
[alias](../concepts/moves.md) says where it came from.

### Autonaming

When the naming property (`queue_name`, `bucket_name`, `role_name`…) is
left out, Buldoz names the object from its address plus a deterministic
suffix:

```python
aws.s3.Bucket("uploads")        # bucket uploads-h6le5um
```

- The suffix is a hash of the store id, stack, address and a
  **generation**: the same in every plan, so the name is known at plan
  time (ARNs too).
- Each replacement increments the generation, so the replacement gets a
  new name and can be created before the old object is deleted.
- The registry knows each type's naming rules (charset, case, length, a
  `.fifo` ending): the prefix is adapted, never the suffix.

Set the name yourself when it matters (`queue_name="orders"`); a fixed
name means a replacement deletes first.

## Compound properties

A type like an S3 bucket carries compound settings: versioning, encryption
(single nested objects), lifecycle rules, CORS rules (lists). Give them as
nested constructor arguments, or through **generated methods** on the
resource — both produce the same single IR node, so the plan, the diff and
the state see one resource:

```python
site = aws.s3.Bucket("site", tags={"stage": stage})
site.set_versioning(status="Enabled")
site.add_lifecycle_rule(id="logs", status="Enabled", prefix="logs/", expiration_in_days=30)
site.add_lifecycle_rule(id="uploads", status="Enabled",
                        abort_incomplete_multipart_upload={"days_after_initiation": 2},
                        noncurrent_version_expiration={"noncurrent_days": 7})
site.add_cors_rule(allowed_methods=["GET", "HEAD"], allowed_origins=["https://example.com"], max_age=300)
```

- `set_<prop>(…)` fills a single nested object (`set_versioning`,
  `set_encryption`, `set_public_access_block`), **once**: a second call, or
  a call for a property the constructor was given, fails
  (`fe.already_set`).
- `add_<item>(…)` appends to a list (`add_lifecycle_rule`,
  `add_cors_rule`), any number of times, from anywhere in the program — a
  function or a component given the bucket can add its own rule. Items go
  after the ones the constructor gave, in call order.
- Values are checked at the call, like the same value given to the
  constructor; no chaining (a method never returns the resource).
- The return value is a **handle** on the property, not a resource: no
  address, no `id`, not accepted by `depends_on`. Its parts are read like
  outputs (`v = site.set_versioning(status="Enabled")`, then `v.status`).

The methods come from the registry (each type's reference lists its
properties); the names are the property's (`versioning`, `encryption`) or
the list item's singular (`lifecycle_rule`, `cors_rule`). Terraform's split
resources (`aws_s3_bucket_versioning`,
`aws_s3_bucket_lifecycle_configuration`…) map to method calls on the one
bucket.

Specification: [12 Front-end § A9](../reference/specs/12-frontend.md#a9-compound-properties).

## Options

```python
from buldoz import Alias, CustomTimeouts, ResourceOptions

opts = ResourceOptions(
    parent=self,                      # inside a component
    provider=paris,                   # an explicit provider
    depends_on=[role],                # extra ordering, beyond references
    protect=True,                     # refuse to delete or replace
    retain_on_delete=True,            # removed from the program: release, don't delete
    ignore_changes=["desired_count"],
    replace_on_changes=["fifo_queue"],
    replacement_trigger=image_digest, # replace when this value changes
    delete_before_replace=True,
    custom_timeouts=CustomTimeouts(create="30m", delete="1h"),
    aliases=["old-name", Alias(name="jobs", stack="legacy")],
    import_="legacy-bucket",          # adopt an existing object
    additional_secret_outputs=["queue_url"],
)
```

| Option | Effect |
|---|---|
| `parent`, `provider`, `providers` | address prefix; which provider instance |
| `depends_on` | ordering only; references already order |
| `protect` | a plan that deletes or might replace it fails |
| `retain_on_delete` | removing it from the program removes the ownership markers, keeps the object |
| `ignore_changes` | paths (snake_case, dotted) never compared or reverted ([drift](../concepts/drift.md#fields-someone-else-manages)) |
| `replace_on_changes`, `replacement_trigger` | force a replace on a property change, or when any value changes |
| `delete_before_replace` | delete the old object first |
| `custom_timeouts` | per-operation deadlines (Go-style durations) |
| `aliases` | previous addresses ([moves](../concepts/moves.md)) |
| `import_` | adopt an existing object: an identifier, or `Adopt(id, if_missing="create", takeover=True)` ([ownership](../concepts/ownership.md#adopting-existing-resources)) |
| `additional_secret_outputs` | mark attributes sensitive |

Buldoz-only extras are keywords on the resource, not options: `key=` and
`sinks=` ([secrets](../concepts/secrets.md#what-is-stored)).

## Components and groups

```python
class Network(ComponentResource):
    def __init__(self, name: str, cidr_block: str, opts: ResourceOptions | None = None):
        super().__init__("app:network:Network", name, None, opts)
        child = ResourceOptions(parent=self)
        self.vpc = aws.ec2.VPC("vpc", cidr_block=cidr_block, opts=child)    # address: net/vpc
        self.register_outputs({"vpc_id": self.vpc.id})

net = Network("net", "10.0.0.0/16")
```

A component adds one address segment (its name) to its children; it is
not a resource itself. `providers=` on a component applies to its children.

For a prefix without a class:

```python
with buldoz.group("net"):
    aws.ec2.VPC("vpc", cidr_block="10.0.0.0/16")          # address: net/vpc
```

## Config

```toml title="buldoz.toml"
[config]
stage = "dev"
memory_size = 256
"aws:region" = "eu-west-3"
"aws:account" = "123456789012"
api_token = { secret = "ssm:/demo/api-token" }

[env.prod]
config = { stage = "prod", memory_size = 1024 }
```

```python
config = Config()                       # the project's keys
stage = config.require("stage")
memory = config.get_int("memory_size", 128)
token = config.require_secret("api_token")   # a secret ref, never the value
region = Config("aws").require("region")     # another namespace
```

`get`, `require`, `get_int`, `require_int`, `get_float`, `get_bool`,
`get_object` and their `require_` forms; `get_secret` / `require_secret`
for secret refs. Values come from `[config]`, overlaid by `[env.<name>]`
(`bdz -e prod`), `BULDOZ_CONFIG_<KEY>` variables and `-c key=value`.

`buldoz.get_stack()` and `buldoz.get_project()` return the stack and
project names.

## Exports

```python
export("queue_url", queue.queue_url)
export("subnet_ids", [s.id for s in subnets])
```

Exports are stored as pointers and evaluated when read: `bdz output`, or
another stack's `StackReference` ([stack references](../concepts/stack-references.md)).
Names are snake_case.

## Outputs

An attribute of a resource is an `Output`: a value that may not be known
until apply (an id the cloud assigns). Most are known at plan: autonames,
ARNs built from them, config, values read from other stacks.

```python
url = f"https://{bucket.id}.s3.amazonaws.com/"            # f-strings work
arn = Output.concat("arn:aws:s3:::", bucket.id, "/*")
doc = Output.json_dumps({"Resource": queue.arn})
policy = queue.arn.apply(lambda arn: {                    # a function of the value
    "Version": "2012-10-17",
    "Statement": [{"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": arn}],
})
both = Output.all(queue.arn, dlq.arn).apply(lambda arns: list(arns))
```

| API | Does |
|---|---|
| f-strings, `str()`, `Output.concat`, `Output.format` | string building; the engine fills the values |
| `Output.json_dumps(obj)` | a JSON document holding outputs |
| `out.apply(fn)`, `Output.all(...).apply(fn)` | a function of the values (below) |
| `out["key"]`, `out.attr` | a path into the value |
| `cel(expr, **env)` | a lazy expression the engine evaluates at apply |
| `Output.secret(v)`, `nonsensitive(v)` | add or remove the sensitive mark |

`apply` runs **for real** when the value is known at plan, so the function
may inspect it. Otherwise it runs once on a placeholder: building strings
and documents works, inspecting the value (`split`, comparison, `len`)
raises `UnknownAtSynth` with two ways out: `cel()`, or applying once so the
value becomes known. Keep `apply` functions pure.

```python
from buldoz import cel

port = cel("p + 1", p=listener.port)          # evaluated by the engine, at apply if needed
```

`bool(out)`, `==`, `int(out)`, `len(out)` and iteration on an unknown value
raise `UnknownAtSynth`.

## Providers

The default provider of a namespace comes from config: `aws:region` and
`aws:account` (required), plus optional `aws:default_tags`. Declare more
for other regions or accounts:

```python
paris = aws.Provider("paris", region="eu-west-3", allowed_account_ids=["123456789012"],
                     default_tags={"tags": {"stage": "prod"}})
aws.s3.Bucket("logs", opts=ResourceOptions(provider=paris))
```

`allowed_account_ids` names exactly one account. Credential arguments
(`profile`, `access_key`, `assume_role`…) are refused: credentials live in
`buldoz.toml`, per [phase](../concepts/providers.md#credentials-per-phase).

## Values from outside

| API | |
|---|---|
| `StackReference("net").get_output("vpc_id")` | another stack's export, read live ([stack references](../concepts/stack-references.md)) |
| `buldoz.inventory(type, filter)` | existing unmanaged resources, lock-pinned ([lookups](../concepts/lock-file.md)) |
| `@buldoz.data_source` | your own code, run outside the sandbox, lock-pinned |
| `buldoz.secret_ref("ssm:/…")` | a secret, resolved at apply ([secrets](../concepts/secrets.md)) |
| `buldoz.lookup(...)`, `Resource.get(...)` | planned |

## Logging

```python
buldoz.log.info(f"stage {config.require('stage')}")   # also debug, warn, error
buldoz.log.warn("no alarm configured")
```

Every command that runs the program shows what it logged and printed, on
stderr, as `synth:` lines (`debug` only with `-v`):

```console
$ bdz plan
synth: stage dev
synth: warning: no alarm configured
Stack hello-dev
…
```

A program that raises fails the command with its own message, after what
it printed:

```console
$ bdz plan
error: Traceback (program frames only; BULDOZ_SYNTH_TRACEBACK=1 for all):
  File "main.py", line 15, in <module>
    raise ValueError("no subnet for stage dev")
ValueError: no subnet for stage dev
$ echo $?
1
```

A resource's attributes are not values yet when the program runs: log
config and literals, not `bucket.arn`.

## Editor support

```sh
bdz sdk stubs            # writes typings/ for the pinned registries
```

The stubs give completion and type checking (pyright, or mypy with
`MYPYPATH=typings`) for every type and property. Pyright reads `typings/`
by default.

## Unit tests

`buldoz.testing.synth` runs a program in-process, without engine, cloud or
sandbox, and returns its IR:

```python
from pathlib import Path

import buldoz_aws
from buldoz.testing import synth

BUNDLE = Path(buldoz_aws.__file__).parent / "bundle"


def test_queue_has_a_dead_letter_queue():
    ir = synth("main.py", config={"stage": "test", "aws:region": "eu-west-3", "aws:account": "123456789012"},
               registries={"aws": BUNDLE})
    queue = next(r for r in ir["resources"] if r["address"] == "jobs")
    assert queue["properties"]["RedrivePolicy"]["maxReceiveCount"] == 5
```

Lookups come from a lock file (`lock=`), other stacks' values from
`stacks=`, values known at plan from `known=`; autonames stay unresolved.

## Debugging synth

| | |
|---|---|
| `bdz synth` | print the IR (`--out FILE` to write it) |
| `BULDOZ_SYNTH_TRACEBACK=1` | full Python tracebacks, not only your program's frames |
| `BULDOZ_SYNTH_KEEP_TMP=1` | keep synth's temporary directory |
| `bdz -vv …` | the engine's own traceback on an engine error |

Specification: [12 Front-end](../reference/specs/12-frontend.md).
