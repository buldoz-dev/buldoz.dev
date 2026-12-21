"""Generated pages of buldoz.dev. mkdocs-gen-files runs this script at every
`mkdocs build` / `mkdocs serve`; nothing it writes is committed.

Sources: the code repositories, read from ``$BULDOZ_SOURCES`` (a directory
holding ``buldoz/``, ``buldoz-python/`` and ``buldoz-aws/``). Default: the
directory holding this repository, i.e. sibling checkouts. CI checks them out
at the revisions pinned in ``REVS`` (``scripts/fetch-sources.sh``).

Pages:

- ``reference/cli.md``: every ``bdz`` command and option, walked from the
  engine's own argparse parser (``buldoz_engine.cli.build_parser``, imported
  from the checkout: the CLI module imports nothing outside the standard
  library at module level). Options the parser gives no help text get the
  description in ``CURATED``; one with neither is a warning (a build error
  under ``--strict``), so a new option cannot go undocumented.
- ``reference/aws-types.md``: the AWS types served natively, from
  buldoz-aws's mappings and curated overlays, plus the registry build report.
- ``reference/specs/*.md``: the engine's specifications (``docs/specs/m0``),
  copied, with links to files outside the specs rewritten to GitHub at the
  revision used.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import mkdocs_gen_files
import yaml

log = logging.getLogger("mkdocs.plugins.buldoz-gen")  # warnings fail `mkdocs build --strict`

ROOT = Path(__file__).resolve().parents[1]
SOURCES = Path(os.environ.get("BULDOZ_SOURCES") or ROOT.parent).resolve()
GITHUB = "https://github.com/buldoz-dev"


# --------------------------------------------------------------------------- sources


def pinned_revs() -> dict[str, str]:
    revs: dict[str, str] = {}
    for line in (ROOT / "REVS").read_text("utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            repo, rev = line.split()
            revs[repo] = rev
    return revs


REVS = pinned_revs()


def source(repo: str) -> Path:
    path = SOURCES / repo
    if not path.is_dir():
        raise RuntimeError(
            f"{path} not found: the generated pages read the code repositories from BULDOZ_SOURCES "
            f"({SOURCES}). Run scripts/fetch-sources.sh and build with BULDOZ_SOURCES=.sources, "
            "or check the repositories out next to this one (README.md)."
        )
    return path


def revision(repo: str) -> str:
    """The commit the content comes from: the checkout's HEAD, else the pin."""
    try:
        head = subprocess.run(["git", "-C", str(source(repo)), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return REVS[repo]
    if head != REVS.get(repo):
        log.info("%s: building from %s, REVS pins %s", repo, head[:12], REVS.get(repo, "?")[:12])
    return head


def load_module(name: str, path: Path) -> Any:
    """A standard-library-only module of a checkout, loaded by file path."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(path: str, text: str, edit: str | None = None) -> None:
    with mkdocs_gen_files.open(path, "w") as handle:
        handle.write(text)
    mkdocs_gen_files.set_edit_path(path, edit)  # None: no "edit" button (generated)


# --------------------------------------------------------------------------- CLI reference

GLOBAL_DESTS = {"directory", "env", "config", "stack", "store", "locked", "json", "verbose"}

# Descriptions for what the parser leaves without help text, keyed by
# (command path, first option string or positional dest). Checked against
# buldoz_engine/cli.py; keep them short.
CURATED: dict[tuple[str, str], str] = {
    ("", "-s"): "stack name; overrides `project.stack` (also `BULDOZ_STACK`)",
    ("", "--store"): "state store: `sqlite:<path>` or `s3://<bucket>/<prefix>?region=<region>` "
                     "(also `BULDOZ_STORE`)",
    ("", "-v"): "more output; `-vv` also shows an engine error's Python traceback",
    ("init", "--name"): "project name (default: the directory's name)",
    ("synth", "--out"): "write the IR to FILE instead of printing it",
    ("plan", "--refresh"): "`auto`: bulk-observe every type that supports it, read the others when their cache "
                           "is older than `max_age`; `full`: read every resource; `none`: cache only "
                           "(refused with `--strict`)",
    ("apply", "--refresh"): "as for `plan` (only when no plan file is given)",
    ("destroy", "--refresh"): "as for `plan`",
    ("apply", "--expect-hash"): "apply only if the plan's hash is HASH (pins the plan a reviewer approved)",
    ("refresh", "--target"): "address prefix (repeatable)",
    ("show", "what"): "a plan file, or the address of a resource of the stack",
    ("output", "name"): "print only this export's value",
    ("output", "--reveal"): "show sensitive values in clear (needs the `secrets` phase)",
    ("state init", "--store-id"): "reuse the id of a lost store (the `buldoz:managed-by` tag of its objects: 26 "
                                  "characters `a-z`, `2-7`), so `state rebuild` finds them",
    ("state init", "--shards"): "number of resource shards (S3 stores only)",
    ("state init", "--kek"): "key-encryption key; from the CLI only `passphrase` so far (`BULDOZ_PASSPHRASE`, "
                             "else typed twice): the store's HMAC key and the project's stack data key are "
                             "created, wrapped by it; on an existing store without keys, adds them",
    ("state init", "--encryption"): "`fields`: sensitive fields encrypted; `full`: whole rows sealed "
                                    "(with `--kek`)",
    ("state init", "--hmac-key"): "not supported yet: the store creates its own HMAC key",
    ("state show", "address"): "resource address",
    ("state history", "address"): "resource address",
    ("state keys list", ""): "the store's data and HMAC keys (never the key material)",
    ("state keys init", ""): "create the stack's data key (needs a KEK, e.g. `BULDOZ_PASSPHRASE`)",
    ("state keys init", "--mode"): "encryption mode",
    ("state keys rotate", ""): "a new active data key for the stack (`-s`), or a new HMAC key with `--hmac`; "
                               "the previous key is retired but stays readable",
    ("state keys rotate", "--hmac"): "rotate the store's HMAC key instead of the stack's data key",
    ("state keys delete", ""): "delete a retired key; refused while anything may still reference it",
    ("state keys delete", "key_id"): "key id, as listed by `bdz state keys list`",
    ("state readers", "target"): "only the readers of this address or export",
    ("state readers", "--prune"): "drop the entries of stacks that no longer exist",
    ("state rebuild", "--dry-run"): "report what would be written; write nothing",
    ("state rebuild", "--prune"): "drop rows whose object is not found (default: report them as vanished)",
    ("state release", "address"): "resource address",
    ("state forget", "address"): "resource address",
    ("lock refresh", "--kind"): "only the entries of this kind (`lookup:…`, `inventory:…`, `data:…`)",
    ("reconcile enroll", "--lock"): "`repo`: the committed `buldoz.lock`, strict; `managed` is refused until M6.5",
    ("reconcile enroll", "--trust-domain"): "stacks sharing committers and credentials (recorded; isolation "
                                            "comes with the managed runtime)",
    ("permissions show", "--no-scope-tags"): "requirements without the ownership-tag conditions",
    ("permissions policy", "--no-scope-tags"): "documents without the ownership-tag conditions",
    ("permissions check", "--no-scope-tags"): "check without the ownership-tag conditions",
    ("permissions check", "--format"): "`json`: the `permissions.check` event's document",
    ("registry upgrade", "ns"): "registry namespace (a `[registries]` key)",
    ("registry upgrade", "version"): "version to write into `buldoz.toml` first; without it, the current "
                                     "bundle is pinned again in `buldoz.lock`",
}

# Notes appended to an option's own help text.
NOTES: dict[tuple[str, str], str] = {
    ("", "-C"): "(default: the current directory or the nearest parent holding `buldoz.toml`)",
    ("", "-e"): "(also `BULDOZ_ENV`)",
    ("", "-c"): "(also `BULDOZ_CONFIG_<KEY>`; values are text)",
    ("", "--json"): "on stdout; the last one is `{\"event\": \"exit\", \"code\": N}`",
}

INTRO = """\
# CLI reference

!!! info "Generated"
    This page is generated from the parser of `bdz` {version} (engine at
    [`{rev_short}`]({github}/buldoz/blob/{rev}/packages/buldoz-engine/src/buldoz_engine/cli.py)),
    so it lists exactly the commands and options that exist.

The CLI is installed as `buldoz` and `bdz` (same program). Every command
reads `buldoz.toml` from the current directory or its nearest parent (see
[Configuration](configuration.md)).

Global options are accepted before and after the command (`bdz --json plan`
and `bdz plan --json` are the same).

## Exit codes

| Code | Meaning |
|---|---|
| `0` | success, or nothing to do |
| `1` | error, including a usage error (never argparse's customary `2`) |
| `2` | `plan --detailed-exitcode`: changes planned (resource actions or export changes) |
| `3` | strict findings under `--strict` (drift, a change breaking another stack's reads, blocked resources) |
| `4` | stale plan, or plan already applied |
| `5` | lease held by another run |
| `6` | apply finished with some actions failed, stale, exceeded or blocked (the rest applied) |
| `130` | interrupted |

"""


def _cell(text: str) -> str:
    """Text for a table cell: outside code spans, `|` would end the cell and
    `<name>` would be read as HTML."""
    parts = text.split("`")
    for i in range(0, len(parts), 2):  # even parts are outside code spans
        parts[i] = parts[i].replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")
    return "`".join(parts)


def _subparsers(parser: argparse.ArgumentParser) -> list[tuple[str, argparse.ArgumentParser, str | None]]:
    for action in parser._actions:  # noqa: SLF001 - argparse has no public walk
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            helps = {choice.dest: choice.help for choice in action._choices_actions}  # noqa: SLF001
            return [(name, sub, helps.get(name)) for name, sub in action.choices.items()]
    return []


def _own_actions(parser: argparse.ArgumentParser) -> list[argparse.Action]:
    out = []
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, (argparse._HelpAction, argparse._SubParsersAction)):  # noqa: SLF001
            continue
        if action.dest in GLOBAL_DESTS or action.dest == argparse.SUPPRESS:
            continue
        out.append(action)
    return out


def _key(action: argparse.Action) -> str:
    return action.option_strings[0] if action.option_strings else action.dest


def _describe(command: str, action: argparse.Action) -> str:
    key = (command, _key(action))
    text = action.help if action.help not in (None, argparse.SUPPRESS) else CURATED.get(key)
    if not text:
        log.warning("CLI reference: `bdz %s %s` has no help text: add it to CURATED in scripts/gen_pages.py",
                    command, _key(action))
        text = ""
    note = NOTES.get(key)
    if note:
        text = f"{text} {note}".strip()
    extras = []
    if action.choices:
        extras.append("one of " + ", ".join(f"`{c}`" for c in action.choices))
    if action.default not in (None, False, argparse.SUPPRESS) and not isinstance(action.default, list) \
            and f"(default {action.default})" not in text:  # the help text already says it
        extras.append(f"default `{action.default}`")
    if isinstance(action, argparse._AppendAction) and "repeatable" not in text:  # noqa: SLF001
        extras.append("repeatable")
    if action.required and action.option_strings:
        extras.append("required")
    if extras:
        text = f"{text} ({'; '.join(extras)})" if text else "; ".join(extras)
    return _cell(text)


def _flag(action: argparse.Action) -> str:
    metavar = action.metavar or (action.dest.upper() if action.nargs != 0 else None)
    if not action.option_strings:
        name = action.metavar or action.dest.upper()
        return f"`{name}`" + (" (optional)" if action.nargs == "?" else "")
    takes_value = action.nargs != 0
    spelled = ", ".join(action.option_strings)
    return f"`{spelled} {metavar}`" if takes_value and metavar else f"`{spelled}`"


def _synopsis(path: str, actions: list[argparse.Action]) -> str:
    parts = [f"bdz {path}"]
    for action in actions:
        if action.option_strings:
            flag = action.option_strings[-1] if action.option_strings[-1].startswith("--") else action.option_strings[0]
            metavar = action.metavar or action.dest.upper()
            item = flag if action.nargs == 0 else f"{flag} {metavar}"
            parts.append(item if action.required else f"[{item}]")
            continue
        name = action.metavar or action.dest.upper()
        parts.append(f"[{name}]" if action.nargs == "?" else name)
    return " ".join(parts)


def _options_table(command: str, actions: list[argparse.Action]) -> list[str]:
    if not actions:
        return []
    lines = ["| Argument | Description |", "|---|---|"]
    for action in actions:
        lines.append(f"| {_flag(action)} | {_describe(command, action)} |")
    return lines + [""]


def _command_text(path: list[str], parser: argparse.ArgumentParser, help_text: str | None) -> list[str]:
    command = " ".join(path)
    level = "#" * min(len(path) + 1, 4)
    lines = [f"{level} `bdz {command}`", ""]
    description = help_text or CURATED.get((command, ""))
    if not description:
        log.warning("CLI reference: `bdz %s` has no help text: add it to CURATED in scripts/gen_pages.py", command)
    else:
        sentence = description[0].upper() + description[1:] + ("" if description.endswith(".") else ".")
        lines += [_cell(sentence), ""]
    func = parser._defaults.get("func")  # noqa: SLF001
    if func is not None and "cmd_not_yet" in getattr(func, "__qualname__", ""):
        lines += ['!!! warning "Not implemented yet"',
                  "    The command exists in the parser but exits `1` with \"not implemented yet\" (planned).", ""]
    children = _subparsers(parser)
    if children:
        lines += ["| Command | Does |", "|---|---|"]
        for name, sub, sub_help in children:
            child = " ".join([*path, name])
            text = sub_help or CURATED.get((child, ""), "")
            anchor = "bdz-" + child.replace(" ", "-")
            lines.append(f"| [`bdz {child}`](#{anchor}) | {_cell(text)} |")
        lines.append("")
        for name, sub, sub_help in children:
            lines += _command_text([*path, name], sub, sub_help)
        return lines
    actions = _own_actions(parser)
    lines += ["```", _synopsis(command, actions), "```", ""]
    lines += _options_table(command, actions)
    return lines


def cli_page() -> None:
    engine = source("buldoz")
    src = str(engine / "packages" / "buldoz-engine" / "src")
    for name in [m for m in sys.modules if m == "buldoz_engine" or m.startswith("buldoz_engine.")]:
        del sys.modules[name]  # `mkdocs serve` re-runs this script: read the checkout again
    sys.path.insert(0, src)
    try:
        cli = importlib.import_module("buldoz_engine.cli")
        version = importlib.import_module("buldoz_engine.version").__version__
    finally:
        sys.path.remove(src)
    parser = cli.build_parser("bdz")
    rev = revision("buldoz")
    lines = [INTRO.format(version=version, rev=rev, rev_short=rev[:12], github=GITHUB)]
    lines += ["## Global options", "", "| Option | Description |", "|---|---|"]
    for action in parser._actions:  # noqa: SLF001
        if action.dest in GLOBAL_DESTS:
            lines.append(f"| {_flag(action)} | {_describe('', action)} |")
    lines += ["| `--version` | print the engine version and exit |", "| `-h`, `--help` | show the help and exit |", ""]
    lines += ["## Commands", "", "| Command | Does |", "|---|---|"]
    children = _subparsers(parser)
    for name, _sub, help_text in children:
        lines.append(f"| [`bdz {name}`](#bdz-{name}) | {_cell(help_text or '')} |")
    lines.append("")
    for name, sub, help_text in children:
        lines += _command_text([name], sub, help_text)
    write("reference/cli.md", "\n".join(lines).rstrip() + "\n")


# --------------------------------------------------------------------------- AWS types


def _snake_names(overlay: dict[str, Any], snake_case: Any, property_name: Any) -> dict[str, str]:
    given = overlay.get("names") or {}
    out = {}
    for prop in (overlay.get("schema") or {}).get("properties") or {}:
        out[prop] = given.get(f"/{prop}") or property_name(snake_case(prop))
    return out


def _top(paths: list[list[str]] | None) -> set[str]:
    return {p[0] for p in paths or [] if len(p) == 1}


def aws_types_page() -> None:
    aws = source("buldoz-aws")
    engine = source("buldoz")
    python = source("buldoz-python")
    paths = load_module("_bdz_registry_paths", engine / "packages/buldoz-registry/src/buldoz_registry/paths.py")
    naming = load_module("_bdz_core_naming", python / "packages/buldoz-core/src/buldoz_core/naming.py")
    rev = revision("buldoz-aws")
    package = aws / "packages/buldoz-aws/src/buldoz_aws"
    report = json.loads((aws / "registry/aws/generated-report.json").read_text("utf-8"))
    counts = report["counts"]

    rows, sections = [], []
    for mapping_path in sorted((package / "mappings").rglob("*.yaml")):
        relative = mapping_path.relative_to(package / "mappings")
        mapping = yaml.safe_load(mapping_path.read_text("utf-8"))
        type_name = mapping["type"]
        overlay_path = aws / "registry/aws/curated" / relative
        overlay = yaml.safe_load(overlay_path.read_text("utf-8")) if overlay_path.is_file() else {}
        module, cls = naming.binding(type_name)
        python_name = f"aws.{module}.{cls}" if module else f"aws.{cls}"
        names = _snake_names(overlay, paths.snake_case, naming.property_name)
        read_only = _top(overlay.get("read_only"))
        write_only = _top(overlay.get("write_only"))
        create_only = _top(overlay.get("create_only"))
        identity = overlay.get("identity") or {}
        primary = ", ".join("`" + "/".join(p) + "`" for p in identity.get("primary") or []) or "(registry default)"
        autonamed = [prop.lstrip("/") for prop, meta in (overlay.get("properties") or {}).items()
                     if isinstance(meta, dict) and "autoname" in meta and prop.count("/") == 1]
        settable = []
        for prop, snake in names.items():
            if prop in read_only:
                continue
            marks = [m for m, on in (("create-only", prop in create_only), ("write-only", prop in write_only),
                                     ("autonamed", prop in autonamed)) if on]
            settable.append(f"`{snake}`" + (f" ({', '.join(marks)})" if marks else ""))
        attributes = [f"`{names[p]}`" for p in names if p in read_only]
        anchor = type_name.split(":", 1)[1].replace("::", "-").lower()
        rows.append(f"| [`{python_name}`](#{anchor}) | `{type_name.split(':', 1)[1]}` |")
        mapping_url = f"{GITHUB}/buldoz-aws/blob/{rev}/packages/buldoz-aws/src/buldoz_aws/mappings/{relative.as_posix()}"
        section = [f"### {type_name.split(':', 1)[1]} {{#{anchor}}}", "",
                   f"`{python_name}` · identifier (`.id`): {primary}"
                   + (f" ({identity['assigned']})" if identity.get("assigned") else "")
                   + f" · [mapping]({mapping_url})", ""]
        description = (overlay.get("description") or "").strip()
        if description:
            section += [description, ""]
        section += ["Properties: " + (", ".join(settable) or "none") + ".", ""]
        if attributes:
            section += ["Read-only attributes: " + ", ".join(attributes) + ".", ""]
        # writable upstream properties the mapping leaves out (the build's report, the type's notes at synth)
        unserved = (report.get("unserved") or {}).get(type_name) or []
        if unserved:
            section += ["Not served by the native mapping: "
                        + ", ".join(f"`{naming.property_name(paths.snake_case(p))}`" for p in unserved) + ".", ""]
        sections.append("\n".join(section))

    skipped = report.get("skipped") or {}
    reasons = counts.get("skipped_by_reason") or {}
    text = f"""\
# AWS types

!!! info "Generated"
    This page is generated from [buldoz-aws]({GITHUB}/buldoz-aws/tree/{rev}) at `{rev[:12]}`:
    the native mappings, their curated registry overlays and the registry build report
    (bundle `{report['version']}`).

The `aws` provider serves **{counts['types']:,} CloudFormation types**:
**{counts['native']}** natively (one declarative mapping per type, calling
the service APIs directly) and **{counts['cloudcontrol']:,}** through the
generic [Cloud Control](https://docs.aws.amazon.com/cloudcontrolapi/latest/userguide/what-is-cloudcontrolapi.html)
tier. {counts.get('skipped', 0)} types of the CloudFormation schema archive are
left out ({', '.join(f'{n} {r}' for r, n in sorted(reasons.items()))}).
See the [AWS provider guide](../guides/aws.md) for how the two tiers differ.

In Python, a type `AWS::<Service>::<Name>` is the class
`aws.<service>.<Name>` (`from buldoz.providers import aws`; `lambda` becomes
`lambda_`), and property names are CloudFormation's in `snake_case`. `bdz sdk
stubs` writes typed stubs with every property of the types you use.

## Native types

| Python | CloudFormation type |
|---|---|
{chr(10).join(rows)}

Below, per type: the settable properties the native mapping serves
(`create-only`: changing it replaces the resource; `write-only`: sent, never
read back, kept as an HMAC; `autonamed`: generated from the address when not
set), the read-only attributes, and the CloudFormation properties the
mapping does not serve (setting one fails at synth, naming them).

{chr(10).join(sections)}

## Cloud Control types

Every other provisionable type is served by the generic Cloud Control tier,
with the CloudFormation schema as its registry entry: for example
`aws.ssm.Parameter`, `aws.dynamodb.Table`, `aws.ecr.Repository`. Their
properties are the CloudFormation ones, in `snake_case`.

??? note "Types left out of the bundle ({len(skipped)})"
{chr(10).join(f'    - `{t}`: {", ".join(r)}' for t, r in sorted(skipped.items()))}
"""
    write("reference/aws-types.md", text)


# --------------------------------------------------------------------------- specifications

LINK = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)")
FENCE = re.compile(r"^(```|~~~)")


def _rewrite_links(text: str, spec_dir: str, names: set[str], rev: str) -> str:
    """Relative links: to another copied spec stay relative (README.md → index.md);
    anything else goes to GitHub at ``rev``."""

    def fix(match: re.Match[str]) -> str:
        label, target = match.group(1), match.group(2)
        if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            return match.group(0)
        path, _, anchor = target.partition("#")
        resolved = os.path.normpath(os.path.join(spec_dir, path))
        name = os.path.basename(resolved)
        if os.path.dirname(resolved) == spec_dir and name in names:
            local = "index.md" if name == "README.md" else name
            return f"[{label}]({local}{'#' + anchor if anchor else ''})"
        kind = "tree" if path.endswith("/") or "." not in os.path.basename(resolved) else "blob"
        url = f"{GITHUB}/buldoz/{kind}/{rev}/{resolved}"
        return f"[{label}]({url}{'#' + anchor if anchor else ''})"

    out, fenced = [], False
    for line in text.splitlines():
        if FENCE.match(line.lstrip()):
            fenced = not fenced
        out.append(line if fenced else LINK.sub(fix, line))
    return "\n".join(out) + "\n"


def specs_pages() -> None:
    engine = source("buldoz")
    rev = revision("buldoz")
    spec_dir = "docs/specs/m0"
    files = sorted((engine / spec_dir).glob("*.md"))
    names = {f.name for f in files}
    for path in files:
        text = _rewrite_links(path.read_text("utf-8"), spec_dir, names, rev)
        banner = (f'!!! abstract "Specification"\n'
                  f"    Copied from [`{spec_dir}/{path.name}`]({GITHUB}/buldoz/blob/{rev}/{spec_dir}/{path.name}) "
                  f"(engine at `{rev[:12]}`), where it is canonical. Specifications are written for "
                  "implementers: **(proposal)** marks what may still change; ◆ marks the choices most "
                  "worth challenging.\n\n")
        lines = text.split("\n", 1)
        body = lines[0] + "\n\n" + banner + (lines[1] if len(lines) > 1 else "")
        target = "index.md" if path.name == "README.md" else path.name
        write(f"reference/specs/{target}", body, edit=f"{GITHUB}/buldoz/edit/main/{spec_dir}/{path.name}")


cli_page()
aws_types_page()
specs_pages()
