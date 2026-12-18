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

## Next

**M5: more providers.**

- `hashicorp/aws` through the plain-provider path: measured, the fixes and
  steps are planned ([Terraform providers](../guides/terraform-providers.md));
- Azure and GCP.

**Gaps in what exists** (each is marked "planned" where these docs mention
it):

- AWS credential sources needing STS: `profile:<name>`, `web_identity`,
  `assume_role`;
- KMS keys as store key-encryption keys from the CLI (the engine code
  exists; `--kek` takes only `passphrase`), `age` recipients;
- built-in provider lookups (`aws.ec2.get_ami`-style) and `Resource.get`;
- `bdz state history` and `bdz state release`;
- native AWS mappings widened to more properties (IAM inline policies and
  managed policy attachments, Lambda VPC configuration…);
- change events (CloudTrail, EventBridge) to invalidate the observation
  cache;
- published packages (PyPI, provider binaries) instead of git checkouts.

## Later

- **M6: reconciler** ("Argo CD mode"): stacks applied continuously from
  their repository, with triggers, holds, approvals and a status per stack.
  Specified as a proposal ([17 Reconciler](../reference/specs/17-reconciler.md)).
- A **Rust engine**, checked against the same conformance suite (the suite
  drives the engine from outside for that reason).
- A **TypeScript** front-end (Deno), producing the same IR.
- `bdz iam policy`: least-privilege policies per phase, generated from the
  registry.
