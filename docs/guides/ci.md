# CI

Buldoz is built for "plan in the pull request, apply what was reviewed":
plans are files, hashed and authenticated, and apply runs exactly that file
or refuses it.

## Building blocks

| | |
|---|---|
| `bdz --locked …` | the lock file must answer every lookup and pin every provider: a plan depends on committed files only |
| `bdz plan --out DIR` | write the plan file (and its `.auth` file) to `DIR` |
| `bdz --json …` | JSON-lines events on stdout; the last one is `{"event": "exit", "code": N}` |
| `bdz show FILE` | render a plan file for the log or a PR comment |
| `bdz apply FILE --expect-hash HASH` | apply that plan only if it is the one reviewed |
| `bdz plan --strict` | exit `3` on drift, on a change breaking another stack's reads, or on a blocked resource |
| `bdz plan --detailed-exitcode` | exit `2` when there are changes |
| `bdz plan --no-secrets` | plan without reading secrets or store keys |
| `BULDOZ_STORE`, `BULDOZ_STACK`, `BULDOZ_ENV`, `BULDOZ_CONFIG_<KEY>` | everything a job sets without editing `buldoz.toml` (`__` in a key stands for `:`: `BULDOZ_CONFIG_AWS__ACCOUNT`) |
| `BULDOZ_PASSPHRASE` | the store keys' passphrase, from a CI secret |

Exit codes: `0` ok, `1` error, `2` changes (`--detailed-exitcode`), `3`
strict findings, `4` stale or already applied, `5` lease held by another
run, `6` partly applied. [All of them](../reference/cli.md#exit-codes).

The `plan` event of `bdz --json plan` carries `plan_path`, `plan_hash`,
`actions`, `exports` and `summary` (`counts`, `strict_findings`,
`blocked`, `warnings`): enough to gate on, without parsing text.

## A pipeline

Plan on pull requests, plan and apply on the main branch:

```yaml title=".github/workflows/infra.yml"
name: infra
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read
  id-token: write                     # OIDC to AWS

concurrency:
  group: infra-${{ github.ref }}

env:
  BULDOZ_STORE: s3://acme-buldoz-state/shop?region=eu-west-3
  BULDOZ_ENV: prod

jobs:
  infra:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - name: Install Buldoz
        run: |
          # no published packages yet: the tested combination, from git (see Install)
          git clone https://github.com/buldoz-dev/buldoz-aws.git ../buldoz-aws
          git -C ../buldoz-aws checkout "$BULDOZ_AWS_REV"
          git clone https://github.com/buldoz-dev/buldoz.git ../buldoz
          git -C ../buldoz checkout "$(cat ../buldoz-aws/BULDOZ_REV)"
          git clone https://github.com/buldoz-dev/buldoz-python.git ../buldoz-python
          git -C ../buldoz-python checkout "$(cat ../buldoz/BULDOZ_PYTHON_REV)"
          (cd ../buldoz-aws && uv sync && uv run python -m buldoz_aws.registry.build)
          echo "$PWD/../buldoz-aws/.venv/bin" >> "$GITHUB_PATH"
        env:
          BULDOZ_AWS_REV: 93f7c321101ba214aac2a5e0d37424ea6fee320a   # the provider commit you pin
      - uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ github.event_name == 'push' && vars.APPLY_ROLE || vars.PLAN_ROLE }}
          aws-region: eu-west-3
      - name: Plan
        env:
          BULDOZ_PASSPHRASE: ${{ secrets.BULDOZ_PASSPHRASE }}
        run: |
          bdz --locked --json plan --strict --out plans > plan.jsonl
          jq -r 'select(.event == "plan") | .plan_path, .plan_hash' plan.jsonl > plan.ref
          bdz show "$(sed -n 1p plan.ref)"
      - name: Apply
        if: github.event_name == 'push'
        env:
          BULDOZ_PASSPHRASE: ${{ secrets.BULDOZ_PASSPHRASE }}
        run: bdz --locked apply "$(sed -n 1p plan.ref)" --expect-hash "$(sed -n 2p plan.ref)"
```

The install step pins one buldoz-aws commit; the engine and the SDK follow
its pins, as in [Install](../getting-started/install.md#with-the-aws-provider).
Cache `../buldoz-aws/.venv` and the bundle if the step is too slow.

Notes:

- The **plan job needs no write access**: `bdz plan` takes no lease and
  writes nothing to the store, and never fetches `apply` credentials. Give
  it a read-only role (`observe`, `state_read`) and, if it must not see
  secrets, `--no-secrets`.
- `--strict` makes drift fail the pull request instead of being reverted
  silently by the next apply. Drop it if reverting is what you want.
- Deletes and replaces are in `actions` (`kind`: `delete`,
  `replace.create`/`replace.delete`): a job can refuse them unless a label or
  variable allows them, as Buldoz's own test infrastructure does.
- Two applies of one stack never interleave: the second waits for the
  stack's lease (`--lock-timeout`, default 5 minutes), then exits `5`.

## Applying the plan reviewed in the pull request

To apply exactly the plan a reviewer saw, keep the plan file and its
`.auth` file as an artifact of the pull-request job, and apply it on merge
with `--expect-hash` set to the hash shown in the review. If anything it
relied on changed in between (another apply, a change in the cloud), the
apply stops before its first cloud call with exit `4`: plan again.

## Scheduled drift check

```yaml
on:
  schedule:
    - cron: "17 6 * * *"
# …
      - run: bdz --locked plan --strict --refresh full
```

Exit `3` means drift (or a broken reader, or a blocked resource): alert on
it.
