"""A small query engine for an Apache OSSIE semantic model (teaching helper, NOT part of Apache OSSIE).
It reads the OSSIE YAML, resolves metrics, dimensions and relationships, writes DuckDB SQL and runs it. Nothing is hard-coded to this lesson."""
import datetime as dt, pathlib, re
import duckdb, yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = ROOT / "okf" / "models" / "tarnwick_pdm.semantic_model.yaml"
DB = ROOT / "data" / "tarnwick.duckdb"
AGG_RE = re.compile(r"AGG\(\s*([a-z_]+)\.([a-z_]+)\s*\)")

def qualify(expr, alias, fields):
    """Prefix bare field names in an expression with alias. (string literals are left alone)"""
    out = []
    for i, part in enumerate(re.split(r"('(?:[^']|'')*')", expr)):
        if i % 2: out.append(part); continue
        out.append(re.sub(r"\b(" + "|".join(sorted(fields, key=len, reverse=True)) + r")\b(?!\s*\()", lambda m: f"{alias}.{m.group(1)}", part))
    return "".join(out)

class OssieEngine:
    def __init__(self, model_path=MODEL, db_path=DB):
        self.doc = yaml.safe_load(pathlib.Path(model_path).read_text())
        self.name = self.doc["name"]
        self.ds = {d["name"]: d for d in self.doc["datasets"]}
        self.rels = self.doc.get("relationships", [])
        self.ds_metrics = {m["name"]: (d["name"], m) for d in self.doc["datasets"] for m in d.get("metrics", [])}
        self.model_metrics = {m["name"]: m for m in self.doc.get("metrics", [])}
        self.con = duckdb.connect(str(db_path), read_only=True)

    # ---------- catalogue (what the agent may ask for)
    def catalogue(self):
        out = []
        for n, (d, m) in self.ds_metrics.items():
            out.append(dict(name=n, scope="dataset", dataset=d, sql=m["expression"]["sql"], description=m.get("description", ""), synonyms=m.get("ai_context", {}).get("synonyms", [])))
        for n, m in self.model_metrics.items():
            out.append(dict(name=n, scope="model", dataset=None, sql=m["expression"]["sql"], description=m.get("description", ""), synonyms=m.get("ai_context", {}).get("synonyms", [])))
        return out
    def dimensions(self):
        return sorted({f["name"] for d in self.doc["datasets"] for f in d["fields"] if "dimension" in f})

    # ---------- planning
    def _fields(self, ds): return [f["name"] for f in self.ds[ds]["fields"]]
    def _time_field(self, ds):
        for f in self.ds[ds]["fields"]:
            if f.get("dimension", {}).get("is_time"): return f["name"]
    def _path(self, src, target_field):
        """join path from dataset src to a dataset that has target_field (BFS over many-to-one relationships)."""
        if target_field in self._fields(src): return src, []
        seen, q = {src}, [(src, [])]
        while q:
            cur, path = q.pop(0)
            for r in self.rels:
                if r["from"] == cur and r["to"] not in seen:
                    np_ = path + [r]
                    if target_field in self._fields(r["to"]): return r["to"], np_
                    seen.add(r["to"]); q.append((r["to"], np_))
        raise ValueError(f"dimension '{target_field}' cannot be reached from dataset '{src}'")
    def _cte(self, ds, metric_names, dims, filters, start, end):
        joins, aliases = [], {ds}
        def ref(field):
            tgt, path = self._path(ds, field)
            for r in path:
                if r["to"] not in aliases:
                    on = " AND ".join(f"{r['from']}.{a} = {r['to']}.{b}" for a, b in zip(r["from_columns"], r["to_columns"]))
                    joins.append(f"JOIN {self.ds[r['to']]['source']} AS {r['to']} ON {on}"); aliases.add(r["to"])
            return f"{tgt}.{field}"
        dim_sql = [f"{ref(d)} AS {d}" for d in dims]
        met_sql = []
        for m in metric_names:
            _, md = self.ds_metrics[m]
            met_sql.append(f"{qualify(md['expression']['sql'], ds, self._fields(ds))} AS {m}")
        where = []
        tf = self._time_field(ds)
        if start and tf: where.append(f"{ds}.{tf} >= DATE '{start}'")
        if end and tf: where.append(f"{ds}.{tf} <= DATE '{end}'")
        for k, v in (filters or {}).items():
            vals = v if isinstance(v, (list, tuple)) else [v]
            lit = ", ".join("'" + str(x).replace("'", "''") + "'" for x in vals)
            where.append(f"{ref(k)} IN ({lit})")
        sql = f"SELECT {', '.join(dim_sql + met_sql)}\nFROM {self.ds[ds]['source']} AS {ds}" + ("".join("\n" + j for j in joins)) + \
              (("\nWHERE " + " AND ".join(where)) if where else "") + (f"\nGROUP BY {', '.join(str(i + 1) for i in range(len(dims)))}" if dims else "")
        return sql
    def compile(self, metrics, dims=(), filters=None, start=None, end=None, order_by=None, desc=True, limit=None):
        dims = list(dims)
        need = {}   # dataset -> [metric]
        outputs = []
        for m in metrics:
            if m in self.ds_metrics:
                need.setdefault(self.ds_metrics[m][0], []).append(m); outputs.append(m)
            elif m in self.model_metrics:
                for ds, mm in AGG_RE.findall(self.model_metrics[m]["expression"]["sql"]):
                    if mm not in need.setdefault(ds, []): need[ds].append(mm)
                outputs.append(m)
            else: raise ValueError(f"unknown metric '{m}'")
        ctes = {ds: self._cte(ds, ms, dims, filters, start, end) for ds, ms in need.items()}
        names = {ds: f"q_{ds}" for ds in ctes}
        first = list(ctes)[0]
        frm = names[first]
        for ds in list(ctes)[1:]:
            frm += f" FULL JOIN {names[ds]} USING ({', '.join(dims)})" if dims else f" CROSS JOIN {names[ds]}"
        sel = list(dims)
        for m in outputs:
            if m in self.ds_metrics: sel.append(f"{names[self.ds_metrics[m][0]]}.{m} AS {m}")
            else:
                expr = AGG_RE.sub(lambda mo: f"COALESCE({names[mo.group(1)]}.{mo.group(2)}, 0)", self.model_metrics[m]["expression"]["sql"])
                sel.append(f"{expr} AS {m}")
        sql = "WITH " + ",\n".join(f"{names[ds]} AS (\n{s}\n)" for ds, s in ctes.items()) + f"\nSELECT {', '.join(sel)}\nFROM {frm}"
        if order_by: sql += f"\nORDER BY {order_by}{' DESC' if desc else ''} NULLS LAST"
        elif dims: sql += f"\nORDER BY {', '.join(dims)}"
        if limit: sql += f"\nLIMIT {int(limit)}"
        return sql, dict(datasets=list(ctes), metrics=outputs, dims=dims)
    def query(self, metrics, dims=(), filters=None, start=None, end=None, order_by=None, desc=True, limit=None):
        sql, plan = self.compile(metrics, dims, filters, start, end, order_by, desc, limit)
        cur = self.con.execute(sql); cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, [x.isoformat() if isinstance(x, (dt.date, dt.datetime)) else x for x in r])) for r in cur.fetchall()]
        return dict(sql=sql, plan=plan, columns=cols, rows=rows)
