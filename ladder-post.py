#!/usr/bin/env python3
"""The 369 Task Post — the dashboard (v1, 2026-12-06).

Every task stands with its rung. The Post reads the JSON results the
runner writes (`ladder.py --json PATH`) and renders one static HTML
page: a summary row, then one panel per task with its nine-rung
strip, its three layers and their commands, its notes, and its diffs
and model consultations folded away.

    python3 ladder-post.py RESULT.json [MORE.json | A_DIRECTORY ...]
                           [-o ladder-post.html]

A directory is searched (not recursively) for *.json files. A file
that cannot be read or is not a ladder result is NOT skipped: it
stands on the Post as an unreadable panel with its reason, because a
dashboard that hides missing data tells a lie by omission.

Standard library only. The page has no scripts and loads nothing
from the network; it opens straight from disk.
"""

import datetime
import glob
import html
import json
import os
import sys

RUNG_NAMES = {
    1: "Read", 2: "Diff", 3: "Triple check", 4: "Model", 5: "Retry",
    6: "Redo", 7: "Pass", 8: "Fail", 9: "Complete",
}
REQUIRED = ("task", "file", "stamp", "layers")

CSS = """
:root { --bg:#f7f7f5; --panel:#fff; --ink:#1d1d1b; --muted:#6b6b66;
  --line:#e2e2dc; --ok:#1f7a4d; --okbg:#e3f3ea; --bad:#b3261e;
  --badbg:#fbe5e3; --rec:#8a5a00; --recbg:#fdf1d8; --none:#c9c9c2;
  --stamp:#1d1d1b; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#151514; --panel:#1f1f1d; --ink:#ecece6; --muted:#a2a29a;
    --line:#33332f; --ok:#5fd39a; --okbg:#173326; --bad:#ff8a80;
    --badbg:#3a1a17; --rec:#f2c46b; --recbg:#3a2e14; --none:#4a4a44;
    --stamp:#ecece6; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
  font:15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width:1100px; margin:0 auto; padding:32px 20px 64px; }
h1 { font-size:26px; margin:0 0 4px; letter-spacing:-0.01em; }
.sub { color:var(--muted); margin:0 0 24px; }
.summary { display:grid; grid-template-columns:repeat(auto-fit,minmax(130px,1fr));
  gap:12px; margin-bottom:28px; }
.tile { background:var(--panel); border:1px solid var(--line);
  border-radius:10px; padding:12px 14px; }
.tile b { display:block; font-size:24px; font-variant-numeric:tabular-nums; }
.tile span { color:var(--muted); font-size:13px; }
.task { background:var(--panel); border:1px solid var(--line);
  border-radius:12px; padding:18px 20px; margin-bottom:18px; }
.head { display:flex; gap:12px; align-items:baseline; flex-wrap:wrap; }
.head h2 { font-size:18px; margin:0; flex:1 1 auto; }
.badge { font-weight:600; font-size:13px; padding:3px 10px;
  border-radius:999px; white-space:nowrap; }
.s9,.s7 { background:var(--okbg); color:var(--ok); }
.s8,.s0,.sx { background:var(--badbg); color:var(--bad); }
.meta { color:var(--muted); font-size:13px; margin:6px 0 14px; }
.meta code { font-size:12px; }
.strip { display:grid; grid-template-columns:repeat(9,1fr); gap:4px;
  margin-bottom:6px; }
.rung { border-radius:6px; padding:6px 4px; text-align:center;
  font-size:12px; border:1px solid var(--line); color:var(--muted); }
.rung b { display:block; font-size:15px; }
.rung.w { background:var(--okbg); color:var(--ok); border-color:transparent; }
.rung.r { background:var(--recbg); color:var(--rec); border-color:transparent; }
.rung.st { background:var(--stamp); color:var(--panel); border-color:transparent; }
.legend { color:var(--muted); font-size:12px; margin-bottom:14px; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { text-align:left; padding:6px 8px; border-top:1px solid var(--line);
  vertical-align:top; }
th { color:var(--muted); font-weight:500; }
td.num { font-variant-numeric:tabular-nums; white-space:nowrap; }
.stood { color:var(--ok); font-weight:600; }
.fell { color:var(--bad); font-weight:600; }
.na { color:var(--muted); font-weight:600; }
code, pre { font-family:ui-monospace, SFMono-Regular, Menlo, monospace; }
pre { background:var(--bg); border:1px solid var(--line); border-radius:8px;
  padding:10px; overflow:auto; font-size:12px; max-height:420px; }
details { margin-top:10px; }
summary { cursor:pointer; color:var(--muted); }
ul.notes { margin:10px 0 0; padding-left:20px; font-size:13px; }
.limit { color:var(--muted); font-size:12px; }
footer { color:var(--muted); font-size:12px; margin-top:28px; }
"""


