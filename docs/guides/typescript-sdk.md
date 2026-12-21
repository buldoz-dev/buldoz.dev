# TypeScript SDK

!!! warning "Preview"
    The TypeScript/JavaScript front-end exists and passes the engine's
    front-end conformance suite, but the package
    ([`@buldoz-dev/buldoz`](https://github.com/buldoz-dev/buldoz-javascript))
    is **not published** yet: you run it from a git checkout, and its API
    may still change. The Python SDK remains the most exercised front-end.

Buldoz programs can be written in TypeScript or JavaScript. The engine runs
them under [Deno](https://deno.com/), in the same sandbox as Python
programs (no network, no subprocesses, repeatable randomness), and they
produce the same IR — the engine, the plans, the providers and the state
never know which language declared a resource, and
[stacks in different languages can read each other](../concepts/stack-references.md).

## A program

```ts title="main.ts"
import * as b from "@buldoz-dev/buldoz";

const { fake } = b.providers; // one namespace per registry: b.providers.aws.s3.Bucket, …

const config = new b.Config();
const stage = config.require("stage");

const dlq = new fake.Tagged("orders-dlq", { name: `${stage}-orders-dlq` });

const orders = new fake.Tagged("orders", {
  name: `${stage}-orders`,
  size: 5,
  tags: { team: "core" },
}, { protect: stage === "prod" });

new fake.Named("orders-policy", {
  name: `${stage}-orders-policy`,
  policy: {
    Version: "2012-10-17",
    Statement: [{ Effect: "Allow", Action: "queue:Send", Resource: dlq.arn }],
  },
  target: b.concat("https://", orders.endpoint, "/hook"),
});

b.export("orders_arn", orders.arn);
```

The same API as Python, in TypeScript's spelling:

- Resource classes are built at runtime from the registry bundles the
  engine hands to synth: `new ns.Type(name, args, opts)`, with
  CloudFormation-style types as `ns.<service>.Type` (`aws.s3.Bucket`,
  `aws.lambda.Function`). **Properties are camelCase**
  (`visibilityTimeout`, `redrivePolicy`), as Pulumi's TypeScript SDKs
  spell them.
- [Compound properties](python-sdk.md#compound-properties) are
  `setVersioning({ status: "Enabled" })` and
  `addLifecycleRule({ id: "logs", status: "Enabled" })`.
- Options as in Pulumi (`protect`, `dependsOn`, `ignoreChanges`,
  `provider`, `parent`, `aliases`, `import`…), plus Buldoz's `key` and
  `sinks`.
- Attributes are `Output`s: template literals and `+` carry them,
  `b.interpolate` / `b.concat` build strings, `.apply()` runs on values
  known at plan, `b.cel()` is a lazy expression the engine evaluates.
- `b.export(name, value)` declares an export (module-level `export`s are
  not read); `b.group(name, fn)`, `Config`, `StackReference`,
  `ComponentResource`, `secret`, `secretRef` as in Python.

One real difference: JavaScript cannot intercept truthiness or `==` on an
object, so `if (someOutput)` and `out == "x"` silently misbehave in Pulumi;
here, test an `Output` with `cel()` or `.apply()` instead. These are the
only two of the engine's 79 language-neutral front-end cases the TypeScript
front-end does not pass — the other 77, errors included, behave exactly as
in Python.

## Running it

[Install the engine](../getting-started/install.md), install
[Deno](https://docs.deno.com/runtime/getting_started/installation/) (2.9),
and check out the front-end:

```sh
git clone https://github.com/buldoz-dev/buldoz-javascript.git
```

A project says its runtime in `buldoz.toml`, and maps the package in its
`deno.json`:

```toml title="buldoz.toml"
[project]
runtime = "deno"           # python is the default
entry = "main.ts"
```

```json title="deno.json"
{
  "imports": {
    "@buldoz-dev/buldoz": "../buldoz-javascript/src/mod.ts",
    "@buldoz-dev/buldoz/synth": "../buldoz-javascript/src/synth.ts"
  }
}
```

Then `bdz plan`, `bdz apply` and everything else work unchanged: the
engine starts Deno itself, sandboxed (`--deny-net`, `--deny-run`,
`--cached-only`: dependencies must already be in Deno's cache — nothing is
downloaded during synth). Diagnostics name your `main.ts` lines, plan
output still spells property paths in snake_case for now.

Specification: [12 Front-end](../reference/specs/12-frontend.md) (Part C is
the TypeScript binding); repository:
[buldoz-javascript](https://github.com/buldoz-dev/buldoz-javascript).
