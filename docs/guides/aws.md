# AWS provider

`buldoz/aws` is Buldoz's native AWS provider, built on botocore. It serves
every CloudFormation type that Cloud Control can provision, with
CloudFormation's property names:

```python
from buldoz.providers import aws

aws.sqs.Queue("jobs", visibility_timeout=60)            # native
aws.ecs.Cluster("main", cluster_name="main")            # Cloud Control
```

Setup: [Deploy to AWS](../getting-started/aws.md). Every type and served
property: [AWS type reference](../reference/aws-types.md).

## Two tiers

| | Native (18 types) | Cloud Control (about 1,680 types) |
|---|---|---|
| Calls | the service APIs directly (SQS, S3, IAM, EC2, Lambda…), from one declarative mapping per type | the [Cloud Control API](https://docs.aws.amazon.com/cloudcontrolapi/latest/userguide/what-is-cloudcontrolapi.html) |
| Properties | the ones the mapping serves (listed per type); others fail at synth with the type's notes | every property of the CloudFormation schema |
| Speed | direct calls (an SQS create: about 20 ms on the local emulator) | Cloud Control's asynchronous requests, polled |
| Curated | yes: normalizers, ownership, read-only attributes checked on real AWS | generated from the schema, plus defaults |

You don't choose: a type with a native mapping uses it, every other one
goes through Cloud Control. Native types:

`budgets.Budget`, `codebuild.Project`, `ec2.SecurityGroup`,
`ec2.SecurityGroupIngress`, `ec2.Subnet`, `ec2.VPC`, `iam.ManagedPolicy`,
`iam.Role`, `kms.Key`, `lambda_.EventSourceMapping`, `lambda_.Function`,
`lambda_.Permission`, `logs.LogGroup`, `s3.Bucket`, `sns.Topic`,
`sqs.Queue`, `scheduler.Schedule`, `secretsmanager.Secret`.

### Properties a native mapping does not serve yet

A native mapping serves a subset of the type's properties, chosen and
tested one by one. Setting another one fails at synth, naming what is
served, and the type's notes list what is not:

```text
error: main.py:3: aws:AWS::Lambda::Function has no property 'layers'
    aws.lambda_.Function("fn", runtime="python3.12", handler="i.h", role="arn:aws:iam::000000000000:role/r", code={"zip_file": "x"}, layers=["a"])
  properties: architectures, code, description, environment, function_name, handler, memory_size, reserved_concurrent_executions, role, runtime, tags, timeout, vpc_config
  type notes: Native mapping (docs/plan/m2-lambda.md): … Not served by the native mapping: accelerator_config, capacity_provider_config, code_signing_config_arn, dead_letter_config, durable_config, ephemeral_storage, file_system_configs, function_scaling_config, image_config, kms_key_arn, layers, logging_config, package_type, publish_to_latest_published, recursive_loop, runtime_config, runtime_management_config, snap_start, tenancy_config, tracing_config.
```

Lambda `vpc_config`, IAM Role `managed_policy_arns` and `policies`
(inline), and an S3 bucket's `versioning_configuration`,
`lifecycle_configuration` and `cors_configuration` are served — the last
three also through the generated
[compound-property methods](python-sdk.md#compound-properties)
(`bucket.set_versioning(…)`, `bucket.add_lifecycle_rule(…)`,
`bucket.add_cors_rule(…)`). Left out by design: a security group's inline
`security_group_ingress` / `security_group_egress` (rules are
`ec2.SecurityGroupIngress` resources) and a secret's `secret_string` (the
value never enters the IR, plan or state).

### Names from Pulumi and Terraform

A Pulumi-classic or Terraform property name is recognized and points to
Buldoz's:

```text
error: main.py:3: aws:AWS::SQS::Queue has no property 'message_retention_seconds'; did you mean 'message_retention_period'? (Pulumi-classic name)
```

The registry also carries CloudFormation's descriptions, of types and
properties; `bdz sdk stubs` puts each type's in its class docstring.

### Types left out

110 CloudFormation types are not served: no create handler (not
provisionable), no read handler (Cloud Control cannot read them back, such
as `AWS::SQS::QueuePolicy`: use `sqs.QueueInlinePolicy`), or a nested
primary identifier. The [type reference](../reference/aws-types.md) lists
them.

## Ownership on AWS

Taggable types carry the three `buldoz:` [ownership tags](../concepts/ownership.md).
Types without tags are owned by their **name** when you set it (a natural
key: an object of that name made by hand is adopted) or tracked in state
only. Security group rules are owned through their group (an exclusive
collection: a rule added by hand is drift).

To list owned objects quickly, the provider asks the Resource Groups
Tagging API which types hold any of the stack's objects, for the types
whose index has been verified on real AWS (`bdz state rebuild
--no-owner-index` skips it). IAM is not indexed by AWS and is always
listed.

## Credentials and identity

The provider uses botocore's credential chain unless `buldoz.toml` gives it
credentials per phase ([providers](../concepts/providers.md#credentials-per-phase)).
It receives your `AWS_*` variables:

```sh
export AWS_PROFILE=dev           # SSO, profile, env keys, instance role: botocore's usual chain
bdz whoami                       # the principal per phase, checked against aws:account
```

`aws:account` is required, and every phase's identity must belong to it,
else the run stops before any call. The provider never accepts credentials
as `aws.Provider(...)` arguments.

The provider also answers `bdz permissions`: the IAM actions a stack or a
plan needs, derived from the native mappings and AWS's own service
authorization reference, rendered as IAM policies and checked with
`SimulatePrincipalPolicy` ([permissions](permissions.md)).

## Several regions or accounts

```python
paris = aws.Provider("paris", region="eu-west-3", allowed_account_ids=["123456789012"])
virginia = aws.Provider("virginia", region="us-east-1", allowed_account_ids=["123456789012"])
aws.s3.Bucket("logs", opts=ResourceOptions(provider=paris))
```

Each is a provider instance (`aws.paris`, `aws.virginia`) with its own
credentials section. Moving a resource to another region or account is a
replacement, never a move.

## Local emulator

The provider is tested against Floci (`docker.io/floci/floci`), an AWS
emulator:

```sh
podman run -d --name buldoz-floci -p 127.0.0.1:19566:4566 docker.io/floci/floci:2.6.0
export AWS_ENDPOINT_URL=http://127.0.0.1:19566 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test
```

with `"aws:account" = "000000000000"`. With `AWS_ENDPOINT_URL` set, the tag
index is off by default (`BULDOZ_AWS_OWNED_TYPES=off`): an emulator's index
covers what it implements, not what AWS does.

## How it is tested

- The provider's suite runs on Floci: the provider contract kit, the
  engine lifecycle per type (create, update, drift, delete, rebuild), crash
  recovery, credentials, secrets, Cloud Control, and fault injection
  through an HTTP proxy (throttling, timeouts, lost answers). A pull
  request runs it in full for the types it touches (plus a sentinel set
  when shared code changes); a weekly job runs every type in full.
- A nightly job runs the suite on **real AWS**, in a dedicated account,
  and cleans up by ownership tags. The infrastructure that runs it is
  itself a Buldoz stack, applied every night by a CI job
  ([buldoz-testinfra](https://github.com/buldoz-dev/buldoz-testinfra)).
- The registry's upstream inputs (the CloudFormation schema archive, AWS's
  service authorization reference) are pinned by digest; a weekly job
  fetches the current ones and reports what changed.
