# Roadmap

Buldoz is **pre-release**. Milestones come from the engine's
[build order](https://github.com/buldoz-dev/buldoz/blob/main/docs/plan/build-order.md)
and the plans in each repository's `docs/plan`.

## Done

**M0: contracts.** The specs, JSON schemas, protos and test vectors every
part is built against ([specifications](../reference/specs/index.md)).

**M1: the engine** (Python prototype), all against the fake cloud, on
SQLite and S3 stores, with the provider extension on and off:

- canonical JSON and hashing, IR validation, the Pulumi-style Python
  front-end, sandboxed synth, the lock file;
- planner: resolve, normalizers, CEL, autonames, three-way diff, plan
  artifacts with preconditions and envelopes;
- executor with the journaled write protocol, crash injection at every
  point, `recover`, the replace protocol;
- apply from plan files: embedded registry, provider pins, stale checks,
  authenticated plans;
- refresh modes, drift reverted by default, `--strict`;
- credentials per phase, `whoami`, `--no-secrets`, read-only plans;
- `state rebuild` from ownership markers;
- secrets: sensitivity marks, HMACs, encrypted fields, per-stack keys,
  sinks, redaction, `full` mode, migrations;
- exports, `StackReference`, readers;
- moves within and between stacks;
- the registry build tool;
- plain Terraform provider mode;
- the CLI: environments, precedence, `--target`, exit codes, `[providers]`;
- performance work: no-change plan of 1,000 resources in about 0.7 s.

**M2: native AWS provider**, on the Floci emulator: the first types end to
end (VPC, subnet, security groups, IAM role, S3, SQS), then Lambda,
declarative native mappings (18 types), and a generic Cloud Control tier
serving every other provisionable CloudFormation type (about 1,680).

**M3: Cloud Control path and fault injection**: long-running operations
resumed after a crash, an HTTP proxy injecting throttling, errors,
connection cuts and held responses.

**M4: real AWS**: the provider suite runs nightly on real AWS, from
infrastructure that is itself a Buldoz stack applied every night; findings
feed normalizers, registry hints and fake-provider behaviours.

**Since then** (December 2026):

- the CLI: `bdz destroy` (also from the state when the program no longer
  runs); plans that list what a create sends and where values known only
  after apply go; applies that stream each action and end with the outputs;
  the program's logs and prints as `synth:` lines; store keys created on
  first use;
- a state simulation whose findings are fixed (retained children of a
  deleted parent refused, aliases of objects deleted outside, possible
  orphans named, foreign tags kept);
- AWS: Lambda VPC configuration and IAM role policies (managed and inline)
  served natively, S3 lifecycle and CORS rules served natively, Pulumi and
  Terraform property names recognized, CloudFormation descriptions in the
  registry;
- **M6.1**, the first step of the reconciler: enrollment, one iteration from
  the CLI, a local queue and scheduler, status records
  ([guide](../guides/reconcile.md));
- **compound properties** (12 § A9): generated `set_`/`add_` methods on
  resources (`bucket.set_versioning(…)`, `bucket.add_lifecycle_rule(…)`),
  folded into the resource's one IR node
  ([Python SDK](../guides/python-sdk.md#compound-properties));
- **M7.1–M7.4, permissions**: `bdz permissions show | policy | check`, the
  permissions a stack or a plan needs per phase, rendered as IAM policies
  and checked against an identity before apply (the pre-apply check is
  opt-in) ([guide](../guides/permissions.md)). M7.5 (the real-AWS nightly
  under generated documents) remains;
- the **TypeScript front-end** in preview: the engine's Deno synth runtime,
  a language-neutral front-end conformance suite (79 cases), and
  [buldoz-javascript](https://github.com/buldoz-dev/buldoz-javascript)
  passing all but the two JavaScript cannot express
  ([guide](../guides/typescript-sdk.md));
- `hashicorp/aws` through the plain path, on the Floci emulator: the
  provider's recorded schema, a generated registry (1,640 types) with a
  curated layer for the first seven, and a CI suite driving the engine
  lifecycle through it ([Terraform providers](../guides/terraform-providers.md)).

## Next

**M5: more providers.**

- `hashicorp/aws` through the plain-provider path: works on the Floci
  emulator (above); next, the real-AWS nightly beside the native provider,
  provider-side planning for create-only attributes and defaults, and
  curated overlays past the first seven types
  ([Terraform providers](../guides/terraform-providers.md));
- GCP and Azure native providers. The ground work is decided (one CI
  identity per cloud, a bootstrap and test-infra per provider); no code
  yet.

**Gaps in what exists** (each is marked "planned" where these docs mention
it):

- AWS credential sources needing STS: `profile:<name>`, `web_identity`,
  `assume_role`;
- KMS keys as store key-encryption keys from the CLI (the engine code
  exists; `--kek` takes only `passphrase`), `age` recipients;
- built-in provider lookups (`aws.ec2.get_ami`-style) and `Resource.get`;
- `bdz state history` and `bdz state release`;
- native AWS mappings widened to more properties (each type's reference
  lists what it does not serve yet);
- change events (CloudTrail, EventBridge) to invalidate the observation
  cache;
- published packages (PyPI, provider binaries) instead of git checkouts.

## Later

- **M6: reconciler** ("Argo CD mode"), continued: policy (holds, gates,
  `bdz approve`) in M6.2, long iterations that yield and resume, fan-out
  between stacks, health and failure budgets, then the managed runtime on
  AWS ([17 Reconciler](../reference/specs/17-reconciler.md)).
- **Project providers** — a resource type written in the project's own
  code, next to the program, run by the engine like any provider
  (diffable, journaled, recovered), pinned by a code fingerprint; a
  ready-made `Command` resource as the answer to provisioners and
  `null_resource`. Designed, not built
  ([19 Project providers](../reference/specs/19-project-providers.md)).
- **Provider functions** — pure functions declared by providers
  (`aws.fn.arn_parse`, Terraform providers' own functions) plus a small
  built-in set (base64, hashes, CIDR math, `templatefile`), evaluated by
  the engine at plan time. Designed, not built.
- **Utility resources** replacing Terraform's `random`, `tls`, `time`,
  `archive`…: generated secrets encrypted in state (`bdz:Password`,
  `bdz:PrivateKey`), derived unique values, `lifecycle.rotate`,
  content-addressed assets. Decided, not built.
- A **Rust engine**, checked against the same conformance suite (the suite
  drives the engine from outside for that reason).
