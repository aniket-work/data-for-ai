#!/usr/bin/env python3
"""Order management system REST API (Sales Operations' operational source). Data stays here; agents call the API.

Run: python foundation/oms_api.py   -> http://127.0.0.1:5062
"""
import os, sys, sqlite3
from flask import Flask, jsonify, request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from common import OMS_DB

app = Flask(__name__)
def q(sql, args=()):
    con = sqlite3.connect(f"file:{OMS_DB}?mode=ro", uri=True); con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(sql, args)]; con.close(); return rows

@app.get("/health")
def health():
    r = q("SELECT last_event_at FROM sync_status WHERE source='oms'")[0]
    return jsonify(system="order-management", status="up", last_event_at=r["last_event_at"])

@app.get("/customers")
def customers():
    region = request.args.get("region")
    rows = q("SELECT * FROM customers" + (" WHERE region=?" if region else "") + " ORDER BY customer_id", (region,) if region else ())
    return jsonify(rows)

@app.get("/customers/<cid>")
def customer(cid):
    rows = q("SELECT * FROM customers WHERE customer_id=?", (cid,))
    return (jsonify(rows[0]), 200) if rows else (jsonify(error="not found"), 404)

@app.get("/orders")
def orders():
    cid, status = request.args.get("customer_id"), request.args.get("status")
    sql, args = "SELECT * FROM orders WHERE 1=1", []
    if cid: sql += " AND customer_id=?"; args.append(cid)
    if status: sql += " AND status IN (%s)" % ",".join("?" * len(status.split(","))); args += status.split(",")
    return jsonify(q(sql + " ORDER BY order_date DESC", args))

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5062, debug=False)
