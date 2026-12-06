#!/usr/bin/env python3
"""The 3.6.9 Task Ladder — runner (v8, 2026-12-06).

Stamps one task with the rung its evidence earns. The rungs (AVS's
Novenioux Scale, text of record):

  1 read 1 file · 2 diff the 2 files · 3 triple check the work at hand ·
  4 ask a model for help with 1-3 · 5 retry · 6 redo steps 1-4 ·
  7 pass · 8 fail, due to error or syntax · 9 task complete

The flow follows real work (AVS's corrections, 2026-12-04): the ladder
stamps ONE task carrying ONE file — one is the default. The diff is
an act inside the task, failure's instrument, reached for only once
a check has failed.

  Pass path:  1 read -> 3 triple check -> 7 pass -> 9 complete (marker)
  Fail path:  1 read -> 3 attempted, a layer falls -> 2 the Diff
              Analyzer -> 8 fail

The Diff Analyzer (AVS's ruled shape, 2026-12-04; the naming law
widened to the documented standard, 2026-12-05): it compares
VERSIONS OF THE SAME FILE — same name only, any other name refused.
Three files at most. What makes two names versions of one file is
the standard (AVS: "count the numbers, not the words"): the NUMBER
is the version, the WORDS are the name. A version key is a number —
or an ISO date — worn at either end of the name: claim-v1,
claim_v2, claim2, claim-2026-12-04 and 1-claim are all versions of
claim; tool-made earlier copies count too (claim.txt.bak,
claim.txt.~1~). A word is never a version: claim-final is a
different file, not a version of claim. Each version may come from
a different source — local copies, a git repository, or GitHub —
separately or mixed: a local file can be diffed against the same
file in GitHub.

Rungs 4-6 are acts a worker performs, not acts this runner witnesses;
the config's history records them and the card carries them.

Every run begins with a self-test (AVS, 2026-12-04): before the
ladder stamps real work, it creates tempfiles and runs the whole
process on them — the four quadrants, pass and fail, with a model
and without. The verdict must follow the evidence in the temp world
before it may speak about the real one. If the self-test fails, the
ladder refuses to stamp anything. (--no-selftest skips it, and the
card says so.)

On the fail path, the user may OPTIONALLY consult models about the
failure (AVS, 2026-12-04): up to 3 different models, one by one,
each shown the Diff Analyzer's output and asked to analyze the
fail — so a failure can be analyzed up to three times, and the user
may fix and run again if needed. One model is enough; two or three
are the user's choice. Models may also be consulted together —
whether a machine can run two or three at once is decided by the
user's own system, never by a rule in this tool. Consultation is
advice: it is recorded (rung 4) and printed on the card, and it
never changes the stamp. Models are called with `ollama run MODEL`
(prompt on stdin, 300 s ceiling); MODEL_RUNNER overrides the
command template ({model} is replaced by the model name).

The stamp is what the evidence earns, never more. Standard library
only. Fails closed: a config outside the known shape, too many
versions, a name mismatch, or a missing file stops the run with a
plain message.

v8 hardening (2026-12-06): quoted values are unquoted by one matching
pair only (v7 stripped a command's own trailing quote: "grep -q 'x'"
became grep -q 'x), duplicate keys / layers / models are refused,
models_together must be true or false, a command that outlives its
ceiling is a failed command with its reason (never a traceback),
layers the runner never attempted say NOT ATTEMPTED (never "did not
stand"), recorded rungs are labelled recorded, and the card escapes
what it prints so a pipe, a backtick or a code fence in an output
cannot break it. --json writes the result as data for the 369 Task
Post (ladder-post.py).
"""

import datetime
import difflib
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

LADDER_VERSION = "v8"

LAYER_ORDER = ["evidence", "corroboration", "consistency"]
LAYER_TITLES = {
    "evidence": "1 · Authoritative evidence",
    "corroboration": "2 · Independent corroboration",
    "consistency": "3 · Final consistency check",
}
LAYER_LIMITS = {
    "evidence": "proves the claims match the source of record; "
                "does not prove the source itself is right",
    "corroboration": "proves a separate method agrees; "
                     "does not prove the two methods share no blind spot",
    "consistency": "proves the parts agree with each other; "
                   "does not prove the whole is true",
}
HISTORY_RUNGS = {"model_consulted": 4, "retry": 5, "redo": 6}
RUNG_NAMES = {
    1: "Read", 2: "Diff", 3: "Triple check", 4: "Model", 5: "Retry",
    6: "Redo", 7: "Pass", 8: "Fail", 9: "Complete",
}
STAMP_WORDS = {
    0: "Not started — the file could not be read",
    7: "Pass",
    8: "Fail — due to error or syntax",
    9: "Task complete",
}
MAX_VERSIONS = 3       # the Diff Analyzer's hard cap: three files
MAX_MODELS = 3         # the consultation cap: three different models
MODEL_TIMEOUT = 300    # the ruled ceiling for a model's answer
CONSULT_CAP = 4000     # chars of a model's analysis shown on the card
DIFF_CAP = 200
COMMAND_TIMEOUT = 600  # seconds a layer command may run before it fails
OUTPUT_TAIL = 2000     # chars of a command's output kept in the result

