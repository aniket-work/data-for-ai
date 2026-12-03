#!/usr/bin/env python3
"""Ungrounded text-to-SQL agent: the model sees only table and column names. No definitions, no ontology."""
import os, re, sys, requests, psycopg

DSN = os.environ.get("CK_DSN") or "postgresql://{user}@{host}:{port}/{db}".format(
    user=os.environ.get("PGUSER", "postgres"),
    host=os.environ.get("PGHOST", "127.0.0.1"),
    port=os.environ.get("PGPORT", "5433"),
    db=os.environ.get("PGDATABASE", "copperkettle"),
)
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("CK_MODEL", "qwen2.5:7b-instruct")

def ddl(cur):
    cur.execute(
        """SELECT table_schema||'.'||table_name,
                  string_agg(column_name||' '||data_type, ', ' ORDER BY ordinal_position)
           FROM information_schema.columns
           WHERE table_schema IN ('catalog','sales','billing')
           GROUP BY 1 ORDER BY 1"""
    )
    return "\n".join(f"{t}({c})" for t, c in cur.fetchall())

def main(q):
    with psycopg.connect(DSN, autocommit=True) as con, con.cursor() as cur:
        schema = ddl(cur)
        print(f"\nQuestion : {q}\nAgent sees: {len(schema.splitlines())} tables, column names only, no definitions\n")
        r = requests.post(
            f"{OLLAMA}/api/chat",
            json={
                "model": MODEL,
                "stream": False,
                "options": {"temperature": 0, "num_ctx": 4096},
                "messages": [
                    {"role": "system", "content": "You write one PostgreSQL SELECT query that answers the question. Use the most obvious column names as they appear in the schema: revenue uses the total column, and an active customer uses the is_active flag. Reply with SQL only, no prose, no markdown.\nSchema:\n" + schema},
                    {"role": "user", "content": q},
                ],
            },
            timeout=600,
        )
        r.raise_for_status()
        sql = re.sub(r"^```\w*\n?|```$", "", r.json()["message"]["content"].strip()).strip()
        print("SQL written by the agent:\n" + sql + "\n")
        cur.execute("SET default_transaction_read_only = on")
        cur.execute(sql)
        print("Result:", cur.fetchall()[:5])

if __name__ == "__main__":
    main(" ".join(sys.argv[1:]) or "What was our revenue in October 2026?")
