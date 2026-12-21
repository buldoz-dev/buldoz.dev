# Permissions

Nothing tells a Terraform user which permissions a plan needs, so deploy
roles end up administrators. Buldoz already knows most of the answer: the
registry lists the provider calls per operation, a plan says exactly which
operations will run, and credentials are separate
[per phase](../concepts/providers.md#credentials-per-phase). `bdz
permissions` turns that into three commands:

| Command | Gives |
|---|---|
| `bdz permissions show` | the permission requirements of the stack (or of a plan file), per backend and phase |
| `bdz permissions policy` | the same, rendered as the provider's native documents (AWS: IAM policies) |
| `bdz permissions check` | the requirements checked against the identities that will run each phase |

All three work **without credentials and without any cloud call** (`check`
excepted: checking asks the cloud), so CI can generate the deploy roles
before the first run. Everything below was run as written; the longer
outputs are elided with `…`.

## What a stack needs

Take [the compound-properties bucket](python-sdk.md#compound-properties):
one S3 bucket with versioning, lifecycle and CORS rules. In **stack mode**
(no `--plan`), the requirements cover every operation the stack's types may
need — enough for a standing role:

```console
$ bdz permissions show --phase apply
Permissions for stack site-dev (stack mode)
backend aws.default (aws, coverage: provider, codec: default)
  phase apply
    s3:CreateBucket                      arn:aws:s3:::site-*  aws:RequestedRegion StringEquals eu-west-3; request tag buldoz:managed-by=qszt5zse…; request tag buldoz:stack=site-dev  site create
    s3:DeleteBucket                      arn:aws:s3:::site-*  aws:RequestedRegion StringEquals eu-west-3  site delete
    s3:GetBucketVersioning               arn:aws:s3:::site-*  aws:RequestedRegion StringEquals eu-west-3  site create, read, update:versioning, …
    s3:PutBucketCORS                     arn:aws:s3:::site-*  aws:RequestedRegion StringEquals eu-west-3  site update:cors
    s3:PutBucketVersioning               arn:aws:s3:::site-*  aws:RequestedRegion StringEquals eu-west-3  site update:versioning
    s3:PutLifecycleConfiguration         arn:aws:s3:::site-*  aws:RequestedRegion StringEquals eu-west-3  site update:lifecycle
    …
19 requirements (0 contingent, 3 conditional)
```

Each line is one requirement: the provider-native action, the resource it
is authorized against (narrowed to the autoname prefix), the conditions the
cloud can enforce — region, and the stack's
[ownership tags](../concepts/ownership.md) on writes — and **why**: the
address and operation that needs it. `--format json` gives the same as a
document (`permissions.schema.json`).

- **Phases stay separate.** `--phase observe` lists only reads, `apply` the
  writes: the requirements of a read-only phase never contain a write, so a
  PR job's role and a deploy job's role are generated from the same stack.
- `contingent` marks what only a crash, a lost response or `recover` needs
  (`--exclude-contingent` drops them); `conditional` what depends on a
  value (encryption settings only when set).
- **Coverage is honest.** `coverage: provider` means the AWS provider
  answered; a plain [Terraform provider](terraform-providers.md) has no
  permissions data, and its backend is listed as `unknown` rather than
  guessed.

## Native documents

`bdz permissions policy` renders the requirements through the provider.
For AWS that is an IAM policy, split when it would exceed the size limits:

```console
$ bdz permissions policy --phase observe
# aws.default.observe.1.json: buldoz-site-dev-observe-1 (application/vnd.aws.iam-policy+json, 10 requirements)
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ObserveS31",
      "Effect": "Allow",
      "Action": [
        "s3:GetBucketCORS",
        "s3:GetBucketObjectLockConfiguration",
        "s3:GetBucketOwnershipControls",
        "s3:GetBucketPublicAccessBlock",
        "s3:GetBucketTagging",
        "s3:GetBucketVersioning",
        "s3:GetEncryptionConfiguration",
        "s3:GetLifecycleConfiguration",
        "s3:ListBucket"
      ],
      "Resource": "arn:aws:s3:::*",
      "Condition": {
        "StringEquals": {
          "aws:RequestedRegion": [
            "eu-west-3"
          ]
        }
      }
    },
    {
      "Sid": "ObserveS32",
      "Effect": "Allow",
      "Action": "s3:ListAllMyBuckets",
      "Resource": "*",
      "Condition": {
        "StringEquals": {
          "aws:RequestedRegion": [
            "eu-west-3"
          ]
        }
      }
    }
  ]
}
```

`--out DIR` writes one file per document plus an `index.json` mapping each
requirement to its statement. Buldoz never creates or attaches these
documents: feed them to your IAM stack (which may itself be a Buldoz
program) or your platform team.

## Plan mode: exactly this change

With `--plan FILE`, the requirements cover **exactly the planned actions**
(plus the contingent ones), not everything the stack could ever do — a
one-off, break-glass role for one reviewed change:

```sh
bdz plan                      # writes .buldoz/plans/site-dev.<hash>.bdz-plan
bdz permissions policy --plan .buldoz/plans/site-dev.<hash>.bdz-plan --phase apply
```

`bdz plan --check-permissions` adds a "Permissions" section to the plan
output: what the apply will need, checked against the principals that will
run it (`[permissions.principals]`, or the `assume_role` of the phase's
credentials), not the plan job's own identity. The check itself runs with
the `observe` credentials, so a read-only PR job can do it. A denied
requirement is a warning, or a strict finding (exit 3) under `--strict`.
The plan artifact carries the requirements (covered by the plan hash, so a
reviewer approves them with the change); check results never go in the
artifact — they depend on the identity and the moment.

## Checking before an apply

The pre-apply check is **off by default**: a plain `bdz apply` makes no
check call. Turn it on in `buldoz.toml`, or per run:

```toml
[permissions]
check = "warn"                 # off (default) | warn | enforce
```

```sh
bdz apply --permissions-check enforce   # overrides for one run; with or without a plan file
```

Under `enforce`, a missing permission aborts **before the first cloud
call**, naming the action, the resource, the address that needs it and the
identity that lacks it; the plan file stays applicable once the role is
fixed. Under `warn` it proceeds with a warning. Contingent requirements
never block (recover may need them). The checking APIs simulate and can be
wrong both ways — AWS's `SimulatePrincipalPolicy` does not see session
policies, for one — which is why `enforce` is opt-in.

Whether or not a check ran, a `Forbidden` during apply is enriched with the
requirement that failed: `Forbidden: … (needed: s3:PutBucketCORS on … —
site update:cors)`, not only the cloud's message.

## `bdz permissions check`

The same check from the CLI: exit `0` when nothing is denied, `3` when
something is, and `unknown` results (a backend without permissions data, no
principal configured for a phase) reported as warnings —
`--fail-on-unknown` turns them into findings. `--principal
'aws.default=arn:aws:iam::…:role/buldoz-apply'` names a principal
explicitly.

## Status

Built and tested: the neutral model, `show`/`policy`/`check`, the plan
field and the pre-apply check in the engine (on the fake provider's
conformance suite), and the AWS realization — requirements derived from the
native mappings and AWS's own service authorization reference,
cross-checked against CloudFormation's, rendered as IAM policies, checked
through `SimulatePrincipalPolicy`. Cloud Control types derive from their
CloudFormation `permissions` lists, which are coarser. Not there yet: the
real-AWS nightly does not run under generated documents (its roles are
still hand-written), and only the AWS provider serves the capability.

Specification: [18 Permissions](../reference/specs/18-permissions.md); every
option: [CLI reference](../reference/cli.md#bdz-permissions).
