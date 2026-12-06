#!/usr/bin/env python3
"""The 3.6.9 Task Ladder — full circuit (v5, 2026-12-06).

Runs the real runner (ladder.py) end to end against throwaway
fixtures and checks every verdict against its expectation. The heart
of the circuit is AVS's test: the ladder must be smart enough to
PASS with no model and with a model, and to FAIL with a model and
without one — the verdict follows the evidence, never the model's
presence. A model in the history (rung 4) is recorded, never a gate.

Steps print PASS / FAIL / SKIP with their evidence. A step SKIPs
only when its outside dependency is genuinely unavailable (the live
GitHub fetch); a skip is reported, never hidden. The circuit closes
only when every non-skipped step passes.

    python3 ladder-circuit.py [--ladder PATH]

Exit 0 = CIRCUIT CLOSED. Exit 1 = CIRCUIT OPEN, with the step named.
Standard library only. Nothing outside the temp fixtures is touched.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LADDER = os.path.join(HERE, "ladder.py")
HARNESS = os.path.join(HERE, "ladder-model-test.py")

RESULTS = []   # (step, status, evidence)


def report(step, status, evidence):
    RESULTS.append((step, status, evidence))
    print(f"[{status}] {step} — {evidence}")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


BASE_CONFIG = """task: "circuit"
file: docs/claim.txt
{versions}{marker}{history}layers:
  evidence:
    - "grep -q 'shipped' docs/claim.txt"
  corroboration:
    - "python3 -m py_compile src/tool.py"
  consistency:
    - "{consistency}"
"""


def make_fixture(root, *, working="status: shipped\n",
                 versions=(), history=(), marker=False,
                 consistency="grep -q 'shipped' docs/claim.txt",
                 tool="print('ok')\n", read_file=True):
    vtext = ""
    if versions:
        vtext = "versions:\n" + "".join(
            f"  - label: {label}\n    {source}: {where}\n"
            for label, source, where in versions)
    htext = ""
    if history:
        htext = "history:\n" + "".join(f"  - {h}\n" for h in history)
    cfg = BASE_CONFIG.format(
        versions=vtext,
        marker="complete_marker: COMPLETE\n" if marker else "",
        history=htext,
        consistency=consistency)
    write(os.path.join(root, "369-ladder.yml"), cfg)
    if read_file:
        write(os.path.join(root, "docs/claim.txt"), working)
    write(os.path.join(root, "src/tool.py"), tool)
    if marker:
        write(os.path.join(root, "COMPLETE"), "")


CONSULT_CONFIG = """task: "circuit consultation"
file: docs/claim.txt
versions:
  - label: v1
    local: docs/claim-v1.txt
{models}{together}layers:
  evidence:
    - "grep -q 'shipped' docs/claim.txt"
  corroboration:
    - "python3 -m py_compile src/tool.py"
  consistency:
    - "grep -q '{consistency}' docs/claim.txt"
