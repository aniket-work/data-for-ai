"""Text-to-SQL, opened up: run a question through every stage and print what each stage produced.

  python t2s/ask.py "Which instrument has the most students?"
  python t2s/ask.py --demo 1 --present        # the video questions, one stage per screen
  python t2s/ask.py --demo 3                  # demo 3 runs WITHOUT schema linking, to show what goes wrong

Every artifact is saved in runs/<name>/ (parse, link, prompt, raw model output, SQL per attempt, result, checks).
Model: any OpenAI-compatible chat endpoint (LLM_URL, default llama.cpp on 127.0.0.1:8799).
"""
import sys, json, time, argparse, pathlib
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.syntax import Syntax
from rich.text import Text
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import stages as S
from gold import DEMO, compare
from catalog import TABLES

P, Y, M = "#FF8FB1", "#D9F99D", "#94A3B8"          # pink = stages and answers, citron = checks that pass, slate = detail
con = Console(highlight=False, width=152)
NAMES = ["parse", "link", "prompt", "generate", "validate", "safety", "execute", "repair", "verify"]
TITLES = ["Parse the question", "Link the schema", "Build the prompt", "Generate SQL", "Parse and validate",
          "Safety checks", "Execute", "Repair", "Verify the result"]


class Run:
    def __init__(self, name, present, pace):
        self.dir = pathlib.Path(__file__).resolve().parent.parent / "runs" / name; self.dir.mkdir(parents=True, exist_ok=True)
        for f in self.dir.iterdir(): f.unlink()
        self.present, self.pace, self.log = present, pace, open(self.dir / "stages.jsonl", "w")

    def save(self, fname, data):
        (self.dir / fname).write_text(data if isinstance(data, str) else json.dumps(data, indent=1, default=str))

    def stage(self, n, note=""):
        if self.present: con.clear()
        strip = Text()
        for i, nm in enumerate(NAMES, 1):
            strip.append(f" {i} {nm} ", style=f"bold #0B1120 on {P}" if i == n else (f"{M}" if i < n else "#475569"))
            strip.append(" ")
        con.print(strip)
        con.print(Text(f"STAGE {n} of 9 · {TITLES[n - 1].upper()}" + (f"  {note}" if note else ""), style=f"bold {P}"))
        con.print(Text(f"Q: {self.question}", style=M)); con.print()
        self.log.write(json.dumps(dict(stage=n, note=note, t=time.time())) + "\n"); self.log.flush()

    def pause(self, k=1.0):
        if self.present: time.sleep(self.pace * k)


def kv(rows):
    t = Table.grid(padding=(0, 2)); t.add_column(style=M, no_wrap=True); t.add_column()
    for k, v in rows: t.add_row(k, v)
    return t


def show_sql(sql, title, border=M):
    return Panel(Syntax(sql, "sql", theme="ansi_dark", word_wrap=True, background_color="default"), title=title, title_align="left", border_style=border, width=148)


