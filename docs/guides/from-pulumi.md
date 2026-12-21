# Coming from Pulumi

The Python API is Pulumi's: `ResourceOptions`, `ComponentResource`,
`Config`, `export`, `StackReference`, `Output.apply/all/concat/format/json_dumps`.
What differs, most common mistake first.

## Imports and property names

```python
import buldoz
from buldoz import ComponentResource, Config, Output, ResourceOptions, StackReference, export
from buldoz.providers import aws          # not `import pulumi_aws as aws`

bucket = aws.s3.Bucket("uploads")
fn = aws.lambda_.Function(...)            # `lambda` is a keyword: `lambda_`
```

**Property names are CloudFormation's, in snake_case** (as in
`pulumi_aws_native` and CDK L1), not `pulumi_aws`'s Terraform-shaped ones:

| `pulumi_aws` | Buldoz |
|---|---|
| `sqs.Queue(name=, message_retention_seconds=, visibility_timeout_seconds=)` | `queue_name=`, `message_retention_period=`, `visibility_timeout=` |
| `queue.url` | `queue.queue_url` (or `queue.id`) |
| `s3.BucketV2(bucket=)` | `s3.Bucket(bucket_name=)` |
| `ec2.SecurityGroup(description=, ingress=[...])` | `group_description=`; rules are `ec2.SecurityGroupIngress` resources (`group_id=sg.id`, `ip_protocol=`, `cidr_ip=`) |
| `iam.Role(assume_role_policy=json.dumps(doc), managed_policy_arns=[...], inline_policies=[...])` | `assume_role_policy_document=doc` (a dict), `managed_policy_arns=[...]`, `policies=[{"policy_name": ..., "policy_document": ...}]` |
| `lambda_.Function(code=pulumi.FileArchive(...))` | `code={"zip_file": source}` (inline source); `vpc_config={"subnet_ids": [...], "security_group_ids": [...]}` |
| `s3.BucketVersioningV2`, `BucketLifecycleConfigurationV2`, `BucketCorsConfigurationV2` (split resources) | one bucket: `versioning_configuration=` as an argument, or `bucket.set_versioning(…)`, `bucket.add_lifecycle_rule(…)`, `bucket.add_cors_rule(…)` ([compound properties](python-sdk.md#compound-properties)) |
| `fn.name`, `role.name` | `fn.function_name`, `role.role_name` |
| `ec2.Vpc` | `ec2.VPC` (`Vpc` works too) |

Wrong names fail at synth, all at once, each with a "did you mean"; a
Pulumi-classic or Terraform name gets the exact one (`did you mean
'message_retention_period'? (Pulumi-classic name)`). Run `bdz sdk stubs`
and a type checker to see them in your editor.

- `resource.id` is the primary identifier (bucket name, queue URL,
  `vpc-…`), as in Pulumi; other attributes are snake_case `Output`s.
- Export names are snake_case.
- Not in Buldoz, each raising with the Buldoz way: `FileArchive`,
  `AssetArchive`, `FileAsset`, `StringAsset`, `CustomResource`,
  `ProviderResource`, `InvokeOptions`, `export_secret`, dynamic providers,
  the Automation API, `transformations` / `transforms`, `deleted_with`,
  `version=`.

## Names and addresses

- The first argument is the resource's **address** in the stack, and does
  not include the type (a Pulumi URN does): a role and a function cannot
  both be `"worker"`.
- Inside a component, children's addresses get the component's name as a
  prefix (`net/vpc`): no need for `f"{name}-vpc"`.
- Physical names are autonamed **deterministically**
  (`uploads-h6le5um`) and known at plan, not random and stored.

## Values

- The program runs once, at **synth**, before anything is deployed.
  `apply` runs on values known at plan (autonames, config, stack reads);
  otherwise it is traced. Keep `apply` functions pure.
- **f-strings work with `Output`s** (`f"arn:{queue.arn}"`), unlike
  Pulumi. `bool(out)`, `==`, `int(out)`, `len(out)` on an unknown value
  raise `UnknownAtSynth`.
- Structured properties take the structure (`redrive_policy={...}`);
  `json.dumps(...)` / `Output.json_dumps(...)` of it is accepted too.

## Config, secrets, stacks

- Config lives in `buldoz.toml` (`[config]`, overlays in `[env.<name>]`
  selected with `bdz -e <name>`), not `Pulumi.<stack>.yaml`. No `config
  set`: edit the file. `-c key=value` holds for one command.
- `aws:region` and **`aws:account`** (required) configure the default
  provider. Credentials are never provider arguments: they live in
  `buldoz.toml`, per phase.
- Secrets are references: `api_token = { secret = "ssm:/path" }` in
  `buldoz.toml`, then `Config().require_secret("api_token")`.
- `StackReference("network-dev")` reads another stack's exports **live**
  from the same store (Pulumi's `org/project/stack` is accepted).
- Stack outputs are pointers, read live, never stored values.
- `buldoz.log.info(...)` instead of `pulumi.log.info`.

## CLI

| Pulumi | Buldoz |
|---|---|
| `pulumi preview` | `bdz plan` (writes a plan file; `bdz apply <file>` applies exactly that) |
| `pulumi up` | `bdz apply` (plan, confirm, apply; `--yes` skips the question) |
| `pulumi destroy` | `bdz destroy` (`bdz apply --destroy` works too) |
| `pulumi stack output` | `bdz output` |
| `pulumi refresh` | `bdz refresh` (plans observe anyway) |
| `pulumi stack init` | none: the stack is named in `buldoz.toml` (`stack = "app-{stage}"`) |
| `pulumi import` | `ResourceOptions(import_=...)` in the program, reviewed in a plan |
| `pulumi state delete` | `bdz state forget` |

A program with a Lambda function (inline code is write-only) or a secret
needs [store keys](../concepts/secrets.md#keys) for its plan files. On a
new local store, the first `bdz plan` creates them, with
`BULDOZ_PASSPHRASE` or a passphrase typed twice; elsewhere,
`BULDOZ_PASSPHRASE=… bdz state init --kek passphrase`.

Source: [pulumi-differences.md](https://github.com/buldoz-dev/buldoz-python/blob/main/docs/pulumi-differences.md)
in buldoz-python, and [12 Front-end § B9](../reference/specs/12-frontend.md#b9-differences-from-pulumi).
