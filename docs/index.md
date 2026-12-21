---
title: Buldoz
hide:
  - navigation
---

![Buldoz](assets/buldoz-logo.svg#only-light){ .bdz-hero }
![Buldoz](assets/buldoz-logo-dark.svg#only-dark){ .bdz-hero }

# Buldoz

**Buldoz is an open-source infrastructure-as-code engine.** You describe
your cloud resources in a Python program with a Pulumi-like API; `bdz plan`
shows what would change, `bdz apply` makes it so. It is built to be fast, to
keep your state honest, and to survive losing it.

```python title="main.py"
import buldoz
from buldoz.providers import aws

config = buldoz.Config()

bucket = aws.s3.Bucket("uploads", tags={"stage": config.require("stage")})
dlq = aws.sqs.Queue("jobs-dlq", message_retention_period=14 * 24 * 3600)
queue = aws.sqs.Queue(
    "jobs",
    visibility_timeout=config.get_int("visibility_timeout", 60),
    redrive_policy={"dead_letter_target_arn": dlq.arn, "max_receive_count": 5},
)

buldoz.export("bucket_name", bucket.id)
buldoz.export("queue_url", queue.id)
```

```console
$ bdz plan -c visibility_timeout=120
Stack minimal-dev
  ~ update          jobs  (aws:AWS::SQS::Queue)
      reason: config change
      visibility_timeout: 60 → 120
Plan: 1 update.
```

[Get started](getting-started/index.md){ .md-button .md-button--primary }
[Concepts](concepts/index.md){ .md-button }

## Why Buldoz

**Fast plans, no full refresh.** Observation is inventory-driven: a plan
lists each resource type once per account and region (paged calls, types in
parallel) instead of reading every resource one by one; types that cannot
be listed are read only when their cached observation is older than
`max_age`. On the engine's benchmark, a no-change plan of 1,000 resources
takes about 0.7 s and one of 5,000 about 2.2 s (fake cloud, one laptop).

**Fast startup.** `bdz --help` loads nothing but the CLI (about 50 ms).
Provider schemas are not loaded wholesale: the registry is a content-hashed
bundle read per type, and providers start while your program runs.

**A three-way diff.** Every property is compared three ways: what your
program wants, what Buldoz last applied, and what the cloud reports now.
That tells a config change from drift, and drift from a change somebody made
to a field Buldoz never set. So Buldoz reverts drift by default without
clobbering the tags and fields other tools own, and `--strict` turns drift
into a failure for CI gates.

**State you can lose.** Every resource Buldoz creates carries ownership
tags (store, stack, address). State is a journal plus a cache: if the state
store is lost, `bdz state rebuild` reconstructs it from the cloud.

**A Python front-end with a Pulumi-like API.** `ResourceOptions`,
`ComponentResource`, `Config`, `export`, `StackReference`, `Output.apply`:
the names you, and your coding assistant, already know, with CloudFormation
property names in `snake_case`. Your program runs once, sandboxed, and
produces a JSON intermediate representation; everything downstream reads
that, never your code. A [TypeScript front-end](guides/typescript-sdk.md)
(Deno) produces the same IR, in preview.

**Permissions you can generate.** `bdz permissions policy` renders the
permissions a stack — or one reviewed plan — needs, per phase, as IAM
policies, without credentials or any cloud call; `bdz permissions check`
and an opt-in pre-apply check tell you what the deploy role lacks before
anything changes ([permissions](guides/permissions.md)).

**Plans are contracts.** A plan is a hashed, self-sufficient file: apply
executes it or less, never more, and refuses it once anything it relied on
has changed.

**Providers.** A native AWS provider (18 types through native API mappings,
about 1,680 more through Cloud Control), and the Terraform plugin protocol
as the wire protocol between the engine and every provider, so Terraform
providers can plug in ([status](guides/terraform-providers.md)).

## Status: pre-release

Buldoz is young and not released yet: there are no installable packages on
PyPI (the `buldoz` name is held by a placeholder), you
[install it from git](getting-started/install.md), and formats may still
change. What works today:

- the engine and the `bdz` CLI: plan, apply (with plan files), drift
  detection and revert, `--strict`, refresh, recover after a crash, state
  rebuild from cloud tags, secrets kept out of state and plans, values read
  across stacks, moves between stacks, `bdz permissions`;
- state stores: SQLite (local) and S3;
- the Python SDK, `buldoz`, and the TypeScript SDK in
  [preview](guides/typescript-sdk.md);
- the native AWS provider, tested on every change against Floci (a local AWS
  emulator) and every night on a real AWS account;
- a fake cloud and fake provider shipped with the engine, to try everything
  [without a cloud](getting-started/first-stack.md).

What comes next is on the [roadmap](project/roadmap.md).
