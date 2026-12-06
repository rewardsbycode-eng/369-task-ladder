# The 3.6.9 Task Ladder

A verification ladder for one task or one pull request. The work
carries a rung — a stamp that says how far its checking has actually
gone — and the rung is earned, act by act:

1. Read 1 file
2. Diff the 2 files
3. Triple check the work at hand
4. Ask a model for help with 1–3
5. Retry
6. Redo steps 1–4
7. Pass
8. Fail, due to error or syntax
9. Task complete

The gates are **3 · 6 · 9**: the triple check, the completed redo,
the completed task.

## Every run begins with a self-test

Before the ladder stamps real work, it creates tempfiles and runs
the whole process on them — the four quadrants: pass and fail, with
a model and without. The verdict must follow the evidence in the
temp world before it may speak about the real one. If the self-test
fails, the ladder refuses to stamp anything. The card carries the
self-test's line; `--no-selftest` skips it, and the card says that
instead.

`ladder-circuit.py` runs the full external circuit — thirty-three
steps through the real runner, the four quadrants plus the guards
(name refusal, the version cap, the missing file, git and GitHub
versions, the self-test itself, and the consultation road), the
naming law's costumes (trailing, front, dated, and tool-made
copies, with a word-label refused), the v8 hardening (quoted
commands keep their quotes, the JSON result, a duplicate key
refused, unattempted layers named, the card escaping what it
prints) — **and
model runs**: the behavior harness is exercised inside the circuit,
first with stand-in responders (exact, doorway-framed, and chatty —
the chatty one must be caught at rung 8), then, where models live,
with the three smallest real models in `ollama list`, both rounds,
stamped blind. The real-model step skips cleanly, with its reason
printed, on a machine with no models. The circuit closes only when
every step behaves.

## How a run flows

The ladder stamps **one task** carrying **one file** — one is the
default — and every rung is an act inside it.

- **Pass path:** read (1) → triple check (3) → pass (7) → complete
  (9, when the completion marker is present).
- **Fail path:** read (1) → the triple check is attempted and a layer
  falls → **the Diff Analyzer (2)** → fail (8), with the diffs on the
  card.

## The Diff Analyzer

The diff is failure's instrument: nothing failed, no diff is made.
When it runs, it compares **versions of the same file** — the same
name only; any other name is refused, because a diff across different
names is not a diff. **Three files at most.** What makes two names
versions of one file is the documented standard: **the number is the
version, the words are the name.** A version key is a number — or an
ISO date — worn at either end of the name: `claim-v1.txt`,
`claim_v2.txt`, `claim2.txt`, `claim-2026-12-04.txt` and
`1-claim.txt` are all versions of `claim.txt`, and tool-made earlier
copies count too (`claim.txt.bak`, `claim.txt.~1~`). A word is never
a version: `claim-final.txt` is a different file, not a version of
`claim.txt`. Each version names one source, and sources may mix
freely:

- **local** — a version-named copy on disk (`claim-v1.txt`)
- **git** — a ref in the local repository (`HEAD~1`, a branch, a tag)
- **github** — `owner/repo@ref` on GitHub

A local file can be diffed against the same file in GitHub. The
working copy joins the chain as the newest version, and the card
shows the change step by step: v1 → v2, v2 → the working copy.

## Consultation — rung 4, made live (v5)

On a failure, the ladder may consult models — **up to 3 different
models**, named under `models:` in the config. One by one is the
base pattern: the failure is analyzed once per model, and the round
may repeat. Two at the same time are allowed; three at the same
time only if the hardware carries it — **the tool sets no rule for
that; the system decides.** Set `models_together: true` to ask in
parallel. Models are called through `ollama run` (the `MODEL_RUNNER`
environment variable overrides the command template), with a
300-second ceiling per model.

Consultation is **advice only**. Each answer is printed on the card
under its model's name, and the card states plainly that the stamp
is unchanged by it: a model can explain a failure, but only the
layers can lift it. `--no-models` skips consultation, and the card
declares the skip.

## The triple check

Rung 3 is a triple check in three layers that differ in kind:
**authoritative evidence** (the claims against the source of record),
**independent corroboration** (the same claims by a separate method),
and a **final consistency check** (the parts read against each other).
Rungs 4–6 are acts a worker performs — asking a model, retrying,
redoing. The runner cannot witness them; the config's history records
them and the card carries them, labelled as recorded.

## The pieces

- `369-ladder.yml` — **this repo's own config**: the ladder judges
  its own house on every pull request (compile, unit tests, the full
  circuit). It is not the example.
- `examples/369-ladder.example.yml` — the example config for your
  repo: the task, the one file, its versions, the models to consult
  on failure, and the commands that make each layer stand or fall.
  Copy it to your repo root as `369-ladder.yml`.
  `python3 ladder.py --init` writes a starter config and never
  overwrites an existing one.
- `ladder.py` — the runner. Python 3, standard library only. It
  reads, runs the three layers, runs the Diff Analyzer on failure,
  consults the configured models, writes the verdict card
  (`--card PATH`) and the result as data (`--json PATH`), and exits
  0 only when all three layers stand.
- `ladder-post.py` — **the 369 Task Post**, the dashboard: JSON
  results in, one static HTML page out, every task with its rung.
- `ladder-model-test.py` — the behavior harness: the same work order
  past three models, stamped blind by the ladder. Trailing blank
  lines from the runner's doorway are trimmed and the trim is
  declared; the model's own content is judged strictly. A runner that
  failed is named as a runner failure, never as an empty answer.
- `tests/` — unit tests for the inner pieces:
  `python3 -m unittest discover -s tests -v`.
- `.github/workflows/369-ladder.yml` — the GitHub Actions workflow:
  runs the ladder on every pull request, with the full history
  checked out so git versions can be reached, keeps one verdict card
  per PR updated in place, writes the card to the job summary, and
  uploads the card, the JSON and the Post as the `ladder-result`
  artifact.
- `CLAUDE.md` and `docs/ARCHITECTURE.md` — the context for anyone,
  person or AI assistant, who works on the ladder: the rules that
  must not break, the data shapes, the config grammar, the traps
  already hit.

## The card, v8

The card opens with the stamp, then the nine rungs in one row, each
mark honest about its source: ✔ witnessed by the runner, ✎ recorded
in the config's history (not witnessed), ◆ the stamp, — not reached.
Each command shows its exit code and how long it took. When the file
cannot be read, the layers say **NOT ATTEMPTED** with their commands
listed as not run, never "did not stand". Everything printed from
outside (commands, outputs, diffs, model answers) is escaped or
fenced, so a pipe or a ``` in an output cannot break the card.

## The 369 Task Post

```bash
python3 ladder.py --json results/my-task.json
python3 ladder-post.py results/ -o ladder-post.html
```

Summary tiles (tasks, complete, pass, fail, not started, unreadable),
then one panel per task, failures first: the rung strip, the layers
and their commands with exit codes and timings, the notes, and the
diffs and model consultations folded away. A result file that cannot
be read is not skipped: it stands on the Post as **Unreadable** with
its reason, and the Post exits 1. No scripts and no network; it opens
from disk, in light or dark mode.

## The family

The ladder goes in hand with a **file viewer** — the files the stamp
was earned on, side by side, read-only — and the **369 Task Post**, a
dashboard where every task stands with its rung. The Post now lives
here as `ladder-post.py`; the file viewer is not built yet.

## What a verdict does not claim

Each layer's limit is printed on the card beside what it proves.
A standing ladder proves the checks in the config ran and passed;
it does not prove the config's checks were the right ones. A model's
consultation proves a model said it; it does not prove the model
was right.