def esc(value):
    return html.escape("" if value is None else str(value))


def load(paths):
    """Return a list of (source path, data or None, error or None)."""
    files = []
    for p in paths:
        if os.path.isdir(p):
            found = sorted(glob.glob(os.path.join(p, "*.json")))
            if not found:
                files.append((p, None, "the directory holds no .json files"))
            files.extend((f, None, None) for f in found)
        else:
            files.append((p, None, None))
    out = []
    for path, _, err in files:
        if err:
            out.append((path, None, err))
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            out.append((path, None, f"could not be read ({exc})"))
            continue
        missing = [k for k in REQUIRED if not isinstance(data, dict)
                   or k not in data]
        if missing:
            out.append((path, None, "not a ladder result (missing "
                        f"{', '.join(missing)})"))
            continue
        out.append((path, data, None))
    return out


def strip_html(d):
    stamp = d.get("stamp")
    witnessed = set(d.get("rungs_witnessed") or [])
    recorded = set(d.get("rungs_recorded") or [])
    cells = []
    for r in range(1, 10):
        if r == stamp:
            cls, mark = "st", "◆"
        elif r in witnessed:
            cls, mark = "w", "✔"
        elif r in recorded:
            cls, mark = "r", "✎"
        else:
            cls, mark = "", "—"
        cells.append(f'<div class="rung {cls}" title="{esc(RUNG_NAMES[r])}">'
                     f"<b>{mark}</b>{r} {esc(RUNG_NAMES[r])}</div>")
    return '<div class="strip">' + "".join(cells) + "</div>"


def layer_rows(d):
    rows = []
    for layer in d.get("layers", []):
        status = layer.get("status")
        label, cls = {"stood": ("✔ stood", "stood"),
                      "did_not_stand": ("✘ did not stand", "fell"),
                      "not_attempted": ("— not attempted", "na")}.get(
                          status, ("— invalid status", "na"))
        cmds = layer.get("commands") or []
        rows.append(
            f'<tr><td rowspan="{max(1, len(cmds)) + 1}">'
            f"<b>{esc(layer.get('title', layer.get('name')))}</b><br>"
            f'<span class="{cls}">{label}</span><br>'
            f'<span class="limit">This layer {esc(layer.get("limit"))}.'
            "</span></td></tr>")
        for c in cmds:
            code = c.get("exit")
            secs = c.get("seconds")
            tail = (c.get("output_tail") or "").strip()
            last = tail.splitlines()[-1] if tail else ""
            rows.append(
                f"<tr><td><code>{esc(c.get('command'))}</code>"
                + (f"<br><span class='limit'>{esc(last)}</span>"
                   if last else "")
                + f"</td><td class='num'>"
                + ("not run" if code is None else f"exit {esc(code)}")
                + "</td><td class='num'>"
                + ("—" if secs is None else f"{secs:.2f} s")
                + "</td></tr>")
    return ("<table><tr><th>Layer</th><th>Command</th><th>Result</th>"
            "<th>Time</th></tr>" + "".join(rows) + "</table>")


