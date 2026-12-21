# Terraform providers

!!! warning "Experimental"
    The engine can drive a Terraform provider binary through the plugin
    protocol, and the whole path is tested. The first packaged one is
    `hashicorp/aws` (roadmap milestone M5): buldoz-aws ships `buldoz_tfaws`,
    a registry built from the provider's own recorded schema (1,640 types)
    with a curated layer for the first seven, tested on the Floci emulator
    in CI. It has not run on real AWS yet, and every other Terraform
    provider still needs a hand-written registry and overlay.

## How it works

Buldoz providers and Terraform providers speak the same protocol to the
engine: the go-plugin handshake, then gRPC `tfplugin5` or `tfplugin6`.
Buldoz providers add an extension service; when a provider does not
implement it, the engine drives it through the plain protocol alone, with
a per-provider **overlay** that says what the protocol cannot:

- how to configure the provider from the backend configuration and the
  phase's credentials;
- which data source tells who the credentials belong to (`whoami`);
- per type: the Terraform type name, the identity attributes, the
  attribute the provider reads by when it is not the identity (`read_id`:
  `hashicorp/aws` reads by `id`), where tags live (for the ownership
  markers), the list configuration (`list_config`; `list_complete: false`
  when listed objects lack their tags, so each is read before filtering);
- a table classifying the provider's error messages (throttled, not found,
  conflict…).

```toml
[providers]
tfrandom = { source = "registry.opentofu.org/hashicorp/random", version = "3.6.3" }
```

The key (`tfrandom`) is the namespace of the types in programs and
registries, so Buldoz's `aws` and HashiCorp's AWS provider (say `tfaws`)
can coexist. The binary is downloaded on first use; the archive is checked
against the registry checksum, the `SHA256SUMS` file and its **OpenPGP
signature** (OpenTofu's and HashiCorp's keys are pinned in Buldoz; others
via `signing_keys = ["<fingerprint>"]`), then pinned per platform in
`buldoz.lock`. `--locked` refuses a provider the lock does not pin. `gpg`
must be installed.

The provider's schema is cached per binary in `~/.cache/buldoz/schemas`
(`BULDOZ_SCHEMA_CACHE` to move it): with it, a command starts no process
to read the schema, and only the resource types it uses are converted.
Each provider instance and phase still starts its own configured process.

## What is tested

- A real provider binary (`hashicorp/random` 3.6.3 from
  registry.opentofu.org, protocol 5) installs, starts and answers its
  schema (it needs plaintext gRPC on a private socket: go-plugin's
  P-521 certificates are not negotiable by gRPC's TLS stacks).
- The engine's whole suite runs against the fake provider with its
  extension **switched off**: create, update, delete, drift, rebuild,
  recover after crashes, credentials per phase, all through tfplugin
  calls only.
- `hashicorp/aws` 6.75.0 runs on the local emulator in buldoz-aws's CI,
  through the plain path, as `tfaws`: the contract kit, the backend
  operations, and the engine lifecycle (create, read, update, import,
  drift, rebuild from markers, delete) over the first seven types (VPC,
  subnet, security group and its separate rule resource, SQS queue, IAM
  role, S3 bucket).

## Limits of the plain path

What a Terraform provider cannot give, whatever the overlay:

| | Consequence |
|---|---|
| no long-running operation tokens | the provider waits inside its call (an SQS queue create through `hashicorp/aws`: 25 s on the emulator, 20 ms natively); a crash means re-reading, not resuming; the engine cannot cut a call at its lease deadline |
| no client tokens, no etags | no deduplication of a retried create (the engine identifies by markers first); a concurrent change between observation and call is not detected |
| no batched reads | refresh is one read per resource for types without a list |
| no exclusive collections through the parent | rules owned by a parent are not listed through it |
| no secret sinks, no KMS keys, no `GetSecret` | those need a Buldoz provider |
| one ownership codec per provider | set in the overlay |

## What `hashicorp/aws` needs

Measured and written up in the engine's
[tf-aws plan](https://github.com/buldoz-dev/buldoz/blob/main/docs/plan/tf-aws.md):

Done: reads by `id` (`read_id`), per-type list configuration, listed
objects read when the list lacks their tags, the schema cache (a cached
start takes about 0.04 s instead of 1.6–1.8 s; the full schema is 6.7 MB
for 1,775 resource types), a **registry generated from the provider's
recorded schema** (every other type keeps the generated defaults: usable,
uncurated), its error-classification table generated from the native
provider's, and a `buldoz.lock` with **every platform's pins** from the
signed `SHA256SUMS`.

Still to do:

- **Not in the schema**: create-only attributes, defaults and the
  provider's diff suppression; a provider plan call at plan time answers
  them (1–4 ms per resource).
- **Memory**: about 200 MB per configured process, one per provider
  instance and phase.
- **Listing**: no tag filter in any list configuration (owned objects are
  filtered client-side).

Then the real-AWS nightly side by side with the native provider, and
curated overlays past the first seven types.

## Why not just use Terraform providers?

Buldoz's native providers are what make plans fast and recoverable:
bulk listing by owner tag, resumable long-running operations, client
tokens, etags, secret sinks. Terraform providers are meant as an escape
hatch for clouds and services without a native provider.