STARTER = """# The 3.6.9 Task Ladder - config
# The ladder stamps ONE task carrying ONE file. Make each line yours.

task: "Name of the task"

# The one file - its working copy, read at rung 1.
file: docs/claim.txt

# The Diff Analyzer's material: versions of the SAME file, named
# v1, v2, v3 - three at most. Each version names ONE source:
#   local:  a version-named copy on disk     (claim-v1.txt)
#   git:    a ref in the local git repo      (HEAD~1, a branch, a tag)
#   github: owner/repo@ref on GitHub         (you/somerepo@main)
# Sources may mix: a local file can face the same file in GitHub.
versions:
  - label: v1
    local: docs/claim-v1.txt
  - label: v2
    git: HEAD~1

# Optional: a file whose presence, after a pass, earns rung 9.
complete_marker: COMPLETE

# Optional: up to 3 different models to consult when a check FAILS.
# Each is shown the Diff Analyzer's output and asked to analyze the
# fail. One by one by default; set models_together: true to ask them
# at the same time - whether your machine can carry that is your
# system's call, not the ladder's. Advice only; the stamp never
# changes because a model spoke.
# models:
#   - llama3.1:8b
# models_together: false

# Optional history - acts the runner cannot witness, recorded by hand.
# Allowed: model_consulted (rung 4), retry (rung 5), redo (rung 6).
history:
  - model_consulted

# The triple check: three layers that differ in kind.
# A layer stands when every one of its commands exits 0.
layers:
  evidence:
    - "grep -q 'shipped' docs/claim.txt"
  corroboration:
    - "python3 -m py_compile src/tool.py"
  consistency:
    - "grep -q 'shipped' docs/claim.txt"
"""


class ConfigError(Exception):
    pass