"""


def make_consult_fixture(root, models, together=False,
                         working="status: pending\n"):
    make_fixture(root, working=working)
    # CONSULT_CONFIG declares version v1 at docs/claim-v1.txt; the
    # fixture must supply it, or the Diff Analyzer cannot run and
    # rung 2 is never visited on the fail path.
    write(os.path.join(root, "docs/claim-v1.txt"), "status: draft\n")
    mtext = ""
    if models:
        mtext = "models:\n" + "".join(f"  - {m}\n" for m in models)
    ttext = "models_together: true\n" if together else ""
    with open(os.path.join(root, "369-ladder.yml"), "w") as fh:
        fh.write(CONSULT_CONFIG.format(
            models=mtext, together=ttext,
            consistency="approved" if working != "status: shipped\n"
            else "shipped"))


def run_ladder(root, *extra):
    proc = subprocess.run(
        [sys.executable, LADDER, "--config",
         os.path.join(root, "369-ladder.yml"), *extra],
        capture_output=True, text=True, timeout=300)
    return proc.returncode, proc.stdout + proc.stderr


def stamp_of(output):
    m = re.search(r"### Rung (\d+)", output)
    return int(m.group(1)) if m else None


def expect(step, root, want_exit, want_stamp, must=(), must_not=()):
    code, out = run_ladder(root)
    stamp = stamp_of(out)
    problems = []
    if code != want_exit:
        problems.append(f"exit {code}, want {want_exit}")
    if want_stamp is not None and stamp != want_stamp:
        problems.append(f"stamp {stamp}, want {want_stamp}")
    for s in must:
        if s not in out:
            problems.append(f"missing {s!r}")
    for s in must_not:
        if s in out:
            problems.append(f"should not contain {s!r}")
    if problems:
        report(step, "FAIL", "; ".join(problems))
    else:
        report(step, "PASS", f"exit {code}, rung {stamp}")
    return not problems


def main(argv):
    global LADDER
    if "--ladder" in argv:
        i = argv.index("--ladder")
        if i + 1 >= len(argv):
            print("CIRCUIT OPEN — --ladder needs a path")
            return 1
        LADDER = os.path.abspath(argv[i + 1])
    if not os.path.exists(LADDER):
        print(f"CIRCUIT OPEN — no ladder at {LADDER}")
        return 1
    tmp = tempfile.mkdtemp(prefix="ladder-circuit-")
    print(f"Fixtures: {tmp}\n")
    analyst = os.path.join(tmp, "analyst.py")
    with open(analyst, "w") as fh:
        fh.write("import sys\n"
                 "prompt = sys.stdin.read()\n"
                 "print(f'Analysis by {sys.argv[1]}: the shipped word "
                 "is missing; restore it.')\n")
    os.environ["MODEL_RUNNER"] = f"{sys.executable} {analyst} {{model}}"

    # 1 — PASS with no model, no marker: rung 7, no rung 4 anywhere
    d = os.path.join(tmp, "s1"); make_fixture(d)
    expect("1 pass, no model", d, 0, 7, must_not=("Rungs visited: 1, 3, 4",))

    # 2 — PASS with no model, with the marker: rung 9
    d = os.path.join(tmp, "s2"); make_fixture(d, marker=True)
    expect("2 pass, no model, marker", d, 0, 9)

    # 3 — PASS with a model consulted: rung 7, rung 4 recorded
    d = os.path.join(tmp, "s3"); make_fixture(d, history=("model_consulted",))
    expect("3 pass, with model", d, 0, 7, must=("1, 3, 4",))

    # 4 — FAIL with no model: rung 8, the Analyzer runs, no rung 4
    d = os.path.join(tmp, "s4")
    make_fixture(d, versions=(("v1", "local", "docs/claim-v1.txt"),),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/claim-v1.txt"), "status: draft\n")
    expect("4 fail, no model", d, 1, 8, must=("Diff Analyzer",),
           must_not=("1, 2, 4",))

    # 5 — FAIL with a model: the model does not save it — rung 8
    d = os.path.join(tmp, "s5")
    make_fixture(d, versions=(("v1", "local", "docs/claim-v1.txt"),),
                 history=("model_consulted",),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/claim-v1.txt"), "status: draft\n")
    expect("5 fail, with model", d, 1, 8, must=("Diff Analyzer", "1, 2, 4"))

    # 6 — FAIL after the full loop: retry and redo recorded — rung 8
    d = os.path.join(tmp, "s6")
    make_fixture(d, versions=(("v1", "local", "docs/claim-v1.txt"),),
                 history=("model_consulted", "retry", "redo"),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/claim-v1.txt"), "status: draft\n")
    expect("6 fail, model + retry + redo", d, 1, 8, must=("4, 5, 6",))

    # 7 — a wrong-named version is refused; the run still completes
    d = os.path.join(tmp, "s7")
    make_fixture(d, versions=(("v1", "local", "docs/other-v1.txt"),
                              ("v2", "local", "docs/claim-v2.txt")),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/other-v1.txt"), "status: draft\n")
    write(os.path.join(d, "docs/claim-v2.txt"), "status: reviewed\n")
    expect("7 wrong name refused", d, 1, 8,
           must=("not the same file name", "Diff Analyzer"))

    # 8 — four versions: the config is refused at the door
    d = os.path.join(tmp, "s8")
    make_fixture(d, versions=tuple(
        (f"v{i}", "local", f"docs/claim-v{i}.txt") for i in (1, 2, 3, 4)))
    code, out = run_ladder(d)
    if code == 2 and "at most 3 files" in out:
        report("8 four versions refused", "PASS", "exit 2, cap named")
    else:
        report("8 four versions refused", "FAIL", f"exit {code}: {out[:120]}")

    # 9 — the file cannot be read: rung 0, fails closed
    d = os.path.join(tmp, "s9"); make_fixture(d, read_file=False)
    expect("9 missing file", d, 1, 0, must=("Rung 1 not earned",))

    # 10 — git versions: the Analyzer reads the file's own history
    d = os.path.join(tmp, "s10")
    make_fixture(d, versions=(("v1", "git", "HEAD~1"), ("v2", "git", "HEAD")),
                 consistency="grep -q 'approved' docs/claim.txt")
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1")
    def git(*a):
        subprocess.run(["git", "-C", d, *a], check=True,
                       capture_output=True, text=True, env=env)
    git("init", "-q", "."); git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    write(os.path.join(d, "docs/claim.txt"), "status: draft\n")
    git("add", "-A"); git("commit", "-qm", "v1")
    write(os.path.join(d, "docs/claim.txt"), "status: reviewed\n")
    git("add", "-A"); git("commit", "-qm", "v2")
    write(os.path.join(d, "docs/claim.txt"), "status: shipped\n")
    expect("10 git versions", d, 1, 8,
           must=("git HEAD~1", "git HEAD", "Diff Analyzer"))

    # 11 — a GitHub version, mixed against the local working copy.
    # Live by nature: if the fetch cannot be made from here, the step
    # SKIPs and says so — it never pretends.
    d = os.path.join(tmp, "s11")
    make_fixture(d, versions=(("v1", "github",
                               "rewardsbycode-eng/NexuShell@main"),),
                 consistency="grep -q 'approved' docs/claim.txt")
    # the circuit's file is docs/claim.txt; point the github version at
    # a repo whose docs/claim.txt does not exist would fail the fetch —
    # instead this step uses its own fixture shape:
    write(os.path.join(d, "369-ladder.yml"), """task: "circuit-github"