def run(question, name="adhoc", no_schema=False, present=False, pace=4.0, gold=None, max_repairs=2):
    R = Run(name, present, pace); R.question = question
    con.print(Panel(question, title="question", title_align="left", border_style=P, width=148)); R.pause(0.5)
    # 1 parse
    R.stage(1); p = S.parse_question(question); R.save("01_parse.json", p)
    con.print(kv([("intent", ", ".join(p["intent"]) or "-"),
                  ("time", f"{p['time']['text']}  ->  {p['time']['start']} <= date < {p['time']['end']}" if p["time"] else "-"),
                  ("values", "  ".join(f"'{v['value']}' -> {v['column']}" for v in p["values"]) or "-"),
                  ("business words", "  ".join(f"{t['word']} -> {t['column']}" for t in p["terms"]) or "-"),
                  ("keywords", " ".join(p["tokens"]))])); R.pause()
    # 2 link
    R.stage(2, "(skipped: no schema, table names only)" if no_schema else "")
    link = S.link_schema(p); R.save("02_link.json", link)
    if not no_schema:
        t = Table(box=None, padding=(0, 2), header_style=M); t.add_column("table"); t.add_column("score", justify="right"); t.add_column(""); t.add_column("kept"); t.add_column("why")
        for r in link["ranked"]:
            kept = "linked" if r["table"] in link["picked"] else ("bridge" if r["table"] in link["bridges"] else "")
            st = f"bold {P}" if kept == "linked" else (Y if kept == "bridge" else "#64748B")
            t.add_row(Text(r["table"], style=st), f"{r['score']:.2f}", Text("█" * int(r["score"] * 6), style=st), Text(kept, style=st),
                      Text(", ".join(r["why"])[:92], style=M))
        con.print(t); con.print()
        con.print(kv([("join path", "   ".join(link["joins"])), ("sent to the model", f"{len(link['tables'])} of {len(TABLES)} tables")]))
    else:
        con.print(Text("The model only gets the list of table names. No columns, no keys, no values.", style=M))
    R.pause()
    # 3 prompt
    msgs, shots = S.build_prompt(p, link, no_schema); R.save("03_prompt.txt", "\n\n".join(f"[{m['role']}]\n{m['content']}" for m in msgs))
    user = msgs[1]["content"]; cut = user.find("Example 1:")
    R.stage(3, "(1/2: rules and schema slice)" if cut > 0 else "")
    con.print(Panel(Text(msgs[0]["content"], style=M), title="system message", title_align="left", border_style="#334155", width=148))
    con.print(Panel(Text(user if cut < 0 else user[:cut].rstrip()), title="user message", title_align="left", border_style=P, width=148))
    if cut > 0:
        R.pause(); R.stage(3, "(2/2: few-shot examples, picked by similarity)")
        con.print(kv([(f"example {i}", f"similarity {s:.2f} · {q}") for i, (s, q, _) in enumerate(shots, 1)])); con.print()
        con.print(Panel(Text(user[cut:]), title="user message (continued)", title_align="left", border_style=P, width=148))
    R.pause()
    messages, attempt, final, result, tree = list(msgs), 0, None, None, None
    while True:
        attempt += 1
        # 4 generate
        R.stage(4, f"(attempt {attempt})")
        with con.status("[#94A3B8]waiting for the local model…", spinner="dots"):
            g = S.generate(messages)
        R.save(f"04_raw_output_attempt{attempt}.txt", g["raw"])
        title = f"raw model output · {g['seconds']} s · {g['prompt_tokens']} prompt tokens in, {g['output_tokens']} out"
        lines = g["raw"].strip().splitlines()
        if len(lines) <= 28:
            con.print(Panel(Text("\n".join(lines)), title=title, title_align="left", border_style="#334155", width=148))
        else:                                   # long answers: two columns, so one screen still shows all of it
            h = (len(lines) + 1) // 2; grid = Table.grid(padding=(0, 1)); grid.add_column(width=73); grid.add_column(width=73)
            grid.add_row(Panel(Text("\n".join(lines[:h])), title=title, title_align="left", border_style="#334155"),
                         Panel(Text("\n".join(lines[h:])), title="(continued)", title_align="left", border_style="#334155"))
            con.print(grid)
        fence = "```" in g["raw"]
        con.print(Text(f"✓ extracted {len(g['sql'].splitlines())} lines of SQL" + (" from the ```sql code block" if fence else " (no code block, taken from the first SELECT)"), style=Y))
        R.save(f"04_sql_attempt{attempt}.sql", g["sql"]); R.pause()
        messages.append({"role": "assistant", "content": g["raw"]})
        try:
            # 5 validate
            R.stage(5, f"(attempt {attempt})"); tree, info = S.validate(g["sql"]); R.save(f"05_ast_attempt{attempt}.txt", repr(tree))
            con.print(kv([("statement", info["type"]), ("tables", ", ".join(info["tables"])),
                          ("columns", Text(", ".join(info.get("columns", [])), style=Y)),
                          ("joins", "\n".join(info.get("joins", [])) or "-"), ("filters", "\n".join(info.get("where", [])) or "-"),
                          ("aggregates", ", ".join(info.get("aggregates", [])) or "-"), ("group by", ", ".join(info.get("group_by", [])) or "-")]))
            con.print(Text("✓ parsed by sqlglot, every column resolved to a real table", style=f"bold {Y}")); R.pause()
            # 6 safety
            R.stage(6); safe_sql, checks = S.safety(tree); R.save(f"06_safe_attempt{attempt}.sql", safe_sql)
            con.print(kv([(Text("✓", style=f"bold {Y}"), c) for c, ok in checks])); con.print()
            con.print(show_sql(S.sqlglot.transpile(safe_sql, read="sqlite", write="sqlite")[0], "SQL that will run (rewritten by the safety stage)", Y)); R.pause()
            # 7 execute
            R.stage(7); result = S.execute(safe_sql); R.save(f"07_result_attempt{attempt}.json", result)
            t = Table(header_style=f"bold {M}", border_style="#334155")
            for c in result["columns"]: t.add_column(c)
            for r in result["rows"][:10]: t.add_row(*[f"{v:,.2f}" if isinstance(v, float) else str(v) for v in r])
            con.print(t); con.print(Text(f"{result['row_count']} row(s) in {result['ms']} ms · read-only connection, 30 s and 256 MB limits", style=M)); R.pause()
            # 9 verify (fan-out etc.)
            R.stage(9, f"(attempt {attempt})"); vchecks = S.verify(tree, result, p); R.save(f"09_verify_attempt{attempt}.json", vchecks)
            for nm, ok, det in vchecks:
                con.print(Text(f"{'✓' if ok else '✗'} {nm}: ", style=f"bold {Y if ok else P}") + Text(det, style=M if ok else P))
            bad = [c for c in vchecks if not c[1] and c[0] in ("no fan-out under aggregates", "joins follow declared keys", "the answer is not empty", "one row for a single total")]
            if bad:
                kind = {"no fan-out under aggregates": "fan-out", "joins follow declared keys": "join not on a key",
                        "one row for a single total": "wrong shape"}.get(bad[0][0], "empty answer")
                raise S.StageError(9, kind, bad[0][2], bad[0][2].split("; ", 1)[1] if kind == "empty answer" and "; " in bad[0][2] else "")
            final = safe_sql; break
        except S.StageError as e:
            con.print(); con.print(Panel(Text(f"{e.kind}: {e.message}" + (f"\nhint: {e.hint}" if e.hint else ""), style=f"bold {P}"),
                                         title=f"✗ stopped at stage {e.stage}", title_align="left", border_style=P, width=148))
            R.save(f"error_attempt{attempt}.txt", f"{e.stage} {e.kind}: {e.message}\n{e.hint}"); R.pause()
            if attempt > max_repairs:
                con.print(Text(f"gave up after {max_repairs} repairs", style=f"bold {P}")); break
            # 8 repair
            R.stage(8, f"(repair {attempt} of {max_repairs})"); msg = S.repair_message(e, g["sql"]); R.save(f"08_repair_{attempt}.txt", msg)
            con.print(Panel(Text(msg), title="sent back to the model (same conversation)", title_align="left", border_style=P, width=148))
            messages.append({"role": "user", "content": msg}); R.pause()
    if gold and final:
        g_rows = S.execute(gold)["rows"]; ok = compare(g_rows, result["rows"])
        gtxt = "; ".join(" | ".join(f"{v:,.2f}" if isinstance(v, float) else str(v) for v in r) for r in g_rows[:4])
        con.print(Text(f"{'✓' if ok else '✗'} gold check vs hand-written SQL: {'same answer' if ok else 'DIFFERENT'} · gold: {gtxt}",
                       style=f"bold {Y if ok else P}"))
        R.save("gold.json", dict(ok=ok, gold=g_rows))
    if final:
        fmt = lambda v: f"{v:,.2f}" if isinstance(v, float) else str(v)
        con.print(Panel(Text("\n".join("  |  ".join(fmt(v) for v in r) for r in result["rows"][:6]), style=f"bold {P}"), title=f"answer · {attempt} attempt(s) · artifacts in runs/{name}/",
                        title_align="left", border_style=P, width=148))
    R.log.write(json.dumps(dict(stage="end", t=time.time())) + "\n"); R.log.close()
    return final, result


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("question", nargs="?"); ap.add_argument("--demo", type=int)
    ap.add_argument("--no-schema", action="store_true"); ap.add_argument("--present", action="store_true"); ap.add_argument("--pace", type=float, default=4.0)
    a = ap.parse_args()
    if a.demo:
        d = DEMO[a.demo]; run(d["q"], f"q{a.demo}", d.get("no_schema", False) or a.no_schema, a.present, a.pace, d["gold"], d.get("max_repairs", 2))
    else:
        run(a.question, "adhoc", a.no_schema, a.present, a.pace)


if __name__ == "__main__":
    main()
