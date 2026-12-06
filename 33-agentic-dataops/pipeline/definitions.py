# SPDX-License-Identifier: MIT
"""Lumenford Transit fare pipeline, orchestrated by Dagster.

  routes (reference)
  raw_fare_taps        vendor export -> Parquet, as delivered     check: schema_contract (blocking)
  stg_fare_taps        typed by the data contract                 checks: required_not_null, fare_in_range,
                                                                          known_routes, unique_tap_id (blocking)
  fct_ridership_daily  route x day: boardings, fare revenue       checks: revenue_per_boarding,
                                                                          volume_vs_same_weekday (blocking)
  published_ridership  Parquet in serving/, read by Saiku         (only runs when every check above passed)

A failed blocking check stops everything downstream, so bad data is never published.
"""

from dagster import (AssetCheckResult, AssetCheckSeverity, AssetCheckSpec, AssetExecutionContext,
                     DailyPartitionsDefinition, Definitions, MaterializeResult, asset)

from pipeline import steps

PARTITIONS = DailyPartitionsDefinition(start_date="2026-11-01", end_date="2026-12-02")
STG_CHECKS = ["required_not_null", "fare_in_range", "known_routes", "unique_tap_id"]
FCT_CHECKS = ["revenue_per_boarding", "volume_vs_same_weekday"]


def env() -> steps.Env:
    return steps.Env()


def results(asset_key: str, checks: list[dict]) -> list[AssetCheckResult]:
    return [AssetCheckResult(asset_key=asset_key, check_name=c["check"], passed=bool(c["passed"]),
                             severity=AssetCheckSeverity.ERROR, metadata={"detail": c["detail"]}) for c in checks]


@asset(group_name="reference", kinds={"csv", "duckdb"}, description="Route list (reference data).")
def routes() -> MaterializeResult:
    return MaterializeResult(metadata={"routes": steps.load_routes(env())})


@asset(partitions_def=PARTITIONS, group_name="fares", kinds={"csv", "parquet"},
       description="The fare vendor's daily export, stored as delivered (all columns as text).",
       check_specs=[AssetCheckSpec("schema_contract", asset="raw_fare_taps", blocking=True,
                                   description="Every required contract column arrived.")])
def raw_fare_taps(context: AssetExecutionContext) -> MaterializeResult:
    day = context.partition_key
    e = env()
    meta = steps.load_raw(e, day)
    chk = steps.check_schema(e, day)
    detail = (f"missing {chk['missing']}; unexpected {chk['unexpected']}; export_version {chk['export_version']}"
              if not chk["passed"] else f"all required columns present (export_version {chk['export_version']})")
    return MaterializeResult(
        metadata={"rows": meta["rows"], "columns": ", ".join(meta["columns"]), "export_version": meta["export_version"]},
        check_results=[AssetCheckResult(check_name="schema_contract", passed=chk["passed"], severity=AssetCheckSeverity.ERROR,
                                        metadata={"detail": detail, "missing": ", ".join(chk["missing"]) or "-",
                                                  "unexpected": ", ".join(chk["unexpected"]) or "-"})])


@asset(partitions_def=PARTITIONS, group_name="fares", deps=[raw_fare_taps, routes], kinds={"duckdb"},
       description="Fare taps typed and renamed by the data contract (contracts/fare_taps.yaml).",
       check_specs=[AssetCheckSpec(n, asset="stg_fare_taps", blocking=True) for n in STG_CHECKS])
def stg_fare_taps(context: AssetExecutionContext) -> MaterializeResult:
    day = context.partition_key
    e = env()
    meta = steps.build_staging(e, day)
    return MaterializeResult(metadata=meta, check_results=results("stg_fare_taps", steps.check_staging(e, day)))


@asset(partitions_def=PARTITIONS, group_name="fares", deps=[stg_fare_taps], kinds={"duckdb"},
       description="Ridership per route and day: boardings, paid boardings, fare revenue (dollars), unique cards.",
       check_specs=[AssetCheckSpec(n, asset="fct_ridership_daily", blocking=True) for n in FCT_CHECKS])
def fct_ridership_daily(context: AssetExecutionContext) -> MaterializeResult:
    day = context.partition_key
    e = env()
    meta = steps.build_fact(e, day)
    return MaterializeResult(metadata=meta, check_results=results("fct_ridership_daily", steps.check_fact(e, day)))


@asset(partitions_def=PARTITIONS, group_name="serving", deps=[fct_ridership_daily], kinds={"parquet"},
       description="The checked partition, published as Parquet for the semantic layer (Saiku, Apache OSSIE model).")
def published_ridership(context: AssetExecutionContext) -> MaterializeResult:
    return MaterializeResult(metadata=steps.publish(env(), context.partition_key))


ASSETS = [routes, raw_fare_taps, stg_fare_taps, fct_ridership_daily, published_ridership]
defs = Definitions(assets=ASSETS)
