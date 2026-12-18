# Deploy to AWS

The workflow of the [first stack](first-stack.md), with the native AWS
provider. You need the engine
[installed with the AWS provider](install.md#with-the-aws-provider) and,
either an AWS account and credentials, or Floci, the local AWS emulator the
provider is tested with.

## The project

```toml title="buldoz.toml"
[project]
name = "minimal"
entry = "main.py"
stack = "minimal-{stage}"

[config]
stage = "dev"
"aws:region" = "eu-west-3"
"aws:account" = "123456789012"   # your account id (Floci: 000000000000)

[store]
url = "sqlite:.buldoz/state.db"

[registries]
aws = "2026.12"

[providers]
aws = { source = "buldoz/aws" }
```

- `"aws:region"` and `"aws:account"` configure the default AWS provider.
  The account is **required**: it is part of every resource's physical
  identity, and Buldoz checks that your credentials belong to it before the
  first call (`bdz whoami`).
- `[registries] aws = "2026.12"` selects the registry bundle shipped by the
  installed provider; `buldoz.lock` records the exact bundle hash.
- `[providers] aws = { source = "buldoz/aws" }`: the native provider, from
  the installed `buldoz_aws` package.

```python title="main.py"
import buldoz
from buldoz.providers import aws

config = buldoz.Config()

# No bucket_name / queue_name: autonamed from the address (uploads-h6le5um),
# deterministically, and known at plan time.
bucket = aws.s3.Bucket("uploads", tags={"project": buldoz.get_project(), "stage": config.require("stage")})

dlq = aws.sqs.Queue("jobs-dlq", message_retention_period=14 * 24 * 3600)
queue = aws.sqs.Queue(
    "jobs",
    visibility_timeout=config.get_int("visibility_timeout", 60),
    redrive_policy={"dead_letter_target_arn": dlq.arn, "max_receive_count": 5},
)

buldoz.export("bucket_name", bucket.id)  # .id: the primary identifier (bucket name, queue URL)
buldoz.export("queue_url", queue.id)
buldoz.export("dlq_arn", dlq.arn)
```

This is the `minimal` example of
[buldoz-python/examples](https://github.com/buldoz-dev/buldoz-python/tree/main/examples),
with two more: a VPC component with a Lambda worker, and two stacks wired by
a `StackReference`.

Property names are CloudFormation's in `snake_case`
(`message_retention_period`, not Terraform's `message_retention_seconds`).
A wrong name fails at synth with a "did you mean". `bdz sdk stubs` gives
your editor the full list.

## Credentials

By default every phase uses the **ambient** credentials: botocore's usual
chain (`AWS_PROFILE`, `AWS_ACCESS_KEY_ID`…, SSO, web identity, instance
roles). The provider process receives the `AWS_*` variables of your
environment.

=== "AWS"

    ```sh
    export AWS_PROFILE=my-dev-account     # or any other way botocore finds credentials
    ```

=== "Floci (local)"

    ```sh
    podman run -d --name buldoz-floci -p 127.0.0.1:19566:4566 docker.io/floci/floci:2.6.0
    export AWS_ENDPOINT_URL=http://127.0.0.1:19566 AWS_ACCESS_KEY_ID=test \
           AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=eu-west-3
    ```

    and `"aws:account" = "000000000000"` in `buldoz.toml`.

```console
$ bdz whoami
  aws.default          resolve  arn:aws:iam::000000000000:root
  aws.default          observe  arn:aws:iam::000000000000:root
  aws.default          secrets  arn:aws:iam::000000000000:root
  aws.default          apply    arn:aws:iam::000000000000:root
```

Phases and per-phase identities: [Concepts › Providers](../concepts/providers.md#credentials-per-phase).

## Plan, apply, change, destroy

Run on Floci:

```console
$ bdz plan
Stack minimal-dev
  + create          jobs-dlq  (aws:AWS::SQS::Queue)
      reason: new resource
  + create          jobs  (aws:AWS::SQS::Queue)
      reason: new resource
  + create          uploads  (aws:AWS::S3::Bucket)
      reason: new resource
  export bucket_name: added
  export dlq_arn: added
  export queue_url: added
Plan: 3 create, 3 export changes.
Plan hash: sha256:4276cb78da81e62ee3f051822f6ddfc15f485e8292c9d205d87e19e978c0ef23
Plan file: /home/you/minimal/.buldoz/plans/minimal-dev.4276cb78da81.bdz-plan
$ bdz apply --yes
…
  done      create jobs
  done      create jobs-dlq
  done      create uploads
Exports written: bucket_name (added), dlq_arn (added), queue_url (added).
Apply finished.
$ bdz output
  bucket_name = uploads-plnsb2l
  dlq_arn = arn:aws:sqs:eu-west-3:000000000000:jobs-dlq-at2k7qd
  queue_url = http://localhost:4566/000000000000/jobs-5hnmq5b
$ bdz plan -c visibility_timeout=120
Stack minimal-dev
  ~ update          jobs  (aws:AWS::SQS::Queue)
      reason: config change
      VisibilityTimeout: 60 → 120
Plan: 1 update.
…
$ bdz apply --destroy --yes
…
  done      delete jobs
  done      delete jobs-dlq
  done      delete uploads
Exports written: bucket_name (removed), dlq_arn (removed), queue_url (removed).
Apply finished.
```

## Secrets and Lambda code need store keys

Some values must never be stored in clear: a secret from
`Config().require_secret(...)` is kept as an HMAC, but a value Buldoz must
be able to send again or read back later (Lambda inline code, which AWS
never returns; secrets the provider generates) is **encrypted** with the
store's keys. A program with a Lambda function needs them before its first
plan:

```sh
export BULDOZ_PASSPHRASE=...          # the store's key-encryption passphrase
bdz state init --kek passphrase       # before any other command on this store
bdz state keys init                   # once per stack
```

Without keys, `bdz plan` cannot write its plan file and fails with
`planfile.sensitive_literal`. Initialise the store first: `state init`
refuses a store that already exists. See [Secrets](../concepts/secrets.md).

## What the AWS provider covers

18 types natively (S3 buckets, SQS queues, IAM roles and managed policies,
Lambda functions, VPCs, subnets, security groups, KMS keys, SNS topics…),
and about 1,680 more through Cloud Control. The native mappings do not
serve every property yet: Lambda functions outside VPCs, security group
rules as separate resources, no `managed_policy_arns` on roles. The
[AWS provider guide](../guides/aws.md) has the details and the
[type list](../reference/aws-types.md) every served property.