def _unquote(value, lineno=None, comments=False):
    """Take one scalar off a config line.

    A value wrapped in ONE matching pair of quotes loses that pair and
    nothing else — v7 stripped every quote at either end, so the
    command "grep -q 'x'" lost its own closing quote. Inside double
    quotes, \\" and \\\\ are the escapes; inside single quotes, '' is a
    quote. With comments=True an unquoted value drops a trailing
    " # comment" (YAML's rule); commands keep everything, because a
    shell line may hold a # of its own.
    """
    value = value.strip()
    where = f"line {lineno}: " if lineno else ""
    if value[:1] in ('"', "'"):
        q = value[0]
        out = []
        i = 1
        while i < len(value):
            ch = value[i]
            if q == '"' and ch == "\\" and i + 1 < len(value):
                out.append(value[i + 1])
                i += 2
                continue
            if ch == q:
                if q == "'" and value[i + 1:i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                rest = value[i + 1:].strip()
                if rest and not rest.startswith("#"):
                    raise ConfigError(f"{where}text after the closing "
                                      f"quote: {rest!r}")
                return "".join(out)
            out.append(ch)
            i += 1
        raise ConfigError(f"{where}a quote is opened and never closed: "
                          f"{value!r}")
    if comments:
        value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
    return value


def parse_config(text):
    """Parse the fixed 369-ladder.yml shape. Anything else is refused."""
    cfg = {"history": [], "layers": {}, "versions": [], "models": [],
           "models_together": False}
    seen = set()       # top-level keys and sections already given
    section = None     # None | "history" | "layers" | layer | "versions"
                       # | "models"
    current = None     # current version entry
    for lineno, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            raise ConfigError(f"line {lineno}: indented with a tab; the "
                              "config is indented with spaces only")
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if indent == 0:
            if line.endswith(":"):
                key = line[:-1].strip()
                if key in ("task", "file", "complete_marker",
                           "models_together"):
                    raise ConfigError(f"line {lineno}: {key!r} is empty")
                if key not in ("history", "layers", "versions", "models"):
                    raise ConfigError(f"line {lineno}: unknown section {key!r}")
                if key in seen:
                    raise ConfigError(f"line {lineno}: section {key!r} is "
                                      "given twice")
                seen.add(key)
                section = key
            elif ":" in line:
                key, _, value = line.partition(":")
                key = key.strip()
                if key not in ("task", "file", "complete_marker",
                               "models_together"):
                    raise ConfigError(f"line {lineno}: unknown key {key!r}")
                if key in seen:
                    raise ConfigError(f"line {lineno}: key {key!r} is given "
                                      "twice")
                seen.add(key)
                value = _unquote(value, lineno, comments=True)
                if key == "models_together":
                    if value.lower() not in ("true", "false"):
                        raise ConfigError(
                            f"line {lineno}: models_together is true or "
                            f"false, not {value!r}")
                    cfg[key] = value.lower() == "true"
                else:
                    if not value:
                        raise ConfigError(f"line {lineno}: {key!r} is empty")
                    cfg[key] = value
                section = None
            else:
                raise ConfigError(f"line {lineno}: cannot parse {raw!r}")
        elif indent == 2 and section == "history" and line.startswith("- "):
            entry = _unquote(line[2:], lineno, comments=True)
            if entry not in HISTORY_RUNGS:
                raise ConfigError(f"line {lineno}: unknown history entry "
                                  f"{entry!r} (model_consulted, retry, redo)")
            cfg["history"].append(entry)
        elif indent == 2 and section == "models" and line.startswith("- "):
            if len(cfg["models"]) >= MAX_MODELS:
                raise ConfigError(
                    f"line {lineno}: too many models - at most "
                    f"{MAX_MODELS} different models may be consulted")
            model = _unquote(line[2:], lineno, comments=True)
            if not model:
                raise ConfigError(f"line {lineno}: an empty model name")
            if model in cfg["models"]:
                raise ConfigError(f"line {lineno}: model {model!r} is named "
                                  "twice; the cap is three DIFFERENT models")
            cfg["models"].append(model)
        elif indent == 2 and section == "versions" and line.startswith("- label:"):
            if len(cfg["versions"]) >= MAX_VERSIONS:
                raise ConfigError(
                    f"line {lineno}: too many versions - the Diff Analyzer "
                    f"takes at most {MAX_VERSIONS} files")
            current = {"label": _unquote(line[len("- label:"):], lineno,
                                         comments=True)}
            if not current["label"]:
                raise ConfigError(f"line {lineno}: a version needs its label "
                                  "(v1, v2, v3)")
            cfg["versions"].append(current)
        elif indent == 4 and section == "versions" and ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            if key not in ("local", "git", "github"):
                raise ConfigError(f"line {lineno}: unknown version source "
                                  f"{key!r} (local, git, or github)")
            if current is None:
                raise ConfigError(f"line {lineno}: a source without a version")
            if "source" in current:
                raise ConfigError(f"line {lineno}: version "
                                  f"{current['label']} names two sources; "
                                  "one version, one source")
            where = _unquote(value, lineno, comments=True)
            if not where:
                raise ConfigError(f"line {lineno}: version "
                                  f"{current['label']} names an empty "
                                  f"{key} source")
            if key == "github" and not re.fullmatch(
                    r"[^/\s]+/[^/@\s]+@\S+", where):
                raise ConfigError(f"line {lineno}: a github source reads "
                                  f"owner/repo@ref, not {where!r}")
            current["source"] = key
            current["where"] = where
        elif indent == 2 and (section == "layers" or section in LAYER_ORDER) \
                and line.endswith(":"):
            name = line[:-1].strip()
            if name not in LAYER_ORDER:
                raise ConfigError(f"line {lineno}: unknown layer {name!r} "
                                  f"({', '.join(LAYER_ORDER)})")
            if name in cfg["layers"]:
                raise ConfigError(f"line {lineno}: layer {name!r} is given "
                                  "twice")
            cfg["layers"][name] = []
            section = name
        elif indent == 4 and section in LAYER_ORDER and line.startswith("- "):
            cmd = _unquote(line[2:], lineno)
            if not cmd.strip():
                raise ConfigError(f"line {lineno}: empty command")
            cfg["layers"][section].append(cmd)
        else:
            raise ConfigError(f"line {lineno}: outside the known shape: {raw!r}")
    for required in ("task", "file"):
        if required not in cfg:
            raise ConfigError(f"config is missing required key {required!r}")
    labels = [v["label"] for v in cfg["versions"]]
    if len(labels) != len(set(labels)):
        raise ConfigError("version labels repeat; each version carries "
                          "its own (v1, v2, v3)")
    for v in cfg["versions"]:
        if "source" not in v:
            raise ConfigError(f"version {v['label']} names no source "
                              "(local, git, or github)")
    for name in LAYER_ORDER:
        if not cfg["layers"].get(name):
            raise ConfigError(f"layer {name!r} has no commands")
    return cfg


def _strip_key(pattern, stem):
    """Remove one version key, never the whole name: a name that is
    only a number has no words to match, so it keeps its stem."""
    new = re.sub(pattern, "", stem, count=1)
    return new if new else stem


def stem_of(path, label=None):
    """The file's name with its version key stripped.

    The same-name rule (AVS, 2026-12-05, on the documented
    standard): the NUMBER is the version, the WORDS are the name.
    A version key is a number — or an ISO date — worn at either end
    of the name, and tool-made earlier copies carry their marker
    after the extension:

      claim.txt -> claim      claim-v1.txt -> claim
      claim_v2.txt -> claim   claim2.txt -> claim
      claim-2026-12-04.txt -> claim   1-claim.txt -> claim
      claim.txt.bak -> claim  claim.txt.~1~ -> claim

    A word is never a version: claim-final.txt keeps its whole stem
    and is refused as a different file. The Diff Analyzer's
    same-name rule is judged on this stem.
    """
    base = os.path.basename(path)
    # Tool-made earlier copies: the marker rides after the extension
    # (name.~1~, name.bak, name.old, name.orig, name~).
    base = re.sub(r"(\.~\d+~|\.bak|\.old|\.orig|~)$", "", base)
    stem, dot, ext = base.partition(".")
    if label:
        stem = _strip_key(r"[-_ ]" + re.escape(label) + r"$", stem)
    # The standard's second key first: an ISO date at the end
    # (2026-12-04 or 20261204, an HHMM may follow it) — before the
    # bare-number rule can bite off only the date's last piece.
    stem = _strip_key(
        r"[-_ ](?:\d{4}-\d{2}-\d{2}|\d{8})(?:[-_ ]\d{4})?$", stem)
    # A number at the end: -v1, _v2, v3, or a bare 2. Zero-padded
    # counts the same number (01 is 1).
    stem = _strip_key(r"[-_ .]?[vV]?\d+$", stem)
    # A number at the front (AVS's form): 1-name, 01_name, v1 name.
    stem = _strip_key(r"^[vV]?\d+[-_ .]", stem)
    return stem, (dot + ext if dot else "")


def fetch_version(v, cfg, base):
    """Return (lines, origin description) for one version, or raise."""
    path = cfg["file"]
    if v["source"] == "local":
        full = os.path.join(base, v["where"])
        with open(full, encoding="utf-8", errors="replace") as fh:
            return fh.read().splitlines(), f"local copy {v['where']}"
    if v["source"] == "git":
        proc = subprocess.run(
            ["git", "-C", base, "show", f"{v['where']}:{path}"],
            capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise OSError(f"git has no {path} at {v['where']}")
        return proc.stdout.splitlines(), f"git {v['where']}"
    if v["source"] == "github":
        m = re.fullmatch(r"([^/]+)/([^/@]+)@(.+)", v["where"])
        if not m:
            raise OSError("github source must read owner/repo@ref")
        owner, repo, ref = m.groups()
        q = urllib.parse.quote
        url = (f"https://raw.githubusercontent.com/{q(owner, safe='')}/"
               f"{q(repo, safe='')}/{q(ref, safe='/')}/"
               f"{q(path.lstrip('/'), safe='/')}")
        req = urllib.request.Request(url, headers={"User-Agent": "369-ladder"})
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8", errors="replace")
        return body.splitlines(), f"GitHub {owner}/{repo}@{ref}"
    raise OSError(f"unknown source {v['source']}")


def run_command(cmd, cwd, timeout=COMMAND_TIMEOUT):
    """Run one layer command. Returns (exit code, output, seconds).

    A command that outlives its ceiling, or cannot be started, is a
    failed command with its reason in the output — never a traceback
    that leaves the run without a card. Exit 124 is the timeout code
    (the coreutils convention); 127 is "could not be started".
    """
    start = time.monotonic()
    try:
        proc = subprocess.run(cmd, shell=True, cwd=cwd,
                              capture_output=True, text=True,
                              timeout=timeout, errors="replace")
        code, out = proc.returncode, (proc.stdout + proc.stderr).strip()
    except subprocess.TimeoutExpired:
        code, out = 124, (f"timed out after {timeout} s — the ladder "
                          "stopped the command")
    except OSError as exc:
        code, out = 127, f"could not be started ({exc})"
    return code, out, round(time.monotonic() - start, 2)


def consult_model(model, prompt):
    """Ask one model for its analysis. Returns its answer text.

    Models are called with `ollama run MODEL` (the prompt on stdin,
    the ruled 300 s ceiling). MODEL_RUNNER overrides the command
    template ({model} is replaced by the model name) — the same
    convention as the model behavior test.
    """
    template = os.environ.get("MODEL_RUNNER")
    if template:
        proc = subprocess.run(template.replace("{model}", model),
                              shell=True, input=prompt,
                              capture_output=True, text=True,
                              timeout=MODEL_TIMEOUT)
    else:
        proc = subprocess.run(["ollama", "run", model], input=prompt,
                              capture_output=True, text=True,
                              timeout=MODEL_TIMEOUT)
    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()
        tail = f": {err[-1]}" if err else ""
        raise OSError(f"the model runner answered exit "
                      f"{proc.returncode}{tail}")
    answer = proc.stdout.strip()
    if not answer:
        raise OSError("the model runner exited 0 but gave an empty answer")
    return answer


def run_task(cfg, base, allow_models=True):
    """Run the whole ladder process for one config in one directory.

    Returns a dict: visited rungs, notes, per-layer results, the
    failed layer (or None), layers stood, the Diff Analyzer's
    sections, whether the file was read, and the stamp the evidence
    earns. Both the real run and the self-test go through here — one
    process, no copies.
    """
    visited = []
    notes = []

    # Rung 1 - read the one file
    try:
        with open(os.path.join(base, cfg["file"]),
                  encoding="utf-8", errors="replace") as fh:
            work_lines = fh.read().splitlines()
        visited.append(1)
    except OSError as exc:
        notes.append(f"Rung 1 not earned: cannot read {cfg['file']} ({exc})")
        work_lines = None

    # Recorded history - rungs 4-6, carried not witnessed
    for entry in cfg["history"]:
        rung = HISTORY_RUNGS[entry]
        if rung not in visited:
            visited.append(rung)

    # Rung 3 - the triple check, attempted once the file is read
    layer_results = {}
    failed_layer = None
    if work_lines is not None:
        for name in LAYER_ORDER:
            results = []
            stood = True
            for cmd in cfg["layers"][name]:
                code, out, secs = run_command(cmd, base)
                results.append((cmd, code, out, secs))
                if code != 0:
                    stood = False
                    if failed_layer is None:
                        failed_layer = name
            layer_results[name] = (stood, results)
    layers_stood = sum(1 for n in LAYER_ORDER
                       if layer_results.get(n, (False,))[0])
    if layers_stood == 3:
        visited.append(3)

    # Rung 2 - the Diff Analyzer: only on the fail path.
    diff_sections = []
    if work_lines is not None and failed_layer is not None:
        if not cfg["versions"]:
            notes.append("No versions are named in the config; the Diff "
                         "Analyzer has nothing to line up.")
        else:
            want_stem, want_ext = stem_of(cfg["file"])
            chain = []
            for v in cfg["versions"]:
                if v["source"] == "local":
                    v_stem, v_ext = stem_of(v["where"], v["label"])
                    if (v_stem, v_ext) != (want_stem, want_ext):
                        notes.append(
                            f"Version {v['label']} refused: {v['where']} is "
                            f"not the same file name as {cfg['file']} — the "
                            "Analyzer only accepts the same file.")
                        continue
                try:
                    lines, origin = fetch_version(v, cfg, base)
                    chain.append((v["label"], origin, lines))
                except Exception as exc:
                    notes.append(f"Version {v['label']} could not be read "
                                 f"({exc})")
            chain.append(("working copy", "the file as it stands", work_lines))
            if len(chain) >= 2:
                visited.append(2)
                for (l1, o1, a), (l2, o2, b) in zip(chain, chain[1:]):
                    diff = list(difflib.unified_diff(
                        a, b, fromfile=f"{cfg['file']} {l1} ({o1})",
                        tofile=f"{cfg['file']} {l2} ({o2})", lineterm=""))
                    if not diff:
                        notes.append(f"{l1} → {l2}: no difference.")
                        continue
                    shown = diff[:DIFF_CAP]
                    if len(diff) > DIFF_CAP:
                        shown.append(f"... ({len(diff) - DIFF_CAP} more "
                                     "diff lines)")
                    changed = sum(1 for l in diff
                                  if l.startswith(("+", "-"))
                                  and not l.startswith(("+++", "---")))
                    diff_sections.append(
                        (f"{l1} → {l2}", "\n".join(shown), changed))
            else:
                notes.append("Fewer than two versions could be read; "
                             "the Analyzer cannot run.")

    # Rung 4, live - model consultation: only on the fail path, only
    # when the config names models. One by one by default; together
    # when the config says so — whether the machine can carry two or
    # three at once is the user's system's business, not the ladder's.
    # Consultation is advice: recorded, printed, never stamp-changing.
    consultations = []
    if failed_layer is not None and cfg.get("models"):
        if not allow_models:
            notes.append("Model consultation skipped at the user's word "
                         "(--no-models).")
        else:
            if 4 not in visited:
                visited.append(4)
            failed_names = [LAYER_TITLES[n] for n in LAYER_ORDER
                            if not layer_results.get(n, (False,))[0]]
            diff_text = "\n\n".join(body for _, body, _ in diff_sections) \
                or "(the Diff Analyzer produced no diff)"
            prompt = (
                "The 3.6.9 Task Ladder stamped a task FAIL (rung 8).\n\n"
                f"Task: {cfg['task']}\n"
                f"File: {cfg['file']}\n"
                f"Layers that did not stand: {', '.join(failed_names)}\n\n"
                "The Diff Analyzer produced these diffs:\n\n"
                f"{diff_text}\n\n"
                "Analyze this failure: what changed, the likely cause, "
                "and a suggested fix. Analysis only — do not claim the "
                "task passes.")

            def ask(model):
                try:
                    return model, consult_model(model, prompt), None
                except Exception as exc:
                    return model, None, str(exc)

            if cfg.get("models_together"):
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(
                        max_workers=len(cfg["models"])) as pool:
                    consultations = list(pool.map(ask, cfg["models"]))
            else:
                consultations = [ask(m) for m in cfg["models"]]
            answered = sum(1 for _, text, _ in consultations if text)
            notes.append(
                f"Models consulted: {', '.join(cfg['models'])} — "
                f"{answered} of {len(consultations)} answered. "
                "Consultation is advice; the stamp is unchanged by it.")

    # The stamp - what the evidence earns
    marker = cfg.get("complete_marker")
    marker_present = bool(marker) and os.path.exists(os.path.join(base, marker))
    if work_lines is None:
        stamp = 0
    elif failed_layer is not None:
        stamp = 8
    elif layers_stood == 3 and marker_present:
        stamp = 9
    elif layers_stood == 3:
        stamp = 7
    else:
        stamp = max([r for r in visited if r <= 2], default=0)

    recorded = sorted({HISTORY_RUNGS[e] for e in cfg["history"]})
    witnessed = sorted(r for r in set(visited)
                       if r not in recorded or (r == 4 and consultations))
    return {"visited": visited, "notes": notes,
            "witnessed": witnessed, "recorded": recorded,
            "attempted": work_lines is not None,
            "layer_results": layer_results, "failed_layer": failed_layer,
            "layers_stood": layers_stood, "diff_sections": diff_sections,
            "consultations": consultations,
            "read_ok": work_lines is not None, "stamp": stamp}


_SELFTEST_CONFIG = """task: "self-test"
file: docs/claim.txt
versions:
  - label: v1
    local: docs/claim-v1.txt
{history}layers:
  evidence:
    - "grep -q 'shipped' docs/claim.txt"
  corroboration:
    - "python3 -m py_compile src/tool.py"
  consistency:
    - "{consistency}"
"""


def selftest():
    """Prove the ladder on tempfiles before it stamps real work.

    Four quadrants through the real pipeline: pass with no model,
    pass with a model, fail with no model, fail with a model. The
    verdict must follow the evidence — a model in the history is
    recorded, never a gate. Returns (ok, line).
    """
    import shutil
    import tempfile
    quadrants = [
        ("pass, no model", (), "grep -q 'shipped' docs/claim.txt", 7, False),
        ("pass, with model", ("model_consulted",),
         "grep -q 'shipped' docs/claim.txt", 7, False),
        ("fail, no model", (), "grep -q 'approved' docs/claim.txt", 8, True),
        ("fail, with model", ("model_consulted",),
         "grep -q 'approved' docs/claim.txt", 8, True),
    ]
    for name, history, consistency, want_stamp, want_diff in quadrants:
        d = tempfile.mkdtemp(prefix="ladder-selftest-")
        try:
            os.makedirs(os.path.join(d, "docs"))
            os.makedirs(os.path.join(d, "src"))
            htext = ""
            if history:
                htext = "history:\n" + "".join(f"  - {h}\n" for h in history)
            cfg = parse_config(_SELFTEST_CONFIG.format(
                history=htext, consistency=consistency))
            for rel, text in (("docs/claim.txt", "status: shipped\n"),
                              ("docs/claim-v1.txt", "status: draft\n"),
                              ("src/tool.py", "print('ok')\n")):
                with open(os.path.join(d, rel), "w", encoding="utf-8") as fh:
                    fh.write(text)
            r = run_task(cfg, d)
            if r["stamp"] != want_stamp or \
                    bool(r["diff_sections"]) != want_diff:
                return False, (f"Self-test: FAIL — quadrant '{name}' gave "
                               f"rung {r['stamp']}, want {want_stamp}")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    return True, ("Self-test: PASS — the whole process ran on tempfiles "
                  "(pass and fail, with a model and without) before this "
                  "stamp was issued")


def _cell(text):
    """Text made safe for one markdown table cell: no newlines, no
    bare pipes, no raw HTML."""
    text = " ".join(str(text).split())
    return (text.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace("|", "\\|"))


def _code(text):
    """An inline code span that survives backticks and pipes inside."""
    text = " ".join(str(text).split()).replace("|", "\\|")
    ticks = max((len(m) for m in re.findall(r"`+", text)), default=0)
    fence = "`" * (ticks + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _fence(body, lang=""):
    """A fenced block whose fence is longer than any run of backticks
    in the body, so a ``` inside a diff or an answer cannot close it."""
    ticks = max((len(m) for m in re.findall(r"`{3,}", body)), default=0)
    fence = "`" * max(3, ticks + 1)
    return [f"{fence}{lang}", body, fence]


def _secs(s):
    return f"{s:.2f} s" if s < 60 else f"{s / 60:.1f} min"


def rung_strip(result):
    """The nine rungs as one table row each mark honest about its
    source: ✔ witnessed by the runner, ✎ recorded in the config's
    history (the runner did not see it), ◆ the stamp, — not reached."""
    stamp = result["stamp"]
    witnessed = set(result["witnessed"])
    recorded = set(result["recorded"])
    marks = []
    for r in range(1, 10):
        if r == stamp:
            marks.append("◆")
        elif r in witnessed:
            marks.append("✔")
        elif r in recorded:
            marks.append("✎")
        else:
            marks.append("—")
    head = "| " + " | ".join(f"{r} {RUNG_NAMES[r]}" for r in range(1, 10)) \
        + " |"
    return [head, "|" + ":-:|" * 9, "| " + " | ".join(marks) + " |",
            "",
            "✔ witnessed by the runner · ✎ recorded in the config's history, "
            "not witnessed · ◆ the stamp · — not reached"]


def render_card(cfg, result, selftest_line, duration=None):
    """The verdict card, as markdown. Everything it prints from the
    outside world (commands, outputs, diffs, model answers) is
    escaped or fenced so it cannot break the card's own shape."""
    stamp = result["stamp"]
    words = STAMP_WORDS.get(stamp, "In progress")
    visited = result["visited"]
    layer_results = result["layer_results"]
    attempted = result.get("attempted", True)
    card = ["<!-- 369-ladder -->",
            f"## 3.6.9 Task Ladder — {_cell(cfg['task'])}",
            "",
            f"### Rung {stamp} — {words}",
            "",
            f"**Triple check: {result['layers_stood']} of 3 layers standing**"
            f" · Rungs visited: "
            f"{', '.join(str(r) for r in sorted(set(visited))) or 'none'}"
            f" · Gates: **3 · 6 · 9**",
            f"File: {_code(cfg['file'])}",
            f"{selftest_line}",
            ""]
    card += rung_strip(result)
    card += ["",
             "| Layer | Verdict | What it proves — and what it does not |",
             "|---|---|---|"]
    for name in LAYER_ORDER:
        stood, results = layer_results.get(name, (False, []))
        if not attempted:
            verdict = "— NOT ATTEMPTED (rung 1 not earned)"
        else:
            verdict = "✔ STOOD" if stood else "✘ DID NOT STAND"
        card.append(f"| {LAYER_TITLES[name]} | {verdict} | "
                    f"This layer {LAYER_LIMITS[name]}. |")
        if not attempted:
            for cmd in cfg["layers"][name]:
                card.append(f"| | {_code(cmd)} → not run | |")
        for cmd, code, out, secs in results:
            tail = (f" — last output: {_cell(out.splitlines()[-1])}"
                    if out else "")
            card.append(f"| | {_code(cmd)} → exit {code} "
                        f"({_secs(secs)}){tail} | |")
    for title, diff_text, changed in result["diff_sections"]:
        card += ["",
                 f"<details><summary>Diff Analyzer — {_cell(title)} "
                 f"({changed} changed line(s))</summary>",
                 ""]
        card += _fence(diff_text, "diff")
        card += ["", "</details>"]
    for model, answer, error in result["consultations"]:
        if error is not None:
            card += ["",
                     f"<details><summary>Model consultation — {_cell(model)} "
                     "(no answer)</summary>",
                     "",
                     f"The consultation was attempted; no answer came "
                     f"back ({_cell(error)}). The stamp above is unchanged.",
                     "",
                     "</details>"]
        else:
            shown = answer[:CONSULT_CAP]
            if len(answer) > CONSULT_CAP:
                shown += (f"\n... ({len(answer) - CONSULT_CAP} more "
                          "characters)")
            card += ["",
                     f"<details><summary>Model consultation — {_cell(model)} "
                     "(advice only)</summary>",
                     ""]
            card += _fence(shown, "text")
            card += ["", "</details>"]
    if result["notes"]:
        card.append("")
        for note in result["notes"]:
            card.append(f"- {_cell(note)}")
    card += [""]
    if duration is not None:
        card.append(f"Ladder {LADDER_VERSION} · run took {_secs(duration)}")
        card.append("")
    card.append("Verified is rung 3 with all three layers standing; complete "
                "is rung 9. Anything less is labelled as what it is.")
    return "\n".join(card) + "\n"


def result_data(cfg, result, selftest_line, exit_code, duration=None):
    """The run as plain data — the 369 Task Post's input, and a
    machine-readable record for any tool or assistant that reads it.
    Nothing is dropped: every layer, command, note, diff and answer
    that reached the card is here, with the same honesty labels."""
    layers = []
    attempted = result.get("attempted", True)
    for name in LAYER_ORDER:
        stood, results = result["layer_results"].get(name, (False, []))
        layers.append({
            "name": name,
            "title": LAYER_TITLES[name],
            "status": ("not_attempted" if not attempted
                       else "stood" if stood else "did_not_stand"),
            "limit": LAYER_LIMITS[name],
            "commands": ([{"command": c, "exit": code,
                           "seconds": secs,
                           "output_tail": out[-OUTPUT_TAIL:]}
                          for c, code, out, secs in results]
                         if attempted else
                         [{"command": c, "exit": None, "seconds": None,
                           "output_tail": None}
                          for c in cfg["layers"][name]]),
        })
    return {
        "ladder_version": LADDER_VERSION,
        "generated_at": datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="seconds"),
        "task": cfg["task"],
        "file": cfg["file"],
        "stamp": result["stamp"],
        "stamp_words": STAMP_WORDS.get(result["stamp"], "In progress"),
        "exit_code": exit_code,
        "layers_stood": result["layers_stood"],
        "rungs_visited": sorted(set(result["visited"])),
        "rungs_witnessed": result["witnessed"],
        "rungs_recorded": result["recorded"],
        "selftest": selftest_line,
        "duration_seconds": (round(duration, 2)
                             if duration is not None else None),
        "layers": layers,
        "diffs": [{"title": t, "changed_lines": n, "diff": body}
                  for t, body, n in result["diff_sections"]],
        "consultations": [{"model": m, "answer": a, "error": e}
                          for m, a, e in result["consultations"]],
        "notes": list(result["notes"]),
    }


def _write(path, text, what):
    """Write an output file; a failure is reported, never a traceback."""
    try:
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return True
    except OSError as exc:
        print(f"LADDER WARNING: the {what} could not be written to "
              f"{path} ({exc})", file=sys.stderr)
        return False


USAGE = ("usage: ladder.py [--config PATH] [--card PATH] [--json PATH] "
         "[--init] [--no-selftest] [--no-models]")


def main(argv):
    config_path = "369-ladder.yml"
    card_path = None
    json_path = None
    no_selftest = False
    no_models = False
    args = argv[1:]
    while args:
        if args[0] == "--config" and len(args) > 1:
            config_path, args = args[1], args[2:]
        elif args[0] == "--card" and len(args) > 1:
            card_path, args = args[1], args[2:]
        elif args[0] == "--json" and len(args) > 1:
            json_path, args = args[1], args[2:]
        elif args[0] == "--no-selftest":
            no_selftest, args = True, args[1:]
        elif args[0] == "--no-models":
            no_models, args = True, args[1:]
        elif args[0] in ("-h", "--help"):
            print(USAGE)
            return 0
        elif args[0] == "--init":
            target = os.path.join(os.getcwd(), "369-ladder.yml")
            if os.path.exists(target):
                print("REFUSED: 369-ladder.yml already exists here; "
                      "the ladder never overwrites a config.")
                return 2
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(STARTER)
            print("Wrote 369-ladder.yml - make each line yours, then run "
                  "the ladder again.")
            return 0
        else:
            print(f"unknown or incomplete argument: {args[0]!r}")
            print(USAGE)
            return 2
    base = os.path.dirname(os.path.abspath(config_path))
    try:
        with open(config_path, encoding="utf-8") as fh:
            cfg = parse_config(fh.read())
    except (OSError, UnicodeDecodeError, ConfigError) as exc:
        print(f"LADDER REFUSED: {exc}")
        return 2

    # The beginning of the app: the self-test runs first, on
    # tempfiles, through the whole process. A ladder that cannot
    # prove itself there does not stamp real work.
    started = time.monotonic()
    if no_selftest:
        selftest_line = ("Self-test: SKIPPED at the user's word "
                         "(--no-selftest)")
        print(selftest_line)
    else:
        try:
            ok, selftest_line = selftest()
        except Exception as exc:   # the self-test itself broke
            ok, selftest_line = False, f"Self-test: FAIL — it raised {exc!r}"
        print(selftest_line)
        if not ok:
            print("LADDER REFUSED: the self-test failed; no stamp is "
                  "issued by a ladder that cannot prove itself.")
            return 2

    result = run_task(cfg, base, allow_models=not no_models)
    exit_code = 0 if result["layers_stood"] == 3 and result["read_ok"] \
        else 1
    duration = time.monotonic() - started
    text = render_card(cfg, result, selftest_line, duration)
    print(text)
    if card_path:
        _write(card_path, text, "card")
    if json_path:
        _write(json_path,
               json.dumps(result_data(cfg, result, selftest_line,
                                      exit_code, duration),
                          indent=2, ensure_ascii=False) + "\n",
               "JSON result")
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