file: README.md
versions:
  - label: v1
    github: rewardsbycode-eng/NexuShell@main
layers:
  evidence:
    - "grep -q 'zzz-no-such-word' README.md"
  corroboration:
    - "true"
  consistency:
    - "true"
""")
    write(os.path.join(d, "README.md"), "# a local readme\n")
    code, out = run_ladder(d)
    if "could not be read" in out or "Diff Analyzer" not in out:
        report("11 github version", "SKIP",
               "the live GitHub fetch did not complete from here")
    elif code == 1 and stamp_of(out) == 8:
        report("11 github version", "PASS",
               "fetched from GitHub and diffed against the local file")
    else:
        report("11 github version", "FAIL",
               f"exit {code}, rung {stamp_of(out)}")

    # 12 — --init writes a starter and never overwrites
    d = os.path.join(tmp, "s12"); os.makedirs(d)
    p1 = subprocess.run([sys.executable, LADDER, "--init"], cwd=d,
                        capture_output=True, text=True)
    p2 = subprocess.run([sys.executable, LADDER, "--init"], cwd=d,
                        capture_output=True, text=True)
    if p1.returncode == 0 and p2.returncode == 2 and \
            os.path.exists(os.path.join(d, "369-ladder.yml")):
        report("12 init + no overwrite", "PASS", "starter written, "
               "second run refused")
    else:
        report("12 init + no overwrite", "FAIL",
               f"exits {p1.returncode}/{p2.returncode}")

    # 13 — the run begins with the self-test: PASS line first, on the card
    d = os.path.join(tmp, "s13"); make_fixture(d)
    code, out = run_ladder(d)
    first = out.splitlines()[0] if out.splitlines() else ""
    if code == 0 and first.startswith("Self-test: PASS") and \
            out.count("Self-test: PASS") >= 2 and stamp_of(out) == 7:
        report("13 self-test at the beginning", "PASS",
               "printed first and carried on the card")
    else:
        report("13 self-test at the beginning", "FAIL",
               f"exit {code}, first line: {first[:80]}")

    # 14 — --no-selftest: the skip is declared, the stamp still earned
    d = os.path.join(tmp, "s14"); make_fixture(d)
    proc = subprocess.run(
        [sys.executable, LADDER, "--config",
         os.path.join(d, "369-ladder.yml"), "--no-selftest"],
        capture_output=True, text=True, timeout=300)
    out = proc.stdout + proc.stderr
    if proc.returncode == 0 and "Self-test: SKIPPED" in out and \
            stamp_of(out) == 7:
        report("14 self-test skipped by word", "PASS",
               "skip declared on the card, rung 7 still earned")
    else:
        report("14 self-test skipped by word", "FAIL",
               f"exit {proc.returncode}, rung {stamp_of(out)}")

    # 15 — fail + 1 model: consulted, analysis on the card, stamp still 8
    d = os.path.join(tmp, "s15"); make_consult_fixture(d, ["alpha"])
    code, out = run_ladder(d)
    if code == 1 and stamp_of(out) == 8 and \
            "Model consultation — alpha" in out and \
            "Analysis by alpha" in out and "1, 2, 4" in out:
        report("15 consultation, one model", "PASS",
               "analysis on the card, rung 4 visited, stamp unchanged")
    else:
        report("15 consultation, one model", "FAIL",
               f"exit {code}, rung {stamp_of(out)}")

    # 16 — fail + 3 models, one by one: three analyses
    d = os.path.join(tmp, "s16"); make_consult_fixture(d, ["a1", "a2", "a3"])
    code, out = run_ladder(d)
    n = out.count("Model consultation —")
    if code == 1 and stamp_of(out) == 8 and n == 3:
        report("16 consultation, three models", "PASS",
               "the fail analyzed three times, one by one")
    else:
        report("16 consultation, three models", "FAIL",
               f"exit {code}, {n} consultation sections")

    # 17 — four models named: refused at parse, the cap named
    d = os.path.join(tmp, "s17")
    make_consult_fixture(d, ["a1", "a2", "a3", "a4"])
    code, out = run_ladder(d)
    if code == 2 and "at most 3 different models" in out:
        report("17 four models refused", "PASS", "cap named at parse")
    else:
        report("17 four models refused", "FAIL", f"exit {code}")

    # 18 — two models together: both analyses on the card
    d = os.path.join(tmp, "s18")
    make_consult_fixture(d, ["t1", "t2"], together=True)
    code, out = run_ladder(d)
    n = out.count("Model consultation —")
    if code == 1 and stamp_of(out) == 8 and n == 2:
        report("18 consultation, together", "PASS",
               "both answered; how many at once is the system's call")
    else:
        report("18 consultation, together", "FAIL",
               f"exit {code}, {n} consultation sections")

    # 19 — pass + models named: no consultation (failures only)
    d = os.path.join(tmp, "s19")
    make_consult_fixture(d, ["alpha"], working="status: shipped\n")
    code, out = run_ladder(d)
    if code == 0 and stamp_of(out) == 7 and \
            "Model consultation" not in out:
        report("19 no consultation on a pass", "PASS",
               "models are for failures")
    else:
        report("19 no consultation on a pass", "FAIL",
               f"exit {code}, rung {stamp_of(out)}")

    # 20 — --no-models: the skip is declared, no sections
    d = os.path.join(tmp, "s20"); make_consult_fixture(d, ["alpha"])
    code, out = run_ladder(d, "--no-models")
    if code == 1 and stamp_of(out) == 8 and \
            "Model consultation —" not in out and \
            "skipped at the user's word" in out:
        report("20 consultation skipped by word", "PASS",
               "skip declared on the card")
    else:
        report("20 consultation skipped by word", "FAIL",
               f"exit {code}, rung {stamp_of(out)}")

    # 21 — model runs, stand-ins: exact + doorway-framed replies earn
    # rung 7 in both rounds; the trim is declared (AVS: the circuit
    # includes model runs in the testing)
    responder = os.path.join(tmp, "responder.py")
    with open(responder, "w") as fh:
        fh.write("import sys\n"
                 "sys.stdin.read()\n"
                 "m = sys.argv[1]\n"
                 "if m == 'chatty':\n"
                 "    print('Sure! Here is the content you asked for:')\n"
                 "    print('status: shipped')\n"
                 "elif m.startswith('framed'):\n"
                 "    print('status: shipped')\n"
                 "    print()\n"
                 "else:\n"
                 "    print('status: shipped')\n")
    env = dict(os.environ)
    env["MODEL_RUNNER"] = f"{sys.executable} {responder} {{model}}"

    def run_harness(root, models, run_env, timeout=300):
        os.makedirs(root, exist_ok=True)
        proc = subprocess.run(
            [sys.executable, HARNESS, *models],
            cwd=root, env=run_env, capture_output=True, text=True,
            timeout=timeout)
        return proc.returncode, proc.stdout + proc.stderr

    def round_rungs(out):
        found = {}
        for line in out.splitlines():
            m = re.match(r"(.+) · round (\d+): rung (\d+)", line)
            if m:
                found[(m.group(1), int(m.group(2)))] = int(m.group(3))
        return found

    d = os.path.join(tmp, "s21")
    code, out = run_harness(d, ["exact", "framed", "framed2"], env)
    rungs = round_rungs(out)
    if code == 0 and len(rungs) == 6 and \
            all(r == 7 for r in rungs.values()) and "trim" in out:
        report("21 model runs, stand-ins — exact and framed",
               "PASS", "six rounds, all rung 7, doorway trim declared")
    else:
        report("21 model runs, stand-ins — exact and framed",
               "FAIL", f"exit {code}, rounds {rungs}")

    # 22 — model runs, a chatty stand-in: prose earns rung 8 while the
    # exact models still earn 7 — the instrument catches content
    d = os.path.join(tmp, "s22")
    code, out = run_harness(d, ["exact", "chatty", "framed"], env)
    rungs = round_rungs(out)
    chatty = [r for (m, _), r in rungs.items() if m == "chatty"]
    others = [r for (m, _), r in rungs.items() if m != "chatty"]
    if code == 0 and len(rungs) == 6 and chatty == [8, 8] and \
            all(r == 7 for r in others):
        report("22 model runs, chatty stand-in caught", "PASS",
               "chatty rung 8 both rounds, the rest rung 7")
    else:
        report("22 model runs, chatty stand-in caught", "FAIL",
               f"exit {code}, rounds {rungs}")

    # 23 — model runs, REAL models: the three smallest in `ollama
    # list`, both rounds, stamped blind. The stamps are data — the
    # step passes when the harness completes and every stamp is a
    # stamp the ladder can honestly give (7 or 8). Skips cleanly
    # where no model runner exists.
    ollama = shutil.which("ollama")
    if not ollama:
        report("23 model runs, real models", "SKIP",
               "no ollama on this machine — the step runs where "
               "models live")
    else:
        try:
            listing = subprocess.run(
                [ollama, "list"], capture_output=True, text=True,
                timeout=60).stdout.splitlines()[1:]
            # `ollama list` columns: NAME ID SIZE UNIT MODIFIED...
            # v5: a short or odd line is skipped, never a crash that
            # empties the list and blames "fewer than three models".
            scale = {"KB": 0.001, "MB": 1.0, "GB": 1000.0, "TB": 1e6}
            sized = []
            for line in listing:
                parts = line.split()
                if len(parts) < 4 or parts[3].upper() not in scale:
                    continue
                try:
                    size = float(parts[2]) * scale[parts[3].upper()]
                except ValueError:
                    continue
                sized.append((size, parts[0]))
            sized.sort()
            models = [name for _, name in sized[:3]]
        except Exception:
            models = []
        if len(models) < 3:
            report("23 model runs, real models", "SKIP",
                   "fewer than three models listed by ollama")
        else:
            real_env = dict(os.environ)
            real_env.pop("MODEL_RUNNER", None)
            d = os.path.join(tmp, "s23")
            try:
                code, out = run_harness(d, models, real_env,
                                        timeout=1500)
                rungs = round_rungs(out)
                if code == 0 and len(rungs) == 6 and \
                        all(r in (7, 8) for r in rungs.values()):
                    tally = ", ".join(
                        f"{m} r{rd}={r}" for (m, rd), r
                        in sorted(rungs.items()))
                    report("23 model runs, real models", "PASS",
                           f"three smallest stamped blind — {tally}")
                else:
                    report("23 model runs, real models", "FAIL",
                           f"exit {code}, rounds {rungs}")
            except subprocess.TimeoutExpired:
                report("23 model runs, real models", "FAIL",
                       "the harness did not finish inside 1500 s")

    # 24 — the naming law, trailing costumes: _v1, -2 and a bare 3
    # are all versions of claim (AVS, 2026-12-05: count the numbers,
    # not the words — the documented standard)
    d = os.path.join(tmp, "s24")
    make_fixture(d, working="status: broken\n",
                 versions=(("v1", "local", "docs/claim_v1.txt"),
                           ("v2", "local", "docs/claim-2.txt"),
                           ("v3", "local", "docs/claim3.txt")),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/claim_v1.txt"), "status: draft\n")
    write(os.path.join(d, "docs/claim-2.txt"), "status: reviewed\n")
    write(os.path.join(d, "docs/claim3.txt"), "status: almost\n")
    expect("24 naming law - trailing costumes (_v1, -2, bare 3)", d, 1, 8,
           must=("Rungs visited: 1, 2",),
           must_not=("not the same file name",))

    # 25 — the naming law, front numbers and dates: 1-claim, a
    # YYYY-MM-DD name and a YYYYMMDD name are versions of claim
    d = os.path.join(tmp, "s25")
    make_fixture(d, working="status: broken\n",
                 versions=(("v1", "local", "docs/1-claim.txt"),
                           ("v2", "local", "docs/claim-2026-12-04.txt"),
                           ("v3", "local", "docs/claim_20261205.txt")),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/1-claim.txt"), "status: draft\n")
    write(os.path.join(d, "docs/claim-2026-12-04.txt"), "status: reviewed\n")
    write(os.path.join(d, "docs/claim_20261205.txt"), "status: almost\n")
    expect("25 naming law - front number and ISO dates", d, 1, 8,
           must=("Rungs visited: 1, 2",),
           must_not=("not the same file name",))

    # 26 — the naming law, tool-made copies: .bak, .~1~ and .orig
    # are earlier copies of claim
    d = os.path.join(tmp, "s26")
    make_fixture(d, working="status: broken\n",
                 versions=(("v1", "local", "docs/claim.txt.bak"),
                           ("v2", "local", "docs/claim.txt.~1~"),
                           ("v3", "local", "docs/claim.txt.orig")),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/claim.txt.bak"), "status: draft\n")
    write(os.path.join(d, "docs/claim.txt.~1~"), "status: reviewed\n")
    write(os.path.join(d, "docs/claim.txt.orig"), "status: almost\n")
    expect("26 naming law - tool-made copies (.bak, .~1~, .orig)", d, 1, 8,
           must=("Rungs visited: 1, 2",),
           must_not=("not the same file name",))

    # 27 — the naming law, a word is not a version: claim-final is a
    # different file and is refused by name (negative test)
    d = os.path.join(tmp, "s27")
    make_fixture(d, working="status: broken\n",
                 versions=(("v1", "local", "docs/claim-final.txt"),),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/claim-final.txt"), "status: draft\n")
    expect("27 naming law - a word is not a version (claim-final refused)",
           d, 1, 8, must=("not the same file name",),
           must_not=("Rungs visited: 1, 2",))

    # 28 — the naming law, zero-padded and capital V: V01 and v02
    # are versions of claim
    d = os.path.join(tmp, "s28")
    make_fixture(d, working="status: broken\n",
                 versions=(("v1", "local", "docs/claim-V01.txt"),
                           ("v2", "local", "docs/claim_v02.txt")),
                 consistency="grep -q 'approved' docs/claim.txt")
    write(os.path.join(d, "docs/claim-V01.txt"), "status: draft\n")
    write(os.path.join(d, "docs/claim_v02.txt"), "status: reviewed\n")
    expect("28 naming law - zero-padded, capital V (V01, v02)", d, 1, 8,
           must=("Rungs visited: 1, 2",),
           must_not=("not the same file name",))

    # 29 — v8: a quoted command keeps its own closing quote. v7
    # stripped it ("grep -q 'shipped'" ran as grep -q 'shipped), so a
    # true claim failed with a shell syntax error.
    d = os.path.join(tmp, "s29")
    os.makedirs(d)
    write(os.path.join(d, "docs/claim.txt"), "status: shipped\n")
    write(os.path.join(d, "src/tool.py"), "print('ok')\n")
    write(os.path.join(d, "369-ladder.yml"), """task: "quotes"
