# Terraform providers

!!! warning "Experimental"
    The engine can drive a Terraform provider binary through the plugin
    protocol, and the whole path is tested. But no Terraform provider is
    packaged for use yet: each needs a registry and an overlay that are
    hand-written today. The first one planned is `hashicorp/aws` (roadmap
    milestone M5): its plain-path fixes and the schema cache are done.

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
- `hashicorp/aws` 6.75.0 was driven by hand on the local emulator
  through the plain path: an S3 bucket was created, read, listed by owner,
  updated, imported, found by its markers and deleted; an IAM role and a
  VPC were created, read and imported by their natural identity, listed by
  owner and deleted.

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
objects read when the list lacks their tags, and the schema cache (a
cached start takes about 0.04 s instead of 1.6–1.8 s; the full schema is
6.7 MB for 1,775 resource types).

Still to do:

- **Not in the schema**: create-only attributes, defaults and the
  provider's diff suppression; a provider plan call at plan time answers
  them (1–4 ms per resource).
- **A registry generated from the provider's schema**: overlays and
  registries are still hand-written.
- **Pins for every platform** in the lock file (today: each platform that
  installed it adds its own).
- **Memory**: about 200 MB per configured process, one per provider
  instance and phase.
- **Listing**: no tag filter in any list configuration (owned objects are
  filtered client-side).

Then curated overlays for the AWS types, tested on the emulator and in the
real-AWS nightly side by side with the native provider.

## Why not just use Terraform providers?

Buldoz's native providers are what make plans fast and recoverable:
bulk listing by owner tag, resumable long-running operations, client
tokens, etags, secret sinks. Terraform providers are meant as an escape
hatch for clouds and services without a native provider.
