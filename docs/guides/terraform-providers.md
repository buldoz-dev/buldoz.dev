# Terraform providers

!!! warning "Experimental"
    The engine can drive a Terraform provider binary through the plugin
    protocol, and the whole path is tested. But no Terraform provider is
    packaged for use yet: each needs a registry and an overlay that are
    hand-written today. The first one planned is `hashicorp/aws` (roadmap
    milestone M5).

## How it works

Buldoz providers and Terraform providers speak the same protocol to the
engine: the go-plugin handshake, then gRPC `tfplugin5` or `tfplugin6`.
Buldoz providers add an extension service; when a provider does not
implement it, the engine drives it through the plain protocol alone, with
a per-provider **overlay** that says what the protocol cannot:

- how to configure the provider from the backend configuration and the
  phase's credentials;
- which data source tells who the credentials belong to (`whoami`);
- per type: the Terraform type name, the identity attributes, where tags
  live (for the ownership markers), the list configuration;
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
  updated, imported, found by its markers and deleted.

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

- **A read bug to fix first**: with the natural identity (`bucket`, `name`),
  a read sent without `id` answers "gone", so an existing bucket is seen as
  absent. SDKv2 resources read by `id` only.
- **Startup**: handshake about 0.14 s, full schema 0.3 s and 6.7 MB (1,775
  resource types), about 200 MB of memory per configured process (one per
  provider instance and phase). A schema cache brings a backend to about
  0.25 s per command.
- **Not in the schema**: create-only attributes, defaults and the
  provider's diff suppression; a provider plan call at plan time answers
  them (1–4 ms per resource).
- **Listing**: no tag filter in any list configuration (owned objects are
  filtered client-side); IAM roles are listed without their tags.

Planned steps: the read fix and list fixes, the provider pins in the lock
file for every platform, a schema cache, a registry layer generated from
the provider's schema, provider-side planning, then curated overlays for
the AWS types, tested on the emulator and in the real-AWS nightly side by
side with the native provider.

## Why not just use Terraform providers?

Buldoz's native providers are what make plans fast and recoverable:
bulk listing by owner tag, resumable long-running operations, client
tokens, etags, secret sinks. Terraform providers are meant as an escape
hatch for clouds and services without a native provider.