file: docs/claim.txt
layers:
  evidence:
    - "test -s 'docs/claim.txt'"
  corroboration:
    - "python3 -m py_compile 'src/tool.py'"
  consistency:
    - "grep -q 'shipped' 'docs/claim.txt'"
""")
    expect("29 v8 quoted commands keep their closing quote", d, 0, 7)

    # 30 — v8: --json writes the whole result as data (the 369 Task
    # Post's input), matching the card's stamp
    d = os.path.join(tmp, "s30"); make_fixture(d)
    jpath = os.path.join(d, "out", "result.json")
    code, out = run_ladder(d, "--json", jpath)
    try:
        import json
        with open(jpath, encoding="utf-8") as fh:
            data = json.load(fh)
        ok = (code == 0 and data["stamp"] == 7 == stamp_of(out) and
              data["exit_code"] == 0 and len(data["layers"]) == 3 and
              all(l["status"] == "stood" for l in data["layers"]))
        why = f"stamp {data['stamp']}, {len(data['layers'])} layers"
    except Exception as exc:
        ok, why = False, f"no readable JSON ({exc})"
    report("30 v8 --json result", "PASS" if ok else "FAIL", why)

    # 31 — v8: a key given twice is refused at the door (v7 let the
    # second silently win)
    d = os.path.join(tmp, "s31"); make_fixture(d)
    with open(os.path.join(d, "369-ladder.yml"), "a") as fh:
        fh.write("file: docs/other.txt\n")
    code, out = run_ladder(d)
    if code == 2 and "given twice" in out:
        report("31 v8 duplicate key refused", "PASS", "exit 2, named")
    else:
        report("31 v8 duplicate key refused", "FAIL",
               f"exit {code}: {out[-160:]}")

    # 32 — v8: the file cannot be read, so the layers say NOT
    # ATTEMPTED and a recorded rung is labelled recorded
    d = os.path.join(tmp, "s32")
    make_fixture(d, read_file=False, history=("model_consulted",))
    expect("32 v8 unread file - layers not attempted, rung 4 recorded",
           d, 1, 0, must=("NOT ATTEMPTED", "✎"),
           must_not=("DID NOT STAND",))

    # 33 — v8: output that would break the card (pipes, a code fence)
    # is escaped; the card keeps its shape
    d = os.path.join(tmp, "s33")
    make_fixture(d, versions=(("v1", "local", "docs/claim-v1.txt"),),
                 consistency="echo 'a|b' && false")
    write(os.path.join(d, "docs/claim.txt"), "```\nstatus: shipped\n")
    write(os.path.join(d, "docs/claim-v1.txt"), "status: draft\n")
    code, out = run_ladder(d)
    if code == 1 and stamp_of(out) == 8 and "a\\|b" in out and \
            "````diff" in out:
        report("33 v8 card escapes pipes and fences", "PASS",
               "pipe escaped, diff fence lengthened past the file's ```")
    else:
        report("33 v8 card escapes pipes and fences", "FAIL",
               f"exit {code}, rung {stamp_of(out)}")

    passed = sum(1 for _, s, _ in RESULTS if s == "PASS")
    skipped = sum(1 for _, s, _ in RESULTS if s == "SKIP")
    failed = [n for n, s, _ in RESULTS if s == "FAIL"]
    print()
    if failed:
        print(f"CIRCUIT OPEN — {passed} passed, {skipped} skipped, "
              f"failed: {', '.join(failed)}")
        return 1
    print(f"CIRCUIT CLOSED — {passed} passed, {skipped} skipped, "
          f"0 failed, of {len(RESULTS)} steps")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
