# Lesson 72 · Data Versioning & Safe Sandboxes for AI Agents (lakeFS & DVC)

**Watch the video:** [Data Versioning & Safe Sandboxes for AI Agents: lakeFS vs DVC (Hands-On)](https://youtu.be/mg9g5-FzjWU)

<p align="center">
  <img src="thumbnail.jpg" alt="Lesson 72 Thumbnail: Data Versioning & AI Sandboxes (lakeFS & DVC)" width="78%">
</p>

## What You Will Build

At the fictional **Vespera Maritime Logistics**, an ML team trains a cold-chain risk-classification model on a **50,000-row Parquet dataset** (`datasets/fleet_telemetry.parquet`, 575,614 bytes). Giving autonomous AI agents direct write access to production data is a recipe for silent corruption.

This 100% local, zero-cloud-key hands-on lab runs **real lakeFS (Docker)** and **real DVC** side by side to demonstrate:

1. **Production baseline (`main`)**: 50,000 cold-chain container telemetry records committed to local lakeFS with SHA-256 verification.
2. **Instant zero-copy branching**: Create `agent-clean` (**13.83 ms**) and `agent-rogue` (**13.63 ms**) with **0 duplicated storage bytes** (identical physical object addresses).
3. **Rogue AI agent containment**: `prep-agent-09` drops 18,500 rows (-37%), injects 4,146 NaN temperatures and 350 impossible 185 °C spikes, and poisons 100% of `seal_breach` and `reroute_urgent` labels to `normal` — while production `main` stays **100% untouched**.
4. **Automated 5-rule pre-merge data-quality gate**: Blocks `agent-rogue` (**1/5**) and approves `agent-clean` (**5/5**, +2,500 verified rows + `thermal_margin_c`) for an **atomic merge** into `main` (52,500 rows, tagged `eu-ai-act-v1.1`).
5. **Instant time-travel & EU AI Act compliance**: Read the v1.0 baseline commit in **8.81 ms** and export a machine-readable **EU AI Act (Art. 10 & Art. 12)** compliance lineage manifest.
6. **Real DVC vs lakeFS side-by-side**: Track the exact same 50,000-row Parquet file with a **105-byte `.dvc` pointer** in Git and compare branch/time-travel latencies.

## Architecture

<p align="center">
  <img src="diagrams/architecture.png" alt="Zero-Copy AI Agent Sandboxes Architecture" width="96%">
</p>

## Live Workbench Preview

<p align="center">
  <img src="diagrams/workbench.png" alt="Vespera Maritime Agent Sandbox Workbench" width="96%">
</p>

## Measured Local Results

| Dimension | lakeFS (Object-Store Engine) | DVC (Git-Pointer Workflow) |
| --- | --- | --- |
| **Branch / Pointer** | **13.73 ms** avg (0 duplicated bytes) | **105-byte** `.dvc` MD5 pointer in Git |
| **Add / Commit** | Direct object-store commit | `dvc add`: 519.51 ms · `dvc push`: 377.83 ms |
| **Time-Travel to v1.0** | **8.81 ms** (by commit hash, 50,000 rows) | **443.68 ms** (`git checkout` + `dvc checkout`) |
| **Rogue Agent Gate** | **BLOCKED (1/5)** · `main` 100% untouched | — |
| **Clean Agent Gate** | **APPROVED (5/5)** · atomic merge -> 52,500 rows | — |
| **Sweet Spot** | Petabyte lakes, multi-agent sandboxes, pre-merge hooks | Local ML repos, Git-coupled code + model + data |

## Quickstart (100% Local, Zero Paid Cloud Keys)

### 1. Start Local lakeFS in Docker (Port 8072)

```bash
docker run -d --name l72-lakefs -p 8072:8000 \
  -e LAKEFS_BLOCKSTORE_TYPE=local \
  -e LAKEFS_BLOCKSTORE_LOCAL_PATH=/home/lakefs/data \
  -e LAKEFS_DATABASE_TYPE=local \
  -e LAKEFS_AUTH_ENCRYPT_SECRET_KEY=vespera-local-demo-key-72 \
  treeverse/lakefs:latest run --local-settings

# Initialize local demo credentials (once)
curl -s -X POST http://127.0.0.1:8072/api/v1/setup_lakefs \
  -H "Content-Type: application/json" \
  -d '{"username":"vespera_admin","key":{"access_key_id":"VESPERA_LOCAL_KEY_72","secret_access_key":"vespera_local_demo_token_72"}}'
```

### 2. Install Dependencies & Run Both Demos

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python dataset_generator.py
python lakefs_sandbox_demo.py
python dvc_side_by_side_demo.py
```

### 3. Launch the Interactive FastAPI Workbench

```bash
uvicorn app:app --host 127.0.0.1 --port 8572
# Open http://127.0.0.1:8572
```
