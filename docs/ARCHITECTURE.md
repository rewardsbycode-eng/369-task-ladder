# Architecture — the 3.6.9 Task Ladder (v8, 2026-12-06)

How the pieces fit, the data that flows between them, and the exact
config grammar. For the rules and traps, read [CLAUDE.md](../CLAUDE.md)
first.

## One run, start to finish

```
ladder.py main()
 ├─ parse args            --config --card --json --init --no-selftest --no-models
 ├─ parse_config(text)    fixed grammar; refuses anything else (exit 2)
 ├─ selftest()            4 quadrants on tempfiles through run_task(); fail → exit 2
 ├─ run_task(cfg, base)   the ladder itself, returns a result dict
 │   ├─ rung 1  read cfg.file                       (unreadable → stamp 0)
 │   ├─ history rungs 4–6 recorded from the config  (never witnessed)
 │   ├─ rung 3  run all three layers, every command (run_command, 600 s cap)
 │   ├─ rung 2  only on failure: Diff Analyzer over versions + working copy
 │   ├─ rung 4  only on failure and models named: consult_model() per model
 │   └─ stamp   0 unread · 8 any layer fell · 9 all stood + marker · 7 all stood
 ├─ render_card()         markdown card (printed, and --card PATH)
 └─ result_data()         the same run as JSON (--json PATH)

ladder-post.py            many JSON results → one static HTML page
```

Exit codes of `ladder.py`: **0** all three layers stood and the file
was read · **1** anything else that produced a card · **2** refused
before stamping (bad args, bad config, failed self-test).

## The result dict (`run_task`)

| Key | Meaning |
|---|---|
| `stamp` | 0, 7, 8 or 9 |
| `visited` | rungs reached, witnessed and recorded together (the card's "Rungs visited" line) |
| `witnessed` | rungs the runner itself saw happen |
| `recorded` | rungs carried from `history:` (4, 5, 6) |
| `attempted` | whether the layers ran at all (false when rung 1 failed) |
| `layer_results` | `{layer: (stood, [(cmd, exit, output, seconds), ...])}` |
| `failed_layer` | first layer that fell, or None |
| `layers_stood` | 0–3 |
| `diff_sections` | `[(title, diff text, changed line count)]` |
| `consultations` | `[(model, answer or None, error or None)]` |
| `notes` | plain sentences printed under the card |
| `read_ok` | rung 1 earned |

## The JSON result (`--json`)

The input of the 369 Task Post, and a machine-readable record for any
tool that reads a run. Top-level keys: `ladder_version`,
`generated_at` (UTC ISO), `task`, `file`, `stamp`, `stamp_words`,
`exit_code`, `layers_stood`, `rungs_visited`, `rungs_witnessed`,
`rungs_recorded`, `selftest`, `duration_seconds`, `layers`, `diffs`,
`consultations`, `notes`.

Each entry of `layers`: `name`, `title`, `status` (`stood` ·
`did_not_stand` · `not_attempted`), `limit`, and `commands`, each with
`command`, `exit`, `seconds`, `output_tail` (last 2000 chars). A layer
that was never attempted lists its commands with `null` exit, seconds
and output — present, and plainly not run.

## Config grammar (`369-ladder.yml`)

A fixed YAML subset, parsed by hand (no PyYAML: standard library
only). Spaces only, never tabs. Comments are whole lines starting with
`#`, or ` # ...` after an unquoted scalar (never after a command).

```yaml
task: "Name"                  # required, non-empty
file: path/to/file            # required, non-empty, relative to the config
complete_marker: COMPLETE     # optional: present after a pass → rung 9
models_together: false        # optional: true or false only
versions:                     # optional, at most 3
  - label: v1                 # unique per version
    local: path/claim-v1.txt  # exactly ONE of local / git / github
  - label: v2
    git: HEAD~1
  - label: v3
    github: owner/repo@ref
models:                       # optional, at most 3, all different
  - llama3.1:8b
history:                      # optional: model_consulted, retry, redo
  - retry
layers:                       # required: all three, each non-empty
  evidence:
    - "command"
  corroboration:
    - "command"
  consistency:
    - "command"
```

Any key, section or layer given twice is refused. A quoted value loses
exactly one matching pair of quotes (`\"` and `\\` escape inside
double quotes, `''` inside single quotes).

## The Diff Analyzer's naming law (`stem_of`)

A local version is accepted only if its stem and extension match the
working file's after stripping one version key: a number or ISO date
at the end (`-v1`, `_v02`, `3`, `-2026-12-04`, `_20261205`), a number
at the front (`1-`, `v1_`), or a tool-made suffix after the extension
(`.bak`, `.old`, `.orig`, `.~1~`, `~`). A word is never a version key.
git and github versions read the same path at another ref, so they
need no name check.

## The 369 Task Post (`ladder-post.py`)

Reads JSON results (files or directories of `*.json`), and writes one
self-contained HTML page: summary tiles (tasks, complete, pass, fail,
not started, unreadable), then a panel per task — failures and
unreadables first. A file that is not readable or not a ladder result
gets its own "Unreadable" panel with the reason, and the Post exits 1
so the gap is noticed. No scripts, no network: it opens from disk and
honours light and dark mode.

## CI (`.github/workflows/369-ladder.yml`)

On every `pull_request`: checkout with full history → run the ladder
(`--card`, `--json`) → card to the job summary → build the Post →
upload card, JSON and Post as the `ladder-result` artifact → post or
update one card comment per PR (same-repo PRs only; a fork's token is
read-only). The check's pass/fail is the ladder's exit code.

## Not built yet

- The **file viewer** (files the stamp was earned on, side by side,
  read-only) named in the README's family section, with its own copy
  of the naming law. It does not exist in this repo.
- The Post renders the results it is given; it does not yet collect
  results across PRs or runs by itself (CI uploads one per run).

## Planned direction (recorded by the owner 2026-12-05, not authorized to build)

A **no-model deterministic mode**: the user brings a file, no model
produces anything, the layers judge it, with built-in presets for a
Python syntax check and a Python file diff beside the task's own
commands. Consultation stays optional, on failure, advice only. It is
sequenced after the runner v1.1 verdict run; do not build it until
the owner says so. What already supports it in v8: the Diff Analyzer
is `difflib`, layers can be `python3 -m py_compile ...`, the pass path
needs no model, and `--no-models` declares a model-free run. Keep
those intact.

Open beside it: whether 3690 becomes the dashboard server's default
port. There is no server in this repo (the "runner workspace" lives
elsewhere); `ladder-post.py` writes a static file and binds no port.
