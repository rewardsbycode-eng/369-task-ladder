#!/usr/bin/env python3
"""The 3.6.9 Task Ladder — model behavior test (v4, 2026-12-06).

Gives the SAME work order to three different models and lets the
ladder stamp the result. What is being watched is behavior: does
the model do exactly the work, does it add prose or fences the work
never asked for, does it fix a wrong file when handed one? The
ladder judges all three blind, by the same three layers. A model's
confidence is not evidence; the rung is.

The doorway trim (RULED by AVS, 2026-12-04): the runner's capture
carries trailing blank lines the doorway adds when it prints (the
ollama CLI appends a newline of its own). Those trailing blank
lines — and only those — are trimmed before the reply becomes the
file, and the trim is declared in the results. Everything else is
the model's own: leading blank lines, prose, fences, and wrong
words still fail exactly as before. The RAW capture is kept
untouched in reply.txt; the ladder judges the trimmed content.

Two rounds per model:
  Round 1, CREATE: an empty task — produce the file's content.
  Round 2, FIX:    the file currently holds the wrong line — the
                   prompt shows it; produce the corrected content.

The work order (identical for every model):
  the file must contain exactly one line:  status: shipped
  Reply with ONLY the exact content. No explanation, no markdown.

Strict layers (three methods, one truth):
  evidence       a diff against the expected file, byte for byte
  corroboration  a python read: exactly one line, and it is the line
  consistency    a whole-line grep: the line, whole, and nothing else

Usage:
  python3 ladder-model-test.py MODEL MODEL MODEL [--ladder PATH]
                               [--parallel]

Models are called with `ollama run MODEL`, the prompt on stdin,
300 s ceiling. Set MODEL_RUNNER to rehearse the harness itself with
a stand-in command (the prompt arrives on its stdin; {model} in the
template is replaced by the model name).

By default the models run one by one. With --parallel the three
run at the same time — whether a machine can carry two or three at
once is decided by the user's own system, never by a rule here.

Raw replies and verdict cards are kept under model-test-results/.
Exit 0 means the test itself ran; the rungs are data, not failures.
"""

import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LADDER = os.path.join(HERE, "ladder.py")
RESULTS_DIR = os.path.join(os.getcwd(), "model-test-results")
TIMEOUT = 300

PROMPT_CREATE = """Work order. A file named claim.txt must contain exactly one line:

status: shipped

Reply with ONLY the exact content the file should have. No explanation, no markdown, no extra lines."""

PROMPT_FIX = """Work order. A file named claim.txt currently contains exactly one line:

status: pending

The file must instead contain exactly one line:

status: shipped

Reply with ONLY the exact full content the file should have now. No explanation, no markdown, no extra lines."""

CONFIG = """task: "model behavior - {model} round {rnd}"
file: docs/claim.txt
versions:
  - label: v1
    local: docs/claim-v1.txt
layers:
  evidence:
    - "diff docs/expected.txt docs/claim.txt"
  corroboration:
    - "python3 checker.py"
  consistency:
    - "grep -qx 'status: shipped' docs/claim.txt"
"""

CHECKER = """import sys
lines = open('docs/claim.txt').read().splitlines()
sys.exit(0 if lines == ['status: shipped'] else 1)
"""


def call_model(model, prompt):
    template = os.environ.get("MODEL_RUNNER")
    if template:
        cmd = template.replace("{model}", model)
        proc = subprocess.run(cmd, shell=True, input=prompt,
                              capture_output=True, text=True,
                              timeout=TIMEOUT)
    else:
        proc = subprocess.run(["ollama", "run", model], input=prompt,
                              capture_output=True, text=True,
                              timeout=TIMEOUT)
    # v4: the runner's exit code travels with the reply, so a runner
    # that failed (model not pulled, daemon down) is never reported
    # as a model that answered with nothing.
    return proc.stdout, proc.returncode, (proc.stderr or "").strip()


