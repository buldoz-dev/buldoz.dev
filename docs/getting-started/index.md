# Getting started

Buldoz is pre-release: you run it from the git repositories, with
[uv](https://docs.astral.sh/uv/). Three steps:

1. [Install](install.md) the engine (the `bdz` CLI and the Python SDK), and
   the AWS provider if you want it.
2. [Write a first stack without a cloud](first-stack.md): the engine ships a
   fake cloud. Plan, apply, change, drift, lose the state and rebuild it, in
   ten minutes and without credentials.
3. [Deploy to AWS](aws.md): the same workflow with the native AWS provider,
   against a real account or against Floci, a local AWS emulator.

Then read [Stacks and state stores](stacks-and-stores.md) before sharing a
stack with a team or CI, and the [Concepts](../concepts/index.md) for how
Buldoz decides what to do.

Coming from Pulumi? [Coming from Pulumi](../guides/from-pulumi.md) lists
what differs, most common mistake first.
