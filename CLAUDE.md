# CLAUDE.md — working on the 3.6.9 Task Ladder

Read this before you change anything here. It is the context an AI
assistant (or a new contributor) needs and would otherwise have to
guess. Deeper detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## What this is

A verification ladder for one task or one pull request. `ladder.py`
reads a config (`369-ladder.yml`), reads the task's one file, runs
three layers of shell checks, and stamps the task with the rung the
evidence earns (0, 7, 8 or 9), on a markdown **verdict card** and,
with `--json`, as data. On failure it runs the **Diff Analyzer**
(versions of the same file) and may **consult models** (advice only).
`ladder-post.py` turns JSON results into the **369 Task Post**, a
static HTML dashboard.

## The rules that must not break

1. **Standard library only.** No pip installs, no third-party imports,
   in any file. Python 3.8+ syntax.
2. **The stamp is what the evidence earns, never more.** A model's
   answer, the history, or anything recorded by hand never lifts a
   stamp. Only the three layers can.
3. **Honesty labels.** Never print a thing as witnessed when it was
   recorded (history rungs 4–6 are ✎ recorded), never say a layer
   "did not stand" when it was never attempted, never hide a skipped
   step, a missing file, or an unreadable result. Show it with its
   reason. The owner's standing rule: *never omit missing or broken
   data; if it is broken, fix it.*
4. **Fail closed.** A config outside the known shape is refused with
   a line number (exit 2). Never guess what a bad config meant.
5. **Self-test first.** Every real run begins by running the whole
   process on tempfiles (`selftest()`); if it fails, no stamp.
6. **Escape what you print.** Commands, outputs, diffs and model
   answers come from outside. The card uses `_cell`, `_code` and
   `_fence`; the Post uses `html.escape`. Keep it that way.
7. **Caps are rulings:** at most 3 versions, at most 3 different
   models, 300 s per model, 600 s per layer command.

## Files

| File | Role |
|---|---|
| `ladder.py` | The runner. Config parser, naming law (`stem_of`), Diff Analyzer, consultation, self-test, card, JSON. |
| `ladder-circuit.py` | End-to-end circuit: 33 numbered steps through the real CLI on temp fixtures. |
| `ladder-model-test.py` | Behavior harness: one work order past 3 models, stamped blind. |
| `ladder-post.py` | The 369 Task Post: JSON results → one static HTML page. |
| `tests/` | `unittest` unit tests for the inner pieces (parser, naming law, runner failures, card escaping, the Post). |
| `369-ladder.yml` | **This repo's own config** — the ladder judging itself on every PR. Not an example. |
| `examples/369-ladder.example.yml` | The example for other repos. |
| `.github/workflows/369-ladder.yml` | CI: runs the ladder on every PR, one card per PR, job summary, artifact. |

## Commands

```bash
python3 -m unittest discover -s tests -v   # unit tests, ~1 s
python3 ladder-circuit.py                  # full circuit, ~10 s
python3 ladder.py                          # the ladder on this repo (runs both above)
python3 ladder.py --config X.yml --card card.md --json result.json
python3 ladder-post.py result.json more/ -o ladder-post.html
```

Expected here (a cloud sandbox with no `ollama`): circuit **31 passed,
2 skipped** — step 11 (live GitHub fetch) and step 23 (real models)
skip with their reasons printed. On the owner's machine with ollama
and network, all 33 should pass. A skip is reported, never hidden.

## Traps already hit

- **Do not copy the example config over `369-ladder.yml`.** The v7
  release did exactly that (the example points at `docs/claim.txt`,
  which does not exist here), so every PR would have stamped rung 0.
- **Quoting:** `_unquote` removes ONE matching pair of quotes. v7 used
  `strip('"').strip("'")`, which ate a command's own closing quote
  (`"grep -q 'x'"` ran as `grep -q 'x`).
- **Markdown after HTML:** a line right after `</details>` with no
  blank line renders as raw HTML on GitHub. Keep the blank lines.
- The circuit greps the card for exact strings (`Rungs visited: 1, 2`,
  `### Rung N`, `Self-test: PASS` as the first line, `Model
  consultation —`, `not the same file name`). Changing card wording
  means changing the circuit in the same commit.

## How to change things

- A behavior change gets a circuit step (end to end) **and/or** a unit
  test, and the circuit must close before the change ships. Prove a
  new step catches the old bug: `python3 ladder-circuit.py --ladder
  path/to/old/ladder.py` should fail it.
- Bump the version line in the changed file's docstring (`vN,
  YYYY-MM-DD`) and `LADDER_VERSION` in `ladder.py` for runner changes.
  The docstrings record the owner's rulings ("AVS, date"); keep that
  record when you edit around it.
- The owner releases by hand: build, prove the circuit on their
  machine (which has ollama), then commit and push. Release notes go
  in commit messages.

## Vocabulary

- **Rung** — 1 read · 2 diff · 3 triple check · 4 model · 5 retry ·
  6 redo · 7 pass · 8 fail · 9 complete. **Gates** are 3 · 6 · 9.
- **Layers** — evidence, corroboration, consistency: three checks that
  differ in kind. A layer stands when every command in it exits 0.
- **Naming law** — the NUMBER (or ISO date) is the version, the WORDS
  are the name: `claim-v1`, `claim_2`, `1-claim`, `claim-2026-12-04`,
  `claim.txt.bak` are versions of `claim.txt`; `claim-final` is not.
- **Stamp** — the rung on the card. 0 = file unread, 7 = pass,
  8 = fail, 9 = pass plus the completion marker present.
