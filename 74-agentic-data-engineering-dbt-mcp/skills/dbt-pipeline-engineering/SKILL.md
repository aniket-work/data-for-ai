---
name: dbt-pipeline-engineering
description: Guardrails for AI agents building, repairing, and testing dbt pipelines via the dbt MCP server.
---

# dbt Pipeline Engineering Skill (VeloGrid Mobility)

## Mandatory Workflow
1. **Inspect before writing**: Always call `inspect_schema` and `get_lineage` via the dbt MCP server before editing SQL.
2. **Respect layer boundaries**: Fix upstream column renames ONLY in `models/staging/stg_*.sql`. Never patch raw column names inside marts.
3. **Verify join grain**: Follow `rules/join-grain-safety.md`. Never join a 1:N child table (such as `stg_promo_credits`) directly to a fact table without pre-aggregating to the parent primary key in `models/intermediate/`.
4. **Check metric governance**: Call `get_metric_definition` before writing revenue or KPI logic. If a metric's status is `pending_policy_signoff`, STOP and escalate to a human data engineer.
5. **Isolate & verify**: Always run `run_dbt` and `test_dbt` against the `dev_agent_pr` target schema first. Never merge to `prod` without passing all `unique`, `not_null`, `relationships`, and revenue reconciliation tests plus human PR review.
