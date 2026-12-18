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
  served natively, Pulumi and Terraform property names recognized,
  CloudFormation descriptions in the registry;
- **M6.1**, the first step of the reconciler: enrollment, one iteration from
  the CLI, a local queue and scheduler, status records
  ([guide](../guides/reconcile.md)).

## Next

**M5: more providers.**

- `hashicorp/aws` through the plain-provider path: measured; reads by id,
  per-type list configuration and the schema cache done; the lock pins,
  a generated registry layer and provider-side planning next
  ([Terraform providers](../guides/terraform-providers.md));
- Azure and GCP.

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
- **M7: permissions**: `bdz permissions show | policy | check`, the
  permissions a stack or a plan needs per phase, rendered as the
  provider's native documents (IAM policies) and checked against an
  identity before apply. Specified as a proposal
  ([18 Permissions](../reference/specs/18-permissions.md)).
- A **Rust engine**, checked against the same conformance suite (the suite
  drives the engine from outside for that reason).
- A **TypeScript** front-end (Deno), producing the same IR.
