# SPDX-License-Identifier: MIT
"""Reference answers, computed straight from the RAW warehouse with hand-reviewed SQL.

This is deliberately independent of the serving layer and of Saiku, so the scorecard and
metrics_check.py can catch a wrong definition anywhere in the stack."""
from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]

NIGHTS = """
WITH n AS (
  SELECT r.*, g.loyalty_tier, CAST(unnest(generate_series(r.arrival_date, r.departure_date - INTERVAL 1 DAY, INTERVAL 1 DAY)) AS DATE) AS night
  FROM reservations r JOIN guests g USING (guest_id)
  WHERE r.status IN ('checked_out', 'in_house')          -- cancelled and no-show never occupy a room
)
SELECT *, rate_code NOT IN ('COMP', 'STAFF') AS paid FROM n
"""


def con() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(ROOT / "warehouse" / "wrenfield.duckdb"), read_only=True)


def kpis_by_property(c, start: str, end: str) -> dict[str, dict[str, float]]:
    """RevPAR, ADR, occupancy per hotel for stay nights in [start, end]."""
    rows = c.execute(f"""
      WITH n AS ({NIGHTS}), s AS (
        SELECT property_id, count(*) FILTER (WHERE paid) AS sold, sum(nightly_rate) FILTER (WHERE paid) AS rev
        FROM n WHERE night BETWEEN DATE '{start}' AND DATE '{end}' GROUP BY 1),
      a AS (SELECT property_id, sum(rooms_total - rooms_out_of_order) AS avail FROM room_inventory
            WHERE inv_date BETWEEN DATE '{start}' AND DATE '{end}' GROUP BY 1)
      SELECT p.property_name, s.sold, s.rev, a.avail FROM s JOIN a USING (property_id) JOIN properties p USING (property_id)
      ORDER BY 1""").fetchall()
    return {name: {"rooms_sold": sold, "room_revenue": rev, "rooms_available": avail,
                   "adr": rev / sold, "occupancy": sold / avail, "revpar": rev / avail} for name, sold, rev, avail in rows}


def totals(c, start: str, end: str) -> dict[str, float]:
    k = kpis_by_property(c, start, end)
    sold = sum(v["rooms_sold"] for v in k.values()); rev = sum(v["room_revenue"] for v in k.values())
    avail = sum(v["rooms_available"] for v in k.values())
    return {"rooms_sold": sold, "room_revenue": rev, "rooms_available": avail, "adr": rev / sold, "occupancy": sold / avail, "revpar": rev / avail}


def revenue_by_channel(c, start: str, end: str) -> list[tuple[str, float]]:
    return c.execute(f"""WITH n AS ({NIGHTS})
      SELECT ch.channel_name, round(sum(nightly_rate), 2) FROM n JOIN channels ch USING (channel_id)
      WHERE paid AND night BETWEEN DATE '{start}' AND DATE '{end}' GROUP BY 1 ORDER BY 2 DESC""").fetchall()


def nights_by_tier(c, tier: str, start: str, end: str) -> int:
    return c.execute(f"""WITH n AS ({NIGHTS}) SELECT count(*) FROM n
      WHERE paid AND loyalty_tier = '{tier}' AND night BETWEEN DATE '{start}' AND DATE '{end}'""").fetchone()[0]
