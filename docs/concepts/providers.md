# Providers, registries and credentials

A **provider** is a process that talks to one cloud. The engine starts it,
speaks to it over gRPC, and never links cloud SDKs itself. A **registry**
describes the cloud's resource types for the engine: identities, which
properties are create-only, read-only, write-only or sensitive, how to
normalize values, how to find owned objects.

## One protocol, two kinds of providers

```text
engine ──go-plugin handshake, gRPC──► provider process
          ├─ tfplugin6 / tfplugin5     every provider (the Terraform plugin protocol)
          └─ buldoz.v1.Extension       Buldoz providers only
```

| | Native Buldoz provider | Plain Terraform provider |
|---|---|---|
| Examples | `buldoz/aws`, the fake | `hashicorp/random`, `hashicorp/aws` |
| Speaks | tfplugin6 **plus** the Buldoz extension | tfplugin5 or 6 only |
| Bulk observation by owner tag | yes | list + client-side filter, when the provider lists at all |
| Long-running operations, resumable | yes (tokens journaled) | no: the provider waits inside its call |
| Client tokens, etags | yes | no |
| Secret sinks, KMS keys, `GetSecret` | yes | no |
| Status | AWS: usable, pre-release | experimental, see [Terraform providers](../guides/terraform-providers.md) |

The engine asks each provider `Describe` at start; a provider that does not
implement the extension is driven through the plain Terraform protocol
alone, using a per-provider **overlay** (how to configure it, which
attribute is the identity, where tags live).

Configure providers in `buldoz.toml`; the key is the type namespace used in
the program and the registry:

```toml
[providers]
aws = { source = "buldoz/aws" }                     # native: the installed buldoz_aws package
fake = { command = ["python", "-m", "buldoz_fake.provider"], env = { BULDOZ_FAKE_SOCKET = "/tmp/fake-cloud.sock" } }
tfrandom = { source = "registry.opentofu.org/hashicorp/random", version = "3.6.3" }   # plain Terraform
```

- `source = "buldoz/<name>"`: a native provider shipped as the Python
  package `buldoz_<name>`.
- `command = [...]`: any local command (development, tests).
- `source = "<registry host>/<namespace>/<name>"` with an exact `version`:
  a Terraform provider, downloaded on first use, checked against the
  registry's checksums and the signed `SHA256SUMS` (OpenTofu's and
  HashiCorp's keys are pinned; others via `signing_keys = [...]`), and
  pinned in `buldoz.lock` per platform. Needs `gpg`.

A provider process gets an allowlisted environment, not yours: `PATH`,
locale, proxy and CA variables, what `env` sets and what `pass_env` lists.
An `aws` provider gets `AWS_*` by default. `BULDOZ_PASSPHRASE` is never
passed.

## Registries

```toml
[registries]
aws = "2026.12"                                  # a version of the bundle the installed provider ships
fake = { path = "/path/to/fake-registry" }       # or a directory
```

A registry **bundle** is built from layers: types generated from the
cloud's own schemas (CloudFormation's for AWS), then curated overlays that
add what the schemas miss (normalizers, ownership strategies, read-only
attributes that really are). The bundle's root hash is pinned in
`buldoz.lock` and in every plan; a plan embeds the entries it uses.

`bdz registry upgrade aws 2027.01` moves the pin; the next plan shows any
change it causes, with a banner when rows were written under another
bundle.

## Credentials per phase

Credentials never appear in the program, the IR or a plan. The program
says **where** (account, region); `buldoz.toml` says **as whom**, per
phase:

| Phase | Used for | Typical CI holder |
|---|---|---|
| `resolve` | inventory reads, data sources | plan job |
| `observe` | reading resources (plan, apply's re-check, recover, rebuild) | plan and apply jobs |
| `secrets` | secret refs, store keys | apply job (optional for plan: `--no-secrets`) |
| `apply` | writes | apply job only |
| `state_read`, `state_write` | the state store | plan job reads, apply job writes |

`bdz plan` never fetches `apply` credentials and writes nothing to the
store, so a pull-request job can run with read-only access.

Before the first call of each phase, the engine asks the provider who it
is and **stops if the account does not match** the configured one:

```console
$ bdz whoami
  aws.default          resolve  arn:aws:iam::000000000000:root
  aws.default          observe  arn:aws:iam::000000000000:root
  aws.default          secrets  arn:aws:iam::000000000000:root
  aws.default          apply    arn:aws:iam::000000000000:root
```

Configuration, most specific first: `[credentials."<provider id>".<phase>]`,
`[credentials."<provider id>".default]`, `[credentials.default.<phase>]`,
`[credentials.default]`, else ambient:

```toml
[credentials.default]
source = "ambient"            # the provider's own chain (AWS: env, profile, SSO, instance role…)

[credentials."aws.default".apply]
source = "file"               # a JSON object re-read at every fetch
path = "/run/ci/apply-creds.json"
```

| Source | Status |
|---|---|
| `ambient` | works: nothing handed over, the provider uses its SDK's default chain |
| `file` | works: `path` to a JSON object (AWS: `access_key_id`, `secret_access_key`, `session_token`), re-read when credentials are refreshed |
| `static` | works: a `credentials` table given as is (tests) |
| `profile:<name>`, `web_identity`, `assume_role` | **planned**: refused today ("needs STS"). Use `ambient` with `AWS_PROFILE` or your CI's credential step instead |

Provider ids: `aws.default` for the default provider, `aws.<name>` for an
explicit `aws.Provider("<name>", ...)`.

Specification: [05 Backend contract](../reference/specs/05-backend.md),
[10 Credentials per phase](../reference/specs/10-credentials.md),
[11 Registry format](../reference/specs/11-registry-format.md),
[13 CLI and configuration § Providers](../reference/specs/13-cli-config.md#providers).
