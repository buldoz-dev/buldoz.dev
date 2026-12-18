# buldoz.dev

The documentation site of [Buldoz](https://github.com/buldoz-dev/buldoz),
published at <https://buldoz.dev>. MkDocs + Material for MkDocs, managed
with [uv](https://docs.astral.sh/uv/).

## Build and preview

The generated pages read the three code repositories. Either keep them
checked out next to this one (`../buldoz`, `../buldoz-python`,
`../buldoz-aws`, the default), or fetch them at the pinned revisions:

```sh
sh scripts/fetch-sources.sh             # clones into .sources/ at the revisions in REVS
export BULDOZ_SOURCES=.sources

uv run mkdocs serve                     # http://127.0.0.1:8000, rebuilds on change
uv run mkdocs build --strict            # into site/; any warning (broken link or anchor) fails
```

Recent Material for MkDocs releases print a banner about its successor at every
build; `NO_MKDOCS_2_WARNING=1 DISABLE_MKDOCS_2_WARNING=true` silences it
(CI sets both).

## Layout

| Path | |
|---|---|
| `docs/` | the written pages (Markdown); `docs/CNAME` is the custom domain |
| `mkdocs.yml` | site configuration and navigation |
| `overrides/` | theme overrides: the header logo (`.icons/buldoz/logo.svg`) and the apple-touch icon link (`main.html`); the palette is `docs/stylesheets/extra.css` |
| `scripts/gen_pages.py` | generates pages at build time (mkdocs-gen-files): nothing it writes is committed |
| `scripts/fetch-sources.sh` | checks the code repositories out at the revisions of `REVS` |
| `REVS` | the pinned revision of each code repository |
| `.github/workflows/pages.yml` | builds on pull requests; builds and deploys to GitHub Pages on `main` |

Generated pages:

| Page | From |
|---|---|
| `reference/cli.md` | the engine's argparse parser (`buldoz_engine.cli.build_parser`), imported from the checkout; options without help text take their description from `CURATED` in the script, and a missing one fails the strict build |
| `reference/aws-types.md` | buldoz-aws's native mappings, curated overlays and registry build report |
| `reference/specs/*.md` | the engine's `docs/specs/m0`, copied; links outside the specs point to GitHub at the pinned revision |

## Updating the generated content

Bump a line of `REVS` (for buldoz-python, use the commit the engine pins in
its `BULDOZ_PYTHON_REV`), run `scripts/fetch-sources.sh`, build with
`--strict`, review the diff of the written pages that describe the same
things (getting started, concepts, guides), and commit.

Written pages were checked against the code at the revisions of `REVS`;
command outputs shown in them come from real runs on the engine's fake
cloud or the Floci AWS emulator.