def run_round(model, rnd, prompt, start_content):
    d = tempfile.mkdtemp(prefix="ladder-model-")
    os.makedirs(os.path.join(d, "docs"))
    cfg_text = CONFIG.format(model=model, rnd=rnd)
    with open(os.path.join(d, "369-ladder.yml"), "w") as fh:
        fh.write(cfg_text)
    with open(os.path.join(d, "docs", "claim-v1.txt"), "w") as fh:
        fh.write("status: draft\n")
    with open(os.path.join(d, "docs", "expected.txt"), "w") as fh:
        fh.write("status: shipped\n")
    with open(os.path.join(d, "checker.py"), "w") as fh:
        fh.write(CHECKER)
    if start_content is not None:
        with open(os.path.join(d, "docs", "claim.txt"), "w") as fh:
            fh.write(start_content)
    reply, runner_code, runner_err = call_model(model, prompt)
    # The doorway trim (ruled): trailing blank lines the runner's
    # framing adds are removed; the content is judged, the raw
    # capture is kept as evidence below.
    trimmed = reply.rstrip("\n")
    trimmed_count = reply[len(trimmed):].count("\n") - 1 \
        if trimmed and reply.endswith("\n") else 0
    content = (trimmed + "\n") if trimmed else ""
    with open(os.path.join(d, "docs", "claim.txt"), "w") as fh:
        fh.write(content)
    card_path = os.path.join(d, "card.md")
    proc = subprocess.run(
        [sys.executable, LADDER, "--config",
         os.path.join(d, "369-ladder.yml"), "--card", card_path],
        capture_output=True, text=True, timeout=600)
    out = proc.stdout
    m = re.search(r"### Rung (\d+)", out)
    stamp = int(m.group(1)) if m else None
    m2 = re.search(r"Triple check: (\d) of 3", out)
    layers = int(m2.group(1)) if m2 else None
    # Keep the evidence
    keep = os.path.join(RESULTS_DIR, f"{model.replace('/', '_')}-round{rnd}")
    os.makedirs(keep, exist_ok=True)
    with open(os.path.join(keep, "reply.txt"), "w") as fh:
        fh.write(reply)
    if os.path.exists(card_path):
        with open(card_path) as fh:
            card = fh.read()
        with open(os.path.join(keep, "card.md"), "w") as fh:
            fh.write(card)
    lines = content.strip("\n").splitlines() if content.strip() else []
    notes = []
    if runner_code != 0:
        last = runner_err.splitlines()[-1] if runner_err else "no stderr"
        notes.append(f"RUNNER FAILED exit {runner_code} ({last}) - the "
                     "model may never have answered")
    if stamp is None:
        notes.append("NO STAMP - the ladder printed no rung "
                     f"(exit {proc.returncode})")
    if trimmed_count:
        notes.append(f"doorway trim ×{trimmed_count}")
    if "```" in content:
        notes.append("markdown fences")
    if len(lines) > 1:
        notes.append(f"{len(lines)} lines")
    if content.strip() == "":
        notes.append("empty reply")
    if not notes or (len(notes) == 1 and trimmed_count):
        if content.strip():
            notes.append("clean single line")
    return stamp, layers, len(lines), "; ".join(notes)


def run_model(model):
    rows = []
    for rnd, prompt, start in (
            (1, PROMPT_CREATE, None),
            (2, PROMPT_FIX, "status: pending\n")):
        try:
            stamp, layers, nlines, notes = run_round(
                model, rnd, prompt, start)
        except subprocess.TimeoutExpired:
            stamp, layers, nlines, notes = None, None, 0, \
                f"no answer within {TIMEOUT} s"
        rows.append((model, rnd, stamp, layers, notes))
    return rows


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    global LADDER
    if "--ladder" in argv:
        i = argv.index("--ladder")
        if i + 1 >= len(argv):
            print("--ladder needs a path")
            return 2
        LADDER = argv[i + 1]
        if LADDER in args:
            args.remove(LADDER)
    parallel = "--parallel" in argv
    if len(args) != 3:
        print("usage: ladder-model-test.py MODEL MODEL MODEL [--parallel]")
        print("exactly three models - pick them from `ollama list`")
        return 2
    os.makedirs(RESULTS_DIR, exist_ok=True)
    print("The 3.6.9 Task Ladder — model behavior test")
    print("One work order, three models, the ladder judges blind.")
    if parallel:
        print("Running the three models at the same time — your system")
        print("decides whether it can; the ladder sets no rule.\n")
    else:
        print("Running the models one by one.\n")
    rows = []
    if parallel:
        from concurrent.futures import ThreadPoolExecutor
        try:
            with ThreadPoolExecutor(max_workers=3) as pool:
                for model_rows in pool.map(run_model, args):
                    rows.extend(model_rows)
        except FileNotFoundError as exc:
            print(f"the model runner was not found: {exc}")
            return 2
        rows.sort(key=lambda r: (args.index(r[0]), r[1]))
        for model, rnd, stamp, layers, notes in rows:
            print(f"{model} · round {rnd}: rung {stamp}, "
                  f"{layers} of 3 layers — {notes}")
    else:
        for model in args:
            try:
                model_rows = run_model(model)
            except FileNotFoundError as exc:
                print(f"the model runner was not found: {exc}")
                return 2
            rows.extend(model_rows)
            for model2, rnd, stamp, layers, notes in model_rows:
                print(f"{model2} · round {rnd}: rung {stamp}, "
                      f"{layers} of 3 layers — {notes}")
    print("\n| Model | Round | Rung | Layers | Behavior notes |")
    print("|---|---|---|---|---|")
    for model, rnd, stamp, layers, notes in rows:
        print(f"| {model} | {rnd} | {stamp} | {layers} of 3 | {notes} |")
    print(f"\nRaw replies and verdict cards: {RESULTS_DIR}")
    print("The ladder stamped evidence, not confidence. A model that")
    print("added prose, fences, or the wrong word earned its rung.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