def task_panel(path, d):
    stamp = d.get("stamp")
    parts = [f'<section class="task"><div class="head">'
             f"<h2>{esc(d.get('task'))}</h2>"
             f'<span class="badge s{esc(stamp)}">Rung {esc(stamp)} — '
             f"{esc(d.get('stamp_words'))}</span></div>"]
    meta = [f"File <code>{esc(d.get('file'))}</code>",
            f"{esc(d.get('layers_stood'))} of 3 layers standing"]
    if d.get("generated_at"):
        meta.append(f"run {esc(d['generated_at'])}")
    if d.get("duration_seconds") is not None:
        meta.append(f"took {d['duration_seconds']:.2f} s")
    if d.get("ladder_version"):
        meta.append(f"ladder {esc(d['ladder_version'])}")
    meta.append(f"source <code>{esc(os.path.basename(path))}</code>")
    parts.append('<div class="meta">' + " · ".join(meta) + "</div>")
    parts.append(strip_html(d))
    parts.append('<div class="legend">✔ witnessed by the runner · ✎ recorded '
                 "in the config's history, not witnessed · ◆ the stamp · — "
                 "not reached</div>")
    if d.get("selftest"):
        parts.append(f'<div class="meta">{esc(d["selftest"])}</div>')
    parts.append(layer_rows(d))
    notes = d.get("notes") or []
    if notes:
        parts.append('<ul class="notes">' + "".join(
            f"<li>{esc(n)}</li>" for n in notes) + "</ul>")
    for diff in d.get("diffs") or []:
        parts.append(f"<details><summary>Diff Analyzer — "
                     f"{esc(diff.get('title'))} "
                     f"({esc(diff.get('changed_lines'))} changed line(s))"
                     f"</summary><pre>{esc(diff.get('diff'))}</pre></details>")
    for c in d.get("consultations") or []:
        if c.get("error"):
            body = (f"No answer came back ({esc(c['error'])}). The stamp is "
                    "unchanged.")
            parts.append(f"<details><summary>Model consultation — "
                         f"{esc(c.get('model'))} (no answer)</summary>"
                         f"<p>{body}</p></details>")
        else:
            parts.append(f"<details><summary>Model consultation — "
                         f"{esc(c.get('model'))} (advice only)</summary>"
                         f"<pre>{esc(c.get('answer'))}</pre></details>")
    parts.append("</section>")
    return "".join(parts)


def unreadable_panel(path, error):
    return (f'<section class="task"><div class="head"><h2>'
            f"{esc(os.path.basename(path))}</h2>"
            f'<span class="badge sx">Unreadable</span></div>'
            f'<div class="meta"><code>{esc(path)}</code> — {esc(error)}. '
            "It stands here so the gap is seen, not hidden.</div></section>")


def render(entries):
    good = [d for _, d, _ in entries if d is not None]
    bad = [e for e in entries if e[1] is None]
    count = lambda pred: sum(1 for d in good if pred(d.get("stamp")))
    tiles = [("Tasks", len(entries)),
             ("Complete (9)", count(lambda s: s == 9)),
             ("Pass (7)", count(lambda s: s == 7)),
             ("Fail (8)", count(lambda s: s == 8)),
             ("Not started (0)", count(lambda s: s == 0)),
             ("Unreadable", len(bad))]
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds")
    body = ["<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
            "<meta name='viewport' content='width=device-width,"
            "initial-scale=1'><title>369 Task Post</title>",
            f"<style>{CSS}</style></head><body><main>",
            "<h1>369 Task Post</h1>",
            "<p class='sub'>Every task stands with its rung. Verified is "
            "rung 3 with all three layers standing; complete is rung 9. "
            "Anything less is labelled as what it is.</p>",
            "<div class='summary'>"]
    body += [f"<div class='tile'><b>{n}</b><span>{esc(label)}</span></div>"
             for label, n in tiles]
    body.append("</div>")
    # Failures and unreadables first: what needs a hand stands on top.
    order = {8: 0, 0: 1, 7: 2, 9: 3}
    for path, error in [(p, e) for p, _, e in bad]:
        body.append(unreadable_panel(path, error))
    for path, d, _ in sorted(
            [e for e in entries if e[1] is not None],
            key=lambda e: (order.get(e[1].get("stamp"), 1),
                           str(e[1].get("task")))):
        body.append(task_panel(path, d))
    if not entries:
        body.append("<p class='sub'>No results were given to the Post.</p>")
    body.append(f"<footer>Built {esc(now)} by ladder-post.py from "
                f"{len(entries)} result file(s). A standing ladder proves the "
                "checks in each config ran and passed; it does not prove "
                "the checks were the right ones.</footer>")
    body.append("</main></body></html>")
    return "\n".join(body) + "\n"


def main(argv):
    args = argv[1:]
    out = "ladder-post.html"
    if "-o" in args:
        i = args.index("-o")
        if i + 1 >= len(args):
            print("usage: ladder-post.py RESULT.json [...] [-o OUT.html]")
            return 2
        out = args[i + 1]
        del args[i:i + 2]
    if not args or args[0] in ("-h", "--help"):
        print("usage: ladder-post.py RESULT.json [...] [-o OUT.html]")
        return 0 if args else 2
    entries = load(args)
    page = render(entries)
    try:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(page)
    except OSError as exc:
        print(f"POST NOT WRITTEN: {exc}")
        return 2
    bad = sum(1 for _, d, _ in entries if d is None)
    print(f"369 Task Post written to {out} — {len(entries)} result(s)"
          + (f", {bad} unreadable (shown on the page)" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
