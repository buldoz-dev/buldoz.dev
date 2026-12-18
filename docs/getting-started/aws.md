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
      message_retention_period: 1209600
      queue_name: "jobs-dlq-uhhxnx4"
  + create          jobs  (aws:AWS::SQS::Queue)
      reason: new resource
      queue_name: "jobs-axumsgp"
      redrive_policy.dead_letter_target_arn: "arn:aws:sqs:eu-west-3:000000000000:jobs-dlq-uhhxnx4"
      redrive_policy.max_receive_count: 5
      visibility_timeout: 60
  + create          uploads  (aws:AWS::S3::Bucket)
      reason: new resource
      bucket_name: "uploads-hz7rnz7"
      tags.project: "minimal"
      tags.stage: "dev"
  export bucket_name: added = uploads-hz7rnz7
  export dlq_arn: added = arn:aws:sqs:eu-west-3:000000000000:jobs-dlq-uhhxnx4
  export queue_url: added = (known after apply: jobs.queue_url)
Plan: 3 create, 3 export changes.
Plan hash: sha256:d3255c2a25171e4307725384535b6c04fe4cdd1a505e2a1827f504f7ab887e31
Plan file: /home/you/minimal/.buldoz/plans/minimal-dev.d3255c2a2517.bdz-plan
$ bdz apply --yes
…
  done      create jobs-dlq (17 ms)
  done      create uploads (19 ms)
  done      create jobs (11 ms)
Exports written: bucket_name (added), dlq_arn (added), queue_url (added).
Outputs:
  bucket_name = uploads-hz7rnz7
  dlq_arn = arn:aws:sqs:eu-west-3:000000000000:jobs-dlq-uhhxnx4
  queue_url = http://localhost:4566/000000000000/jobs-axumsgp
Apply finished.
$ bdz plan -c visibility_timeout=120
Stack minimal-dev
  ~ update          jobs  (aws:AWS::SQS::Queue)
      reason: config change
      visibility_timeout: 60 → 120
Plan: 1 update.
…
$ bdz destroy --yes
…
  done      delete jobs (10 ms)
  done      delete uploads (9 ms)
  done      delete jobs-dlq (14 ms)
Exports written: bucket_name (removed), dlq_arn (removed), queue_url (removed).
Apply finished.
```

Autonames (`jobs-axumsgp`) and the dead-letter queue's ARN are known at
plan; the queue URL is not, so `queue_url` shows where it comes from.

## Secrets and Lambda code need store keys

Some values must never be stored in clear: a secret from
`Config().require_secret(...)` is kept as an HMAC, but a value Buldoz must
be able to send again or read back later (Lambda inline code, which AWS
never returns; secrets the provider generates) is **encrypted** with the
store's keys. On a new local store, the first plan that needs them creates
them, with a passphrase from `BULDOZ_PASSPHRASE` (or typed twice):

```console
$ export BULDOZ_PASSPHRASE=...        # the store's key-encryption passphrase
$ bdz plan
This plan sends sensitive values, which a plan file carries only encrypted: the store needs its keys. Store keys created in sqlite:/home/you/app/.buldoz/state.db (passphrase KEK, as `bdz state init --kek passphrase`): every command on this store now needs the same passphrase (BULDOZ_PASSPHRASE).
Stack app-dev
…
  + create          worker  (aws:AWS::Lambda::Function)
      reason: new resource
      code: (sensitive)
…
```

Every later command on this store needs the same passphrase. Without a
passphrase and without a terminal (CI), the plan stops and names the
command instead:

```console
$ bdz plan
error: the plan sends sensitive values (worker Code): a plan file carries them only encrypted with the store keys, and this store has none. Create them with `BULDOZ_PASSPHRASE=<passphrase> bdz state init --kek passphrase`, then plan again (or `bdz apply` without a plan file, which carries nothing).
```

`bdz state init --kek passphrase` also adds keys to an existing store that
has none. Keys are never created on first use in a shared (S3) store, or in
a store that already holds stacks. See [Secrets](../concepts/secrets.md).

## What the AWS provider covers

18 types natively (S3 buckets, SQS queues, IAM roles and managed policies,
Lambda functions, VPCs, subnets, security groups, KMS keys, SNS topics…),
and about 1,680 more through Cloud Control. The native mappings do not
serve every property yet (Lambda layers, for one) and security group rules
are separate resources; a property left out fails at synth with the list
of what is served. The
[AWS provider guide](../guides/aws.md) has the details and the
[type list](../reference/aws-types.md) every served property.
