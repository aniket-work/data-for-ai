# 55 · Apache Iceberg: Why Open Table Formats Matter for the Future of AI Data Infrastructure

> **Video:** https://youtu.be/sU6uPuFJb_o

An AI model is only as reproducible as the data it learned from. This lesson builds one real **Apache Iceberg** table and shows, hands-on, why an open table format matters for AI: a metadata tree that skips files it does not need, snapshots you can travel back to, schema changes that never rewrite old files, instant rollback after a bad batch, and three different engines reading the same files with zero copies.

Everything is fictional and local: **Pellbrook Cold Chain**, a pharmaceutical cold-chain carrier that ships vaccines, insulin and biologics. A random forest model, **excursion-v1**, predicts which shipment legs will be rejected for temperature problems. All data is synthetic.

![architecture](architecture.png)

## The story in four snapshots

| Snapshot | What happens | Rows | Parquet files |
|---|---|---|---|
| S1 · s1_train_baseline | July to September, clean. excursion-v1 is trained here | 4,500 | 12 |
| S2 · s2_schema_evolved | A new feature column humidity_pct is added by metadata only, October is appended | 6,040 | 16 |
| S3 · s3_bad_batch | November lands; one carrier's loggers on firmware 4.2 write Fahrenheit into a Celsius column (400 rows) | 7,550 | 20 |
| S4 · rollback | main moves back to S2 in one metadata commit; S3 stays tagged for investigation | 6,040 | 16 |

## What is in the folder

| Path | What it is |
|---|---|
| run-local.sh | Starts the Iceberg REST catalog (SQLite-backed) on port 18551 and Trino on port 18552, both in Docker with host networking, both mounting the same lakehouse folder at /lakehouse |
| trino/ | Trino configuration: an Iceberg catalog that uses the REST catalog, local file system access |
| build_lakehouse.py | Generates the synthetic shipment legs, creates the table, writes S1, S2 and S3, trains excursion-v1, logs model runs, rolls back to S2 |
| lake.py | Shared helpers: snapshot ids from tags, snapshot views, metadata pruning plans, the model, and the same query in PyIceberg, DuckDB and Trino |
| inspect_tree.py | Walks the real files: catalog, metadata.json, manifest list (Avro), manifests (Avro, with column min/max), Parquet files |
| app/ | The console (FastAPI and one HTML page): Metadata Tree, Time Travel, Multi-Engine, Model Lineage |
| verify.py | 57 deterministic checks that recompute everything from the raw Parquet files, the manifests and all three engines |
| requirements.txt | Python packages |

## Run it

You need Python 3.12, Docker, and a folder /lakehouse for the table files (for example: sudo mkdir -p /lakehouse, then give your user write access to it).

~~~bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

# 1. start the REST catalog and Trino
./run-local.sh

# 2. build the table, snapshots, model and lineage
python build_lakehouse.py

# 3. check everything
python verify.py

# 4. open the console
python -m uvicorn app.server:app --host 127.0.0.1 --port 18553
~~~

Console: http://127.0.0.1:18553. Stop the containers with: docker stop l55-trino l55-iceberg-rest

DuckDB installs its iceberg extension on first use. If that download fails, fetch the iceberg and httpfs extension files once from https://extensions.duckdb.org into ~/.duckdb/extensions.

## Step by step

### 1. Walk the metadata tree

~~~bash
python inspect_tree.py S3
~~~

The catalog stores one pointer, the current metadata.json. That file lists the schemas, the partition spec (month of ship_date, region), the three snapshots, the tags and the current snapshot. Each snapshot points to a manifest list (Avro), and each manifest (Avro) lists Parquet files with their partition and the min/max of each column.

### 2. See metadata pruning

In the console, open **Metadata Tree**, choose **S3**, then a query:

- **Quebec, September** scans **1 of 20** files (376 rows): the partition values rule out the rest.
- **Logger p95 above 30 °C** scans **2 of 20** files (the November files for Ontario and Quebec, 400 rows): the column min/max in the manifests rule out the rest.

### 3. Travel through the snapshots

Open **Time Travel** and click S1 to S4.

| | S1 | S2 | S3 | S4 |
|---|---|---|---|---|
| Rows | 4,500 | 6,040 | 7,550 | 6,040 |
| Columns | 12 | 13 | 13 | 13 |
| excursion-v1 F1, holdout | 0.8382 | 0.8351 | 0.7557 | 0.8351 |
| excursion-v1 F1, newest month | 0.8814 (Sep) | 0.7880 (Oct) | **0.4719 (Nov)** | 0.7880 (Oct) |

In S3 the model flags 564 November lots while only 271 were really spoiled. The same snapshot ids can be queried from SQL:

~~~sql
-- Trino
SELECT count(*) FROM lake.cold_chain.shipment_legs FOR VERSION AS OF 1234567890;
-- DuckDB
SELECT count(*) FROM lake.cold_chain.shipment_legs AT (VERSION => 1234567890);
~~~

(Replace 1234567890 with a snapshot id shown in the console.)

### 4. Read the same table with three engines

Open **Multi-Engine** and run the query live. PyIceberg + PyArrow, DuckDB and Trino return identical results for every snapshot (legs, rejected lots, average logger p95 and transit hours by region), and the results match a recount straight from the Parquet files. The table is 20 Parquet files on disk in total.

### 5. Follow the model lineage

Open **Model Lineage**. Training runs live in their own Iceberg table, cold_chain.model_runs, and Trino joins them to the snapshot history. Run-002 retrained excursion-v1 from the S1 tag while S3 was live: same data hash, same accuracy, same F1.

## Notes

- Snapshot ids are new every time the table is rebuilt; the tags s1_train_baseline, s2_schema_evolved and s3_bad_batch stay the same.
- A rollback does not fix the upstream feed. Repair the source as well.
- The lakehouse runs on local files, not a cloud object store.

## Sources

- Apache Incubator proposal for Iceberg (2018): design goals and the Netflix Atlas benchmark.
- Apache Incubator project status for Iceberg: incubation 16 November 2018, graduation 20 May 2020.
