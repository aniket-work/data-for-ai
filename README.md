<p align="center">
  <a href="https://www.youtube.com/@data-4-ai">
    <img src="assets/readme/banner.png" alt="Data for AI: hands-on tutorials on the data that powers AI. Learn, build, publish, iterate." width="100%">
  </a>
</p>

<p align="center">
  <a href="https://www.youtube.com/@data-4-ai"><img src="https://img.shields.io/badge/YouTube-Data%20for%20AI-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube channel: Data for AI"></a>
  <a href="#-video-catalog"><img src="https://img.shields.io/badge/Lessons-13-34D399?style=for-the-badge" alt="13 lessons"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/aniket-work/data-for-ai?style=for-the-badge&color=0F766E" alt="MIT License"></a>
  <br>
  <a href="https://github.com/aniket-work/data-for-ai/commits/main"><img src="https://img.shields.io/github/last-commit/aniket-work/data-for-ai?style=flat-square&color=14B8A6" alt="Last commit"></a>
  <a href="https://github.com/aniket-work/data-for-ai/stargazers"><img src="https://img.shields.io/github/stars/aniket-work/data-for-ai?style=flat-square&color=14B8A6" alt="GitHub stars"></a>
  <img src="https://img.shields.io/badge/Microsoft%20Fabric-KQL-0F766E?style=flat-square" alt="Microsoft Fabric and KQL">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11 or later">
  <img src="https://img.shields.io/badge/Website-dataforai.club%20(coming%20soon)-64748B?style=flat-square" alt="Website dataforai.club, coming soon">
</p>

<h3 align="center">Learn the data side of AI by building it: one video, one runnable folder, one idea at a time.</h3>

<p align="center">
  <a href="#-about">About</a> ·
  <a href="#-learning-paths">Learning Paths</a> ·
  <a href="#-video-catalog">Video Catalog</a> ·
  <a href="#-getting-started">Getting Started</a> ·
  <a href="#-repo-structure">Repo Structure</a> ·
  <a href="#-roadmap">Roadmap</a> ·
  <a href="#-connect">Connect</a>
</p>

---

## 👋 About

**Data for AI** is a free, hands-on learning series about the data that AI systems depend on: how it is ingested and modelled, how its meaning is described, and how an AI agent gets the right context at the right time.

Every lesson comes in matching formats:

| Format | Where | What you get |
| --- | --- | --- |
| 🎬 **Video** | [YouTube: Data for AI](https://www.youtube.com/@data-4-ai) | A quick hands-on preview, the theory in plain words, then a detailed live demo and a recap |
| 💻 **Code** | This repository | One numbered folder per video with the sample data, scripts, queries, diagrams and slides |
| 🌐 **Guides** | `dataforai.club` (coming soon) | Written guides and learning paths that tie the videos and folders together |

<p align="center">
  <img src="assets/readme/ecosystem.png" alt="One topic, three formats: each video maps to its code folder and the catalog here links every video, and the upcoming dataforai.club website will index both. The loop is learn, build, publish, iterate." width="100%">
</p>

## 💡 Why Data for AI

- **AI is only as good as its data.** Models get the headlines, but real projects succeed or fail on ingestion, modelling, meaning and governance. That is the part this series teaches.
- **Build, don't just watch.** Every video has a folder you can run. Item names in the steps match the video so the two stay in sync.
- **Plain words first.** Terms like *ontology*, *semantic layer*, *knowledge graph* and *context layer* are explained side by side in small runnable examples, so the differences are easy to see.
- **Open and vendor-neutral where possible.** Track A uses Microsoft Fabric. Tracks B and C run locally with open tools such as Apache Ossie (incubating), DuckDB, dbt and MetricFlow, rdflib, networkx and llama.cpp, with no API key.
- **Honest teaching code.** Where a lesson writes its own helper or format, its README says so.

## 🧭 Learning Paths

<p align="center">
  <img src="assets/readme/learning-path.png" alt="Learning paths. Track A, Microsoft Fabric Real-Time Intelligence: 01 Create an Eventhouse and Ingest Data, 02 Tables and Materialized Views, 14 next: update policies and stored functions, coming soon. Track B, Semantics and Context for AI: 03 Ontology with Apache Ossie, 04 Semantic Model in Apache Ossie, 05 Context Layers for AI Agents, 06 One Business, Four Models, 07 One Disruption, Six Trends, 08 Semantic Layer with Saiku; then a semantic layer series on one fictional bank: 10 Bank Metrics with MetricFlow, 11 Text-to-SQL with WrenAI, 12 Semantic Layer with Cube; then 13 Context Engineering for AI Agents. Track C, Agentic Data Management: 09 Build an AI Data Engineering Agent." width="100%">
</p>

| Track | Lessons | Best for | You need |
| --- | --- | --- | --- |
| **A. Microsoft Fabric Real-Time Intelligence** | 01 → 02 | Data engineers moving event and telemetry data into Fabric with KQL | A Fabric workspace on a Fabric-enabled capacity |
| **B. Semantics and Context for AI** | 03 → 04 → 05 → 06 → 07 → 08 → 10 → 11 → 12 → 13 → 16 | Anyone who wants AI agents to understand business data: ontologies, semantic models, knowledge graphs, context layers, semantic layers, metrics layers, text-to-SQL on a semantic layer and governed access for AI agents, and context graphs | Python 3.11+ and Git (08 also needs Java 21+; 11, 12, 13 and 16 also need a local OpenAI-compatible model server; 12 also needs Node.js 20+) |
| **C. Agentic Data Management** | 09 | Anyone who wants AI agents to discover, clean, query and monitor data, with a human in the loop | Python 3.11+ and a local OpenAI-compatible model server (for example llama.cpp) |

<details>
<summary><b>Text version of the learning path (Mermaid)</b></summary>

```mermaid
flowchart LR
    subgraph A["Track A · Microsoft Fabric"]
        direction LR
        A1["01 · Eventhouse<br/>and ingest"] --> A2["02 · Tables and<br/>materialized views"] -.-> A3["14 · Update policies<br/>(coming soon)"]
    end
    subgraph B["Track B · Semantics and Context for AI"]
        direction LR
        B1["03 · Ontology<br/>(Apache Ossie)"] --> B2["04 · Semantic model<br/>(Apache Ossie)"] --> B3["05 · Context layers<br/>for AI agents"] --> B4["06 · One business,<br/>four models"] --> B5["07 · One disruption,<br/>six trends"] --> B6["08 · Semantic layer<br/>with Saiku"] --> B7["10 · Metrics layer<br/>with MetricFlow"] --> B8["11 · Text-to-SQL<br/>with WrenAI"] --> B9["12 · Semantic layer<br/>with Cube"] --> B10["13 · Context engineering<br/>for AI agents"]
    end
    subgraph C["Track C · Agentic Data Management"]
        direction LR
        C1["09 · AI data<br/>engineering agent"]
    end
    A1 -. "same IoT data" .-> B1
```

</details>

## 🎬 Video Catalog

Click a thumbnail to watch on YouTube. Durations are approximate.

<table>
  <tr>
    <th width="34%">Video</th>
    <th>What you build</th>
  </tr>
  <tr>
    <td><a href="https://youtu.be/4E5-xwSKkG0"><img src="https://img.youtube.com/vi/4E5-xwSKkG0/hqdefault.jpg" alt="Video 1 thumbnail" width="100%"></a></td>
    <td><b>01 · Create an Eventhouse and Ingest Data</b><br><sub>Track A · Microsoft Fabric · KQL · ~7 min</sub><br><br>Create an Eventhouse, load 6,000 rows of IoT telemetry into a <code>Telemetry</code> table with the Get data wizard, and prove the data landed with KQL.<br><br>📁 <a href="01-eventhouse-create-and-ingest/">01-eventhouse-create-and-ingest</a> · ▶️ <a href="https://youtu.be/4E5-xwSKkG0">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/YYVZEckY2gY"><img src="https://img.youtube.com/vi/YYVZEckY2gY/hqdefault.jpg" alt="Video 2 thumbnail" width="100%"></a></td>
    <td><b>02 · Tables and Materialized Views</b><br><sub>Track A · Microsoft Fabric · KQL · ~9 min</sub><br><br>Create a <code>SensorReadings</code> table with a KQL command, add duplicates on purpose, then build three materialized views: deduplicated rows, the latest reading per sensor, and hourly averages per city.<br><br>📁 <a href="02-tables-and-materialized-views/">02-tables-and-materialized-views</a> · ▶️ <a href="https://youtu.be/YYVZEckY2gY">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/TV70PHBNNPk"><img src="https://img.youtube.com/vi/TV70PHBNNPk/hqdefault.jpg" alt="Video 3 thumbnail" width="100%"></a></td>
    <td><b>03 · Ontology with Apache Ossie (incubating)</b><br><sub>Track B · Python · Apache Ossie · ~8 min</sub><br><br>Write a small IoT ontology, a semantic model and a mapping document, validate all three with the official Ossie schemas and validator, and use them to generate and run SQL.<br><br>📁 <a href="03-ontology-with-apache-ossie/">03-ontology-with-apache-ossie</a> · ▶️ <a href="https://youtu.be/TV70PHBNNPk">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/6fAn39bPZb0"><img src="https://img.youtube.com/vi/6fAn39bPZb0/hqdefault.jpg" alt="Video 4 thumbnail" width="100%"></a></td>
    <td><b>04 · Semantic Model in Apache Ossie (incubating)</b><br><sub>Track B · Python · Apache Ossie · DuckDB · ~8.5 min</sub><br><br>Go deep on the core semantic model: datasets, fields, keys, relationships, metrics and <code>ai_context</code>. Catch name-resolution mistakes and compile metrics into SQL that runs on DuckDB.<br><br>📁 <a href="04-semantic-model-with-apache-ossie/">04-semantic-model-with-apache-ossie</a> · ▶️ <a href="https://youtu.be/6fAn39bPZb0">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/DSXlY7Gruhg"><img src="https://img.youtube.com/vi/DSXlY7Gruhg/hqdefault.jpg" alt="Video 5 thumbnail" width="100%"></a></td>
    <td><b>05 · Context Layers for AI Agents</b><br><sub>Track B · Python · DuckDB · networkx · ~10 min</sub><br><br>Link data, semantics, ontology, governance and runtime memory into one graph, then answer agent questions through a context assembler: understand, retrieve, apply policies, compute, answer, remember.<br><br>📁 <a href="05-context-layers-for-ai/">05-context-layers-for-ai</a> · ▶️ <a href="https://youtu.be/DSXlY7Gruhg">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/3Nr_XUtVRY4"><img src="https://img.youtube.com/vi/3Nr_XUtVRY4/hqdefault.jpg" alt="Video 6 thumbnail" width="100%"></a></td>
    <td><b>06 · One Business, Four Models</b><br><sub>Track B · Python · RDF/OWL · DuckDB · ~9.5 min</sub><br><br>Model one fictional bike-share business as a taxonomy (SKOS), an ontology (OWL), a knowledge graph (RDF) and a semantic layer, ask all four the same questions, and score what each can answer.<br><br>📁 <a href="06-one-business-four-models/">06-one-business-four-models</a> · ▶️ <a href="https://youtu.be/3Nr_XUtVRY4">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/8ndA5hIxuEg"><img src="https://img.youtube.com/vi/8ndA5hIxuEg/hqdefault.jpg" alt="Video 7 thumbnail" width="100%"></a></td>
    <td><b>07 · One Flight Disruption, Six Data and AI Trends</b><br><sub>Track B · Python · networkx · ~12 min</sub><br><br>Run one airline disruption through six lenses: data residency, decision governance, AI governance, agentic streaming, agentic data quality and GraphRAG, then compare them on one scorecard.<br><br>📁 <a href="07-one-disruption-six-trends/">07-one-disruption-six-trends</a> · ▶️ <a href="https://youtu.be/8ndA5hIxuEg">Watch</a></td>
  <tr>
    <td><a href="https://youtu.be/TM_1xsWUr48"><img src="assets/readme/thumbnails/08-semantic-layer-with-saiku.jpg" alt="Video 8 thumbnail" width="100%"></a></td>
    <td><b>08 · The Semantic Layer, Hands-On with Saiku</b><br><sub>Track B · Saiku · Mondrian · MDX · ~11 min</sub><br><br>Model a fictional cinema chain as an OLAP cube, explore it in Saiku's web UI with a pivot, a drill-down and a chart, see the MDX and the SQL Mondrian generates, and ask the cube by name through Saiku's AI Query API.<br><br>📁 <a href="08-semantic-layer-with-saiku/">08-semantic-layer-with-saiku</a> · ▶️ <a href="https://youtu.be/TM_1xsWUr48">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/nl3S2voeCd0"><img src="assets/readme/thumbnails/09-ai-data-engineering-agent.jpg" alt="Video 9 thumbnail" width="100%"></a></td>
    <td><b>09 · Build an AI Data Engineering Agent, Hands-On</b><br><sub>Track C · Python · llama.cpp · DuckDB · ~11.5 min</sub><br><br>Build a local data agent on a 4B open model: it profiles messy raw files, cleans them into a curated table behind a human approval gate, answers with read-only SQL, writes a data contract, and quarantines a bad batch.<br><br>📁 <a href="09-ai-data-engineering-agent/">09-ai-data-engineering-agent</a> · ▶️ <a href="https://youtu.be/nl3S2voeCd0">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/_eirsNuqM4w"><img src="assets/readme/thumbnails/10-metricflow-banking-metrics.jpg" alt="Video 10 thumbnail" width="100%"></a></td>
    <td><b>10 · Define Bank Metrics Once with MetricFlow, Hands-On</b><br><sub>Track B · dbt · MetricFlow · DuckDB · ~12 min</sub><br><br>Define a fictional retail bank's metrics once in dbt semantic models (simple, ratio, derived and cumulative), query them by region, product, customer segment and time, read the SQL MetricFlow generates, and watch four teams' hand-written SQL drift. Part 1 of a three-part series on the same bank (11 WrenAI, 12 Cube).<br><br>📁 <a href="10-metricflow-banking-metrics/">10-metricflow-banking-metrics</a> · ▶️ <a href="https://youtu.be/_eirsNuqM4w">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/TSkL_apn34c"><img src="assets/readme/thumbnails/11-wrenai-semantic-text-to-sql.jpg" alt="Video 11 thumbnail" width="100%"></a></td>
    <td><b>11 · Text-to-SQL That Knows the Business: WrenAI's Semantic Layer, Hands-On</b><br><sub>Track B · WrenAI · llama.cpp · DuckDB · ~12 min</sub><br><br>Ask the same bank questions with the same local model two ways, from the raw schema and through WrenAI's semantic layer (MDL models, relationships, calculated fields, business rules), and score every answer by running its SQL against Lesson 10's MetricFlow numbers: raw 0/8, WrenAI 6/8. Part 2 of the bank series.<br><br>📁 <a href="11-wrenai-semantic-text-to-sql/">11-wrenai-semantic-text-to-sql</a> · ▶️ <a href="https://youtu.be/TSkL_apn34c">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/_yO8wqrezmA"><img src="assets/readme/thumbnails/12-cube-semantic-layer-ai-agent.jpg" alt="Video 12 thumbnail" width="100%"></a></td>
    <td><b>12 · Cube Semantic Layer: A Local AI Agent over MCP That Respects Access</b><br><sub>Track B · Cube · MCP · llama.cpp · DuckDB · ~15 min</sub><br><br>Put the same bank behind Cube Core: cubes, views and joins, access policies with row-level security per region and member masking, one model served over the SQL API, REST and GraphQL, and a local AI agent over MCP that only sees what its role allows (7/8 bank questions right as the executive). Part 3, wrapping up the bank series.<br><br>📁 <a href="12-cube-semantic-layer-ai-agent/">12-cube-semantic-layer-ai-agent</a> · ▶️ <a href="https://youtu.be/_yO8wqrezmA">Watch</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/rOq6GO1ihqg"><img src="assets/readme/thumbnails/13-context-engineering-for-ai-agents.jpg" alt="Video 13 thumbnail" width="100%"></a></td>
    <td><b>13 · Why Your AI Agent Doesn't Understand Your Business: The Context Engineering Problem</b><br><sub>Track B · Python · llama.cpp · SQLite</sub><br><br>Ask a fictional vet clinic chain's five business questions with the same local model three ways: raw schema only, a curated context layer (definitions, relationships, policies, metadata, permissions, history) with access enforced in code, and everything dumped in. Score every answer: raw 0/5, curated 5/5, polluted 2/5.<br><br>📁 <a href="13-context-engineering-for-ai-agents/">13-context-engineering-for-ai-agents</a> · ▶️ <a href="https://youtu.be/rOq6GO1ihqg">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/zbb1ywHqW2A"><img src="assets/readme/thumbnails/16-context-graphs-for-ai-agents.jpg" alt="Video 16 thumbnail" width="100%"></a></td>
    <td><b>16 · Context Graphs for AI Agents: Decision Traces Your Agent Can Query</b><br><sub>Track B · Python · NetworkX · llama.cpp · ~11 min</sub><br><br>Give a local agent a fictional cold-chain company's decision history two ways: plain RAG over documents and a context graph of entities, decision traces, policy versions and precedents. Score five questions: plain RAG 1/5, context graph 5/5, then write the new decision back and export the graph for Microsoft Fabric.<br><br>📁 <a href="16-context-graphs-for-ai-agents/">16-context-graphs-for-ai-agents</a> · ▶️ <a href="https://youtu.be/zbb1ywHqW2A">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/6Lx4JSycNIc"><img src="assets/readme/thumbnails/17-trustworthy-ai-with-semantica.jpg" alt="Video 17 thumbnail" width="100%"></a></td>
    <td><b>17 · Trustworthy AI with Semantica: Every Fact Cited, Every Decision Replayable</b><br><sub>Track B · Python · Semantica · llama.cpp · ~11 min</sub><br><br>A fictional home insurer triages five water-damage claims with the same local model two ways: plain RAG over the documents, and a Semantica-backed agent with provenance for every fact, conflict checks, policy versions in force, a rules check, a guardrail and a hash-chained audit record. Score: plain RAG 7/15, Semantica-backed 15/15, then tamper with the store and export the trail as PROV-O and tables for a Fabric lakehouse.<br><br>📁 <a href="17-trustworthy-ai-with-semantica/">17-trustworthy-ai-with-semantica</a> · ▶️ <a href="https://youtu.be/6Lx4JSycNIc">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/9TE_qgn4qWE"><img src="assets/readme/thumbnails/18-virtual-knowledge-graphs.jpg" alt="Video 18 thumbnail" width="100%"></a></td>
    <td><b>18 · Virtual Knowledge Graphs: Query Live Tables as a Graph, No Copy</b><br><sub>Track B · Ontop · SPARQL · PostgreSQL · ~11 min</sub><br><br>Give a fictional outdoor retailer's three legacy systems business meaning with an OWL 2 QL ontology and 13 mappings, then let Ontop rewrite SPARQL into one SQL query over the live tables, reasoning included. Measured against an ETL copy into a triple store: 235 MB copied vs nothing stored, stale vs live after 26 changes, and a renamed column fixed in two mapping lines. Plus how the same mapping points at a Microsoft Fabric Warehouse or SQL analytics endpoint.<br><br>📁 <a href="18-virtual-knowledge-graphs/">18-virtual-knowledge-graphs</a> · ▶️ <a href="https://youtu.be/9TE_qgn4qWE">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/hHz3NcQyBXM"><img src="assets/readme/thumbnails/19-supply-chain-semantic-model-dbt-metricflow.jpg" alt="Video 19 thumbnail" width="100%"></a></td>
    <td><b>19 · Supply Chain Semantic Model with dbt MetricFlow: Metric Queries, Dashboard and a Local AI Agent</b><br><sub>Track B · Apache Ossie · dbt MetricFlow · DuckDB · llama.cpp · ~12 min</sub><br><br>Take our Apache Ossie semantic model for a fictional distributor (9 datasets, 26 metrics) and consume it with dbt MetricFlow: metric queries by supplier and quarter, multi-hop filters, the generated SQL, saved queries exported to CSV and a dashboard built only from them. Every metric is recompiled to plain SQL and matches MetricFlow in every month (26/26). Then a local agent answers "Did Pangrove breach its SLA, and why?": on-time delivery 50.8% vs 92%, fill rate 93.6% vs 98%, cause from the incident report, credit $27,853.20.<br><br>📁 <a href="19-supply-chain-semantic-model-dbt-metricflow/">19-supply-chain-semantic-model-dbt-metricflow</a> · ▶️ <a href="https://youtu.be/hHz3NcQyBXM">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/39KPiE605VU"><img src="assets/readme/thumbnails/20-vector-databases-for-ai.jpg" alt="Video 20 thumbnail" width="100%"></a></td>
    <td><b>20 · Vector Databases for AI: Embeddings, HNSW, Hybrid Search and Local RAG</b><br><sub>Track B · Qdrant · pgvector · DuckDB · llama.cpp · ~10 min</sub><br><br>Turn a fictional bank's policy library into vectors, load it into Qdrant as a single binary (no Docker), and measure every trade-off live: similarity metrics, HNSW, IVF, int8 and product quantization with rescoring, chunking, metadata filters and the post-filter trap, and BM25 + vectors fused with RRF. Hybrid search finds the right page in the top 5 for 94% of questions (keywords 88%, vectors 91%), and a small local model goes from 0/8 to 7/8 correct with retrieval, every answer cited. pgvector and DuckDB vss run on the same 40,000 vectors.<br><br>📁 <a href="20-vector-databases-for-ai/">20-vector-databases-for-ai</a> · ▶️ <a href="https://youtu.be/39KPiE605VU">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/5r-Sm2JJBOA"><img src="assets/readme/thumbnails/21-banking-ossie-cube-superset.jpg" alt="Video 21 thumbnail" width="100%"></a></td>
    <td><b>21 · Bank KPIs from Apache OSSIE: Cube, ClickHouse and a Live Superset Dashboard</b><br><sub>Track B · Apache Ossie · Cube Core · ClickHouse · Apache Superset · ~11 min</sub><br><br>Start from a finished Apache Ossie package for a fictional bank (semantic model, ontology, mapping, validation) and serve it end to end: the official apache-ossie-cube converter writes the Cube model, ClickHouse holds the data, and Superset shows the OSSIE KPIs next to the ontology's business conditions and violation tiles. Live numbers: deposits 2,062,500, NPL ratio 2.38%, one customer at 50.7% of deposits against a 25% limit. Change one definition in the OSSIE model, regenerate, and the NPL ratio moves to 4.39% with no dashboard edits.<br><br>📁 <a href="21-banking-ossie-cube-superset/">21-banking-ossie-cube-superset</a> · ▶️ <a href="https://youtu.be/5r-Sm2JJBOA">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/tNREArdgAwA"><img src="assets/readme/thumbnails/22-banking-ossie-jena-sparql.jpg" alt="Video 22 thumbnail" width="100%"></a></td>
    <td><b>22 · Bank Knowledge Graph from Apache OSSIE: RDF, OWL and SPARQL in Apache Jena Fuseki</b><br><sub>Track B · Apache Ossie · RDF/OWL · Apache Jena Fuseki · SPARQL · ~12 min</sub><br><br>Start from a finished Apache Ossie package for a fictional bank and turn its ontology and ten CSV files into a knowledge graph: concepts become OWL classes, extends becomes subClassOf, and a small binding turns every row into an individual. Load the 722 triples into Apache Jena Fuseki and ask in SPARQL which customers reach a suspicious activity report within three hops (CU-1001 and CU-1003, through the 55% owner of account AC-2013). See what an OWL reasoner adds (1,764 triples, same business answers), then add one related-party row and watch the answer grow to three customers.<br><br>📁 <a href="22-banking-ossie-jena-sparql/">22-banking-ossie-jena-sparql</a> · 📐 <a href="22-banking-ossie-jena-sparql/docs/jena-architecture.png">Architecture diagram</a> · ▶️ <a href="https://youtu.be/tNREArdgAwA">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/uyWbsv6VzJo"><img src="assets/readme/thumbnails/23-insurance-ossie-saiku.jpg" alt="Video 23 thumbnail" width="100%"></a></td>
    <td><b>23 · Insurance Claim SLA KPIs from Apache OSSIE: Saiku on DuckDB</b><br><sub>Track B · Apache Ossie · Saiku · Apache Calcite · DuckDB · ~10.5 min</sub><br><br>Start from a finished Apache Ossie package for a fictional insurance claims team (three SLA metrics, five concepts) and let Saiku run it: one script loads the CSV data into DuckDB, binds the model for Saiku and starts it in Docker. Explore the metrics in the Query Editor and an Insurance Claims SLA dashboard with KPI, chart and ontology tiles: 2 open claims, 30.33 days to settle, breach rate 0.5. MetricFlow returns the same numbers from the same model. Close one claim late, rerun, and every tile moves (1, 32.86, 0.57).<br><br>📁 <a href="23-insurance-ossie-saiku/">23-insurance-ossie-saiku</a> · 📐 <a href="23-insurance-ossie-saiku/docs/saiku-architecture.png">Architecture diagram</a> · ▶️ <a href="https://youtu.be/uyWbsv6VzJo">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/9hdJS5ZM3Es"><img src="assets/readme/thumbnails/24-insurance-underwriting-saiku.jpg" alt="Video 24 thumbnail" width="100%"></a></td>
    <td><b>24 · P&amp;C Underwriting KPIs and Ontology from Apache OSSIE: Saiku, DuckDB and a Local LLM</b><br><sub>Track B · Apache Ossie · Saiku · Apache Calcite · DuckDB · MCP · Ollama · ~12 min</sub><br><br>Start from a finished Apache Ossie package for a fictional P&amp;C underwriting book that carries both a semantic model (12 KPIs) and an ontology (30 concepts: lines of business, products, coverages, a natural vs manmade peril taxonomy and party roles). Saiku runs the metrics over DuckDB in the Query Editor and an underwriting dashboard: combined ratio 0.86, loss ratio 0.66, expense ratio 0.20, retention 0.80; Personal Lines 0.78 vs Commercial Lines 1.04. Then fetch the ontology from Saiku's AI API and the MCP tool describe_ossie_ontology (the same 30 concepts) and let a local LLM on the same machine explain how policies, coverages and perils relate. Saiku serves the ontology as context; it is not an OWL reasoner.<br><br>📁 <a href="24-insurance-underwriting-saiku/">24-insurance-underwriting-saiku</a> · 📐 <a href="24-insurance-underwriting-saiku/docs/saiku-architecture.png">Architecture diagram</a> · ▶️ <a href="https://youtu.be/9hdJS5ZM3Es">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/gvI9FAhrXS4"><img src="assets/readme/thumbnails/25-retail-ossie-polaris.jpg" alt="Video 25 thumbnail" width="100%"></a></td>
    <td><b>25 · Apache Polaris Hands-On: Managing Apache OSSIE Semantic Models</b><br><sub>Track B · Apache Ossie · Apache Polaris · Apache Iceberg · ~8 min</sub><br><br>Start from a finished Apache Ossie package for a fictional retailer, Ashgrove Mercantile, that carries both a semantic model (12 retail KPIs) and an ontology (12 concepts: merchant, store and digital channels, customer, product, order, return and inventory). Register the model in Apache Polaris 1.9.1, list and inspect it, update it with entity-version, delete it, and register it again. The official Polaris Console shows catalog ashgrove, namespace retail and the Iceberg tables. A clearly labeled lesson companion UI calls the real semantic-model API and shows the ontology from the package beside the model Polaris stored. Polaris 1.9.1 catalogs version plus semantic_model only; it does not execute metrics and is not an OWL reasoner.<br><br>📁 <a href="25-retail-ossie-polaris/">25-retail-ossie-polaris</a> · 📐 <a href="25-retail-ossie-polaris/docs/polaris-architecture.png">Architecture diagram</a> · ▶️ <a href="https://youtu.be/gvI9FAhrXS4">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/XqZBkfYnmB4"><img src="assets/readme/thumbnails/26-semantica-context-layer.jpg" alt="Video 26 thumbnail" width="100%"></a></td>
    <td><b>26 · Semantica Hands-On: Building the Context Layer for AI</b><br><sub>Track B · Semantica · Official Explorer · Ollama · ~9 min</sub><br><br>Build a context layer for a fictional maintenance shop, Bramble Airworks, with Semantica 0.7.0: 28 entities and 72 relationships, policy versions, and decision traces. Start in the official Knowledge Explorer — live counts, a graph canvas, a temporal scrubber, and causal chains for an overturned deferral and a later ground decision. Then ask the same local model one trapped question twice: plain RAG says defer, citing an expired manual and a shop memo; the context pack says ground. Everything runs locally, with no paid API keys.<br><br>📁 <a href="26-semantica-context-layer/">26-semantica-context-layer</a> · 📐 <a href="26-semantica-context-layer/diagrams/context-layer.png">Architecture diagram</a> · ▶️ <a href="https://youtu.be/XqZBkfYnmB4">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/ZVcqbNPDBH0"><img src="assets/readme/thumbnails/27-text-to-sql-semantic-layer.jpg" alt="Video 27 thumbnail" width="100%"></a></td>
    <td><b>27 · Build a Text-to-SQL Agent Using a Semantic Layer (Hands-On)</b><br><sub>Track B · Text-to-SQL · Semantic layer · DuckDB · Ollama · ~10 min</sub><br><br>Put raw Text-to-SQL and a semantic-layer agent side by side on real revenue questions for a fictional SaaS company, Halcyon Cloud. Same local model, same DuckDB warehouse, every answer checked against the CFO-verified close. Raw SQL overstates Enterprise ARR by $1.18M, fails on NRR, names the wrong churn segment and counts void invoices; the governed agent only picks metrics from a YAML semantic layer and a compiler writes the SQL, so it matches the close every time and refuses an undefined metric. Everything runs locally, with no paid API keys.<br><br>📁 <a href="27-text-to-sql-semantic-layer/">27-text-to-sql-semantic-layer</a> · 📐 <a href="27-text-to-sql-semantic-layer/diagrams/text-to-sql-semantic-layer.png">Architecture diagram</a> · ▶️ <a href="https://youtu.be/ZVcqbNPDBH0">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/aGqvXJvb6y8"><img src="assets/readme/thumbnails/28-mcp-enterprise-data-layer.jpg" alt="Video 28 thumbnail" width="100%"></a></td>
    <td><b>28 · MCP Explained: How AI Agents Connect to Enterprise Data</b><br><sub>Track B · MCP · AI agents · Auth and permissions · DuckDB · Ollama · ~10 min</sub><br><br>Build a real MCP server for a fictional renewable energy operator, Tidewind Renewables, that exposes a DuckDB warehouse and a governed semantic catalog to a local AI agent. The agent discovers tools and resources, reads the metric catalog and calls governed metrics over Streamable HTTP; role-scoped bearer credentials, least-privilege checks and an audit log decide what each role may see. Same question, two roles: the analyst is denied, the ops lead is allowed; PII and writes are blocked for everyone. Also: MCP vs REST APIs vs data connectors vs agent-to-agent protocols. Everything runs locally, with no paid APIs.<br><br>📁 <a href="28-mcp-enterprise-data-layer/">28-mcp-enterprise-data-layer</a> · 📐 <a href="28-mcp-enterprise-data-layer/diagrams/mcp-enterprise-data-layer.png">Architecture diagram</a> · ▶️ <a href="https://youtu.be/aGqvXJvb6y8">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/a6RTWQb3XBU"><img src="assets/readme/thumbnails/29-nvidia-auto-ontology.jpg" alt="Video 29 thumbnail" width="100%"></a></td>
    <td><b>29 · NVIDIA Auto-Ontology Hands-On: Grounding AI Agents on Enterprise Data</b><br><sub>Track B · Auto-Ontology · Text-to-SQL · Certification · Postgres · Ollama · ~10 min</sub><br><br>Run the open-source NVIDIA Auto-Ontology library against a fictional specialty coffee roaster, Copperkettle Coffee Co., and show why an AI agent needs a certified meaning before it writes SQL. An ungrounded agent answers $31,164.93 for October revenue and counts 700 'active' customers off a stale flag. After an expert certifies Net Revenue and Active Subscribers, the same agent returns $24,292.65 from 330 shipped orders, and 234 subscribers, with the SQL and the steps. Also: three documented historical mismatches (NASA Mars Climate Orbiter, the Gimli Glider, Knight Capital) and the six ontology elements. Real Auto-Ontology UI, local models.<br><br>📁 <a href="29-nvidia-auto-ontology/">29-nvidia-auto-ontology</a> · 📐 <a href="29-nvidia-auto-ontology/diagrams/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/a6RTWQb3XBU">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/yJxrknO2J8A"><img src="assets/readme/thumbnails/30-realtime-data-ai-agents.jpg" alt="Video 30 thumbnail" width="100%"></a></td>
    <td><b>30 · Why AI Agents Need Real-Time Data, Not Yesterday's Data</b><br><sub>Track B · Kafka · Flink · Event-driven agents · Real-time decisions · ~10 min</sub><br><br>A shipment-delay event fires in Apache Kafka, Apache Flink enriches it and finds the affected orders, and an event-driven AI agent checks live inventory and recommends a mitigation plan, while a batch agent reading last night's snapshot says everything is fine. Runs locally for a fictional outdoor retailer (Kafka 4.1 KRaft, Flink 1.20 SQL, DuckDB, a local Qwen2.5 7B). Includes a verified real-world story (Southwest Airlines, December 2022) and the Gartner agentic data streaming trend.<br><br>📁 <a href="30-realtime-data-ai-agents/">30-realtime-data-ai-agents</a> · 📐 <a href="30-realtime-data-ai-agents/docs/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/yJxrknO2J8A">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/JibGkikgHFg"><img src="assets/readme/thumbnails/31-agent-ready-data-architecture.jpg" alt="Video 31 thumbnail" width="100%"></a></td>
    <td><b>31 · Agent-Ready Data Architecture (Hands-On) Using Open Knowledge Format, Apache Ossie and MCP</b><br><sub>Track B · OKF · Apache Ossie · MCP · OPA · GraphRAG · ~13 min</sub><br><br>The same local LLM answers a revenue and rebate question two ways: wired straight to the databases, and through a governed knowledge fabric with OKF context, an Apache Ossie metric, human-approved GraphRAG facts and Open Policy Agent enforcing row, column, purpose and delegation rules outside the model. Runs locally for a fictional medical distributor. Includes a verified real-world story (Moffatt v. Air Canada, 2024).<br><br>📁 <a href="31-agent-ready-data-architecture/">31-agent-ready-data-architecture</a> · 📐 <a href="31-agent-ready-data-architecture/docs/layers.png">Architecture diagram</a> · <a href="https://youtu.be/JibGkikgHFg">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/ACUHuoZ9Xos"><img src="assets/readme/thumbnails/32-ai-native-lakehouse.jpg" alt="Video 32 thumbnail" width="100%"></a></td>
    <td><b>32 · Is the Traditional Data Warehouse Dead? The Rise of the AI Lakehouse</b><br><sub>Track B · Apache Iceberg · Delta Lake · DuckDB · Saiku · Apache Ossie · LanceDB · MCP · ~13 min</sub><br><br>Build a small, fully local AI lakehouse for a fictional appliance maker: Iceberg tables with snapshots, schema evolution and time travel, a streamed Delta Lake table, DuckDB reading both in place, Saiku serving governed metrics and an ontology from an Apache Ossie package over MCP, and LanceDB vectors over service documents. The same local LLM answers one warranty question twice: warehouse-only finds what happened, the AI lakehouse agent also finds why (a pump seal from one lot) and the fix, skipping a superseded bulletin, with a grounding check on every number. Includes a verified story (Netflix and the origin of Iceberg, 2018) and Databricks' June 2026 Lakehouse//RT and LTAP announcements.<br><br>📁 <a href="32-ai-native-lakehouse/">32-ai-native-lakehouse</a> · 📐 <a href="32-ai-native-lakehouse/docs/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/ACUHuoZ9Xos">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/igGWZZDv9iw"><img src="assets/readme/thumbnails/33-agentic-dataops.jpg" alt="Video 33 thumbnail" width="100%"></a></td>
    <td><b>33 · Can AI Agents Build, Monitor and Repair Data Pipelines?</b><br><sub>Track B · DataOps · Dagster · Data contracts · Data quality · Saiku · Apache Ossie · MCP · Human approval · ~15 min</sub><br><br>Agentic data engineering, hands-on and fully local. A Dagster pipeline with daily partitions, a data contract and blocking quality checks loads fare taps for a fictional city transit agency. The vendor silently ships a new export where integer cents become dollars, the schema check fails and nothing is published; a blind rename would have published revenue 100x too small and is caught in a sandbox. A local LLM agent reads the failed run and the lineage, pulls the ontology and metrics from an Apache Ossie package in Saiku over MCP, profiles the file, tests "x100" in a sandbox and proposes a contract adapter, then waits for a human to approve before Dagster reruns the day and Saiku's metrics are validated against plain SQL. Includes a verified story (NASA Mars Climate Orbiter, 1999) and Gartner's June 2026 agentic data management trend.<br><br>📁 <a href="33-agentic-dataops/">33-agentic-dataops</a> · 📐 <a href="33-agentic-dataops/docs/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/igGWZZDv9iw">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/4IrpYXTuGKU"><img src="assets/readme/thumbnails/34-graphrag-vs-rag.jpg" alt="Video 34 thumbnail" width="100%"></a></td>
    <td><b>34 · GraphRAG vs Traditional RAG: Hands-On, Fully Local, Honest Scorecard</b><br><sub>Track B · GraphRAG · Vector RAG · Knowledge graph · Leiden · LanceDB · NetworkX · Saiku · Apache Ossie · MCP · ~13 min</sub><br><br>GraphRAG and vector RAG side by side, hands-on and fully local. Both pipelines index the same 19 documents from a fictional e-bike maker and answer the same six questions (single-hop, multi-hop, global) with the same local LLM; every answer is scored against facts from the documents over three runs. A local LLM extracts typed entities and relationships into a NetworkX knowledge graph, Leiden finds communities, and community reports feed global search, while local search follows paths between entities. The ontology that types the graph comes from an Apache Ossie package served by Saiku over REST and MCP. GraphRAG wins the multi-hop questions and the risk themes, ties on single facts at two to three times the tokens, and loses where extraction missed an entity. Includes a verified story (the GM ignition switch, Valukas report, 2014).<br><br>📁 <a href="34-graphrag-vs-rag/">34-graphrag-vs-rag</a> · 📐 <a href="34-graphrag-vs-rag/figures/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/4IrpYXTuGKU">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/yniqe_UnPRE"><img src="assets/readme/thumbnails/35-ai-data-agent.jpg" alt="Video 35 thumbnail" width="100%"></a></td>
    <td><b>35 · Build an AI Data Agent that Actually Queries Your Enterprise Data</b><br><sub>Track B · Data agent · Text-to-SQL · Semantic layer · Saiku · Apache Ossie · MCP · DuckDB · Local LLM · ~12 min</sub><br><br>A naive text-to-SQL baseline and a data agent answer the same eight business questions for a fictional hotel group with the same local LLM. The data agent reads an Apache Ossie semantic model and ontology from Saiku over MCP, queries governed metrics (RevPAR, ADR, occupancy, room revenue), fixes its own failed calls, falls back to guarded read-only SQL on certified views, refuses personal data, says when data is missing, and checks every number against its tool results. Scored against hand-checked SQL over three runs. Includes a verified story (JPMorgan's 2012 value-at-risk spreadsheet, task force report, 2013).<br><br>📁 <a href="35-ai-data-agent/">35-ai-data-agent</a> · 📐 <a href="35-ai-data-agent/figures/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/yniqe_UnPRE">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/LHNdb2d6muU"><img src="assets/readme/thumbnails/36-what-is-a-data-agent.jpg" alt="Video 36 thumbnail" width="100%"></a></td>
    <td><b>36 · What Is a Data Agent? Explained Simply, with a Tiny Hands-On Example</b><br><sub>Track B · Data agent · Agent loop · Semantic layer · Saiku · MCP · Local LLM · ~7 min</sub><br><br>A short, simple explainer: what a data agent is (a language model plus tools, business context, a loop and guardrails), how it differs from a dashboard, a chatbot and plain text-to-SQL, a short history from SQL to MCP, and the use cases. Then a tiny script runs three questions on the Lesson 35 stack: an answer, a guardrail and an honest "not in the data".</td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/kyz0k8rOjFM"><img src="assets/readme/thumbnails/37-mcp-server-for-sql-database.jpg" alt="Video 37 thumbnail" width="100%"></a></td>
    <td><b>37 · Build an MCP Server for SQL Database: Connect Claude or AI Agents to Your Data</b><br><sub>Track B · MCP · MCP Python SDK · SQL · SQLite · sqlglot · Guardrails · Claude Desktop · Local LLM · ~12 min</sub><br><br>Build a safe MCP server for a SQL database in Python, step by step, and connect it to Claude Desktop or your own agent. Discovery tools (list_tables, describe_table) give the model business meaning; run_select passes a sqlglot query guard (one SELECT, known tables, no personal columns) and an SQLite engine wall (read-only file, query_only, authorizer, timeout, row cap), with an audit log. A local agent on a fictional gym chain answers two questions correctly and is refused on a DELETE and an email lookup; 11 of 11 guardrail checks pass. Includes a verified story (an AI coding agent wiping a production database during a code freeze, July 2025).<br><br>📁 <a href="37-mcp-server-for-sql-database/">37-mcp-server-for-sql-database</a> · 📐 <a href="37-mcp-server-for-sql-database/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/kyz0k8rOjFM">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/NU4Skdhoi-0"><img src="assets/readme/thumbnails/38-insurance-claims-sla.jpg" alt="Video 38 thumbnail" width="100%"></a></td>
    <td><b>38 · Insurance Claims SLA KPIs with Saiku and DuckDB</b><br><sub>Track B · Apache OSSIE · Saiku · DuckDB · 3:15</sub><br><br>Build an analytics workflow over synthetic insurance claims. Inspect the OSSIE metric YAML and run the DuckDB checks before comparing the same breach rate in Saiku.<br><br>📁 <a href="38-insurance-claims-sla/">38-insurance-claims-sla</a> · <a href="38-insurance-claims-sla/ARTICLE.md">Illustrated walkthrough</a> · <a href="https://youtu.be/NU4Skdhoi-0">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/AEQD36b6GXw"><img src="assets/readme/thumbnails/39-supply-chain-data-agent.jpg" alt="Video 39 thumbnail" width="100%"></a></td>
    <td><b>39 · Build a Supply Chain Data Agent (Hands-On): Stockouts, Late Suppliers, Verified Answers</b><br><sub>Track B · Data agent · Supply chain · SQLite · sqlglot · Guardrails · Human in the loop · Local LLM · ~12 min</sub><br><br>A fully local data agent for a fictional kitchenware distributor answers the questions planners ask every morning: which supplier is late, which products will run out, and when the next purchase order arrives. A metric catalog (days of supply, stockout date, on-time rate, lead time slip, fill rate), certified views, five tools (four read-only, one draft-only) and the Lesson 37 query guard keep it safe; every answer shows its SQL and is checked against hand-written SQL on the raw tables. One investigation: Harrowgate Castings at 57.9% on time, three Dallas SKUs under 10 days of supply, the next skillet PO 18 days late, and a change request turned into a draft for a planner. Includes a verified story (a 2001 demand-planning software failure). ▶️ <a href="https://youtu.be/AEQD36b6GXw">Watch on YouTube</a><br><br>📁 <a href="39-supply-chain-data-agent/">39-supply-chain-data-agent</a> · 📐 <a href="39-supply-chain-data-agent/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/qvJ6XmUhhXQ"><img src="assets/readme/thumbnails/40-text-to-sql-internals.jpg" alt="Video 40 thumbnail" width="100%"></td>
    <td><b>40 · How Text-to-SQL Works Inside (Hands-On): Schema Linking, Validation, Self-Repair</b><br><sub>Track B · Text-to-SQL · sqlglot · SQLite · Schema linking · Self-repair · Local LLM · 11:55</sub><br><br>Open up a text-to-SQL pipeline and print every artifact of its nine stages: parse the question, link the schema, build the prompt, generate, validate with sqlglot, safety checks, read-only execution, repair and verify. Four live runs on a fictional chain of music schools: right the first time; a fan-out double count caught at stage 9 and repaired with two CTEs; schema linking switched off, where 7 hallucinated columns are caught and the repaired query returns the wrong month while passing every automatic check; and the same question with every stage on, right the first time. A failure lab catches 6 of 6 planted mistakes. Includes a verified story (a 2013 spreadsheet error in a famous economics paper). ▶️ <a href="https://youtu.be/qvJ6XmUhhXQ">Watch on YouTube</a><br><br>📁 <a href="40-text-to-sql-internals/">40-text-to-sql-internals</a> · 📐 <a href="40-text-to-sql-internals/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/hZet-u_zzCA"><img src="assets/readme/thumbnails/41-ontology-agent-ui.jpg" alt="Video 41 thumbnail" width="100%"></a></td>
    <td><b>41 · Build a UI for an Open-Source Ontology Agent (Hands-On): OntoCast, SHACL, SPARQL</b><br><sub>Track B · Ontology agent · OntoCast (Apache-2.0) · RDF · SHACL · SPARQL · FastAPI · Local LLM · 11:57</sub><br><br>Survey open-source ontology agents, pick OntoCast, run it fully locally with Qwen2.5 7B on llama.cpp, and build our own web UI that shows every step live: the starter ontology, the terms the agent proposes, the extracted triples, OntoCast checks plus SHACL rules, the knowledge graph, and questions answered with SPARQL (rows first). Three honest runs on a fictional bakery chain: extend + extract (the small model turns individual bakeries into classes), extract only (clean types but missing supplier links, caught by SHACL), and a change note where the agent flags its own failure. Includes a verified story (Tenerife, 1977: one word, two meanings). ▶️ <a href="https://youtu.be/hZet-u_zzCA">Watch on YouTube</a><br><br>📁 <a href="41-ontology-agent-ui/">41-ontology-agent-ui</a> · 📐 <a href="41-ontology-agent-ui/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/xlpqzOpjUJo"><img src="assets/readme/thumbnails/42-bank-customer-profitability.jpg" alt="Video 42 thumbnail" width="100%"></a></td>
    <td><b>42 · Customer Profitability with Apache OSSIE and OKF: Semantic Model, Ontology, AI Agent</b><br><sub>Track B · Apache OSSIE semantic model · Apache OSSIE ontology · OKF · Governance · FastAPI · Local LLM · 9:10</sub><br><br>Which customers make a bank money, why, and what may an AI agent say about them? A fictional bank's profitability agent uses three layers together: an Apache OSSIE semantic model (net_profit = revenue minus cost, never double counted), an Apache OSSIE ontology with a mapping (Customer, Account, BankingProduct, RevenueStream, CostComponent), and an OKF bundle with metric cards and five reporting policies. A local Qwen2.5 7B only writes the plan; a web UI shows the policy checks, the ontology path, the compiled SQL and the governed answer. Four live questions: top segments, top customers and why (a restricted customer withheld), a refused personal data request, and suppressed small groups. Includes a verified story (2016: counting accounts, not profit). ▶️ <a href="https://youtu.be/xlpqzOpjUJo">Watch on YouTube</a><br><br>📁 <a href="42-bank-customer-profitability/">42-bank-customer-profitability</a> · 📐 <a href="42-bank-customer-profitability/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/a9h0246IjXY"><img src="assets/readme/thumbnails/43-payment-reconciliation-agent.jpg" alt="Video 43 thumbnail" width="100%"></a></td>
    <td><b>43 · Let's Build Data Engineering AI Agent for Payment Reconciliation</b><br><sub>Track B · DataSQRL · Flink · Kafka · Postgres · MCP · FastAPI · Local LLM · 11:23</sub><br><br>Did the bank actually pay out what the gateway captured? One SQRL script, compiled by DataSQRL into a streaming pipeline (dedup, temporal joins at capture time, an interval join from settlements to captures) that labels every capture with a break type: missing or partial settlement, fee or FX mismatch, delayed payout, duplicate capture. DataSQRL generates 14 MCP tools; a local Qwen2.5 7B only plans the tool calls, and plain code explains root causes and fixes in a web UI. Snapshot tests plus an independent verify.py (which caught a real watermark bug). Includes a verified story (Wirecard, June 2020). ▶️ <a href="https://youtu.be/a9h0246IjXY">Watch on YouTube</a><br><br>📁 <a href="43-payment-reconciliation-agent/">43-payment-reconciliation-agent</a> · 📐 <a href="43-payment-reconciliation-agent/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/d7jVE5uMDnI"><img src="assets/readme/thumbnails/44-grid-reliability-datus-agent.jpg" alt="Video 44 thumbnail" width="100%"></a></td>
    <td><b>44 · Get the Outage Number Right: Datus Agent Hands-On with Context, Metrics and a Local LLM</b><br><sub>Track B · Datus Agent · Semantic metrics · DuckDB · FastAPI · Local LLM · 11:22</sub><br><br>What was our SAIDI this year? For the fictional utility Ferncastle Electric, the regulator's outage number depends on rules that are not in any schema: sustained outages only, no planned work, no major event days, divided by every customer served. We give those rules to Datus Agent as context: a semantic model with governed SAIDI and SAIFI metrics, a rules file and two subagents, run with a local Qwen3 8B model. Real Datus runs compare a plain text to SQL baseline (confidently wrong: 4,733,757.1 "minutes") with the governed metrics and the October attribution by region and cause; a companion UI with Datus semantic tools and every figure is checked by an independent verify.py. Includes a verified story (the August 2003 blackout). ▶️ <a href="https://youtu.be/d7jVE5uMDnI">Watch on YouTube</a><br><br>📁 <a href="44-grid-reliability-datus-agent/">44-grid-reliability-datus-agent</a> · 📐 <a href="44-grid-reliability-datus-agent/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/45-predictive-maintenance-drift-monitoring.jpg" alt="Video 45 thumbnail" width="100%"></td>
    <td><b>45 · Catch Silent Model Drift: Predictive Maintenance with Auto Ontology, Apache OSSIE and OKF</b><br><sub>Track B · NVIDIA Auto Ontology shape · Apache OSSIE · OKF · DuckDB · FastAPI · Local LLM · 10:04</sub><br><br>A machine's vibration climbs for months while the failure model stays blind. For the fictional factory Tarnwick Precision Works, a five-step monitoring agent on a local Qwen3 8B model combines a domain ontology (RDF, SPARQL), an Apache OSSIE semantic model with governed accuracy, recall and drift metrics, and an OKF bundle with thresholds, rules and playbooks. It catches the silent drift on M-202, finds the spindle bearing wear, raises a P1 alert and writes a retraining plan; verify.py recomputes 96 numbers. Includes a verified story (Sayano-Shushenskaya, 2009). Video: coming soon<br><br>📁 <a href="45-predictive-maintenance-drift-monitoring/">45-predictive-maintenance-drift-monitoring</a> · 📐 <a href="45-predictive-maintenance-drift-monitoring/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/m_puvAQantg"><img src="assets/readme/thumbnails/46-data-work-behind-models.jpg" alt="Video 46 thumbnail" width="100%"></a></td>
    <td><b>46 · The Data Work Behind AI Models: Labeling, Fine-Tuning Data and Synthetic Data (Hands-On)</b><br><sub>Track B · Data labeling · Cohen's kappa · Weak supervision · Confident learning · Fine-tuning data · Synthetic data · Local LLM · scikit-learn · 13:04</sub><br><br>Model quality is mostly data work. For the fictional pet store Juniper Ridge Pet Supply, 632 support tickets carry noisy helpdesk tags. We write labeling guidelines, add weak keyword rules and a local Qwen3 4B labeler, measure agreement with Cohen's kappa, and clean the labels by accepting agreement and reviewing only the disagreements (70 tickets, 11%). The cleaned labels become instruction and preference JSONL files after deduplication, a contamination check and a split by customer, and the same local model writes synthetic tickets that go through a filter funnel. On 200 real holdout tickets the same tiny classifier scores 87.0% with the old tags, 92.5% with cleaned labels and 97.5% with cleaned plus synthetic data, while synthetic data alone gets 65.0%. Includes a verified story (label errors in popular test sets, 2021). ▶️ <a href="https://youtu.be/m_puvAQantg">Watch on YouTube</a><br><br>📁 <a href="46-data-work-behind-models/">46-data-work-behind-models</a> · 📐 <a href="46-data-work-behind-models/architecture.png">Architecture diagram</a></td>
  <tr>
    <td><a href="https://youtu.be/AeH9mK-fqH8"><img src="assets/readme/thumbnails/47-skills-mcp-rag-memory.jpg" alt="Video 47 thumbnail" width="100%"></a></td>
    <td><b>47 · Skills vs MCP vs RAG vs Memory: Four Ways to Give an AI Agent Context (Hands-On)</b><br><sub>Track B · Agent context · Agent Skills · MCP · RAG · Agent memory · Local LLM · llama.cpp · SQLite · 12:25</sub><br><br>One small local agent (Qwen3 4B) and one fictional online tea shop, Kettlewick Tea Co., answer 20 business questions five ways: a skill (procedure file), MCP (live read-only SQL tools), RAG (document chunks), memory (facts from earlier sessions) and a combined route that picks among them. Each route is scored on accuracy, freshness after a data change, latency and tokens. Every single route wins only its own kind of question (skill 25%, MCP 22%, RAG 50%, memory 35% overall), and the combined route reaches 82% at about 1,100 tokens and 8 seconds per question. After a busy afternoon changes the data, RAG and memory confidently repeat the morning snapshot, while MCP and the combined route notice. Includes a verified story (an airline chatbot with the wrong context, 2024). ▶️ <a href="https://youtu.be/AeH9mK-fqH8">Watch on YouTube</a><br><br>📁 <a href="47-skills-mcp-rag-memory/">47-skills-mcp-rag-memory</a> · 📐 <a href="47-skills-mcp-rag-memory/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/CH8gSPUeggg"><img src="assets/readme/thumbnails/48-self-hosted-llm-private-data.jpg" alt="Video 48 thumbnail" width="100%"></a></td>
    <td><b>48 · Run Your Own LLM for Private Data: Redact PII Locally and Measure What Inference Really Costs</b><br><sub>Track B · Self-hosted LLM · Open-weight models · llama.cpp · GGUF quantization · PII redaction · Inference cost · vLLM · SGLang · 13:27</sub><br><br>For the fictional clinic Brindlecove Physiotherapy, 40 synthetic intake notes hide 280 personal details. An open-weight Qwen3 4B model served by llama.cpp on one CPU machine (OpenAI-compatible API on localhost, even with the network cut) finds and redacts them. Regex alone catches 60.7% and wrongly blacks out every visit date; the model catches 96.1% and a model plus regex hybrid 98.2% (35 of 40 notes fully clean), with nothing harmless removed. Q8_0, Q4_K_M and Q2_K are compared on size, speed and accuracy (Q2_K drops to 80.7%), throughput is measured at 1 to 8 users, and the cost per 1,000 notes (66 cents on a CPU cloud machine vs 45 cents for a hosted API) comes with break-even points and dated price assumptions. vLLM and SGLang are explained, not benchmarked. Includes a verified story (code pasted into a public chatbot, 2023). ▶️ <a href="https://youtu.be/CH8gSPUeggg">Watch on YouTube</a><br><br>📁 <a href="48-self-hosted-llm-private-data/">48-self-hosted-llm-private-data</a> · 📐 <a href="48-self-hosted-llm-private-data/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/4bIy_cp1j_E"><img src="assets/readme/thumbnails/49-taxonomy-ontology-knowledge-graph.jpg" alt="Video 49 thumbnail" width="100%"></a></td>
    <td><b>49 · Taxonomy vs Ontology vs Knowledge Graph: Hands-On with a Local LLM, Apache OSSIE and Saiku</b><br><sub>Track B · Taxonomy · Ontology · Knowledge graph · SKOS · OWL · SHACL · SPARQL · Apache OSSIE · Saiku · llama.cpp · 11:39</sub><br><br>For the fictional gear rental club Larchmere Outfitters, one small domain is built three ways: an is-a tree, an ontology with relations and four rules, and a knowledge graph of 60 rentals with 10 planted rule breaks. Plain SPARQL and SHACL queries answer 12 of 12 questions against hand-written gold, while a local 4B model given the same context climbs from 0% to 50% and still gets every knowledge graph question wrong. Then a finished Apache OSSIE package (semantic model + ontology) runs in Saiku: governed metrics in the UI and over MCP, and the ontology served as sentences a local LLM can read.<br><br>▶️ <a href="https://youtu.be/4bIy_cp1j_E">Watch on YouTube</a><br><br>📁 <a href="49-taxonomy-ontology-knowledge-graph/">49-taxonomy-ontology-knowledge-graph</a> · 📐 <a href="49-taxonomy-ontology-knowledge-graph/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/VLMmCZ5FEyU"><img src="assets/readme/thumbnails/50-ai-agent-observability.jpg" alt="Video 50 thumbnail" width="100%"></a></td>
    <td><b>50 · Why Your AI Agent Fails Silently: The Complete Guide to AI Agent Observability</b><br><sub>Track B · AI agents · Observability · OpenTelemetry · GenAI semantic conventions · Langfuse · Arize Phoenix · LangSmith · llama.cpp · 11:42</sub><br><br>For the fictional ferry line Copperwick Ferries, a local support agent with four tools and a customer memory answers 18 requests, all with status 200 and clean logs, and 11 answers are wrong. Every decision, model call, tool call and retrieval becomes an OpenTelemetry span sent to self-hosted Langfuse and Arize Phoenix (LangSmith shown as config). Seven simple trace rules catch 9 of the 11 silent failures; the logs catch none. Three fixes, measured again, and one fix that created a new failure.<br><br>📁 <a href="50-ai-agent-observability/">50-ai-agent-observability</a> · 📐 <a href="50-ai-agent-observability/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/VLMmCZ5FEyU">Video</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/cB3V4BIa6ZE"><img src="assets/readme/thumbnails/51-monitor-multi-agent-systems.jpg" alt="Video 51 thumbnail" width="100%"></a></td>
    <td><b>51 · How to Monitor Multi-Agent Systems in Production: LangGraph, Langfuse and OpenTelemetry</b><br><sub>Track B · Multi-agent systems · LangGraph · Supervisor and handoffs · OpenTelemetry · Langfuse · Alerts · Guards · llama.cpp · 13:35</sub><br><br>For the fictional internet provider Brackenridge Broadband, a LangGraph supervisor and four specialist agents answer 14 support requests, every one logged status 200, and only 7 are really solved. Every agent, model call, tool call and handoff becomes an OpenTelemetry span, carried into a separate diagnostics service and read in self-hosted Langfuse. Span-based alerts flag 5 of the 7 silent failures; production guards cut silent failures from 7 to 2 and raise handoff success from 70% to 93%, and they also break two things, measured too.<br><br>📁 <a href="51-monitor-multi-agent-systems/">51-monitor-multi-agent-systems</a> · 📐 <a href="51-monitor-multi-agent-systems/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/cB3V4BIa6ZE">Video</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/0haE8xEMeSM"><img src="assets/readme/thumbnails/52-llm-vs-agent-evaluation.jpg" alt="Video 52 thumbnail" width="100%"></a></td>
    <td><b>52 · LLM Evaluation vs Agent Evaluation: Why RAG Metrics Are Not Enough</b><br><sub>Track B · AI agents · Evaluation · DeepEval · Ragas · Braintrust · autoevals · LLM as a judge · llama.cpp · 15:18</sub><br><br>For the fictional library system Quillmere Libraries, a local tool-using assistant handles 20 member requests and only 9 are really done. Every run is scored two ways: RAG metrics from Ragas and DeepEval, and agent metrics from DeepEval's agentic metrics, deterministic checks and a fully local Braintrust Eval(). The average RAG score correlates only 0.54 with real success, answer relevancy is higher on failures, the task completion judge calls 11 failed tasks completed, and the deterministic end state check reaches 0.74. Judge variance and eval cost measured too.<br><br>📁 <a href="52-llm-vs-agent-evaluation/">52-llm-vs-agent-evaluation</a> · 📐 <a href="52-llm-vs-agent-evaluation/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/0haE8xEMeSM">Video</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/waA8oDPkv7M"><img src="assets/readme/thumbnails/53-ai-agent-testing-framework.jpg" alt="Video 53 thumbnail" width="100%"></td>
    <td><b>53 · Building an AI Agent Testing Framework: How to Catch Hallucinations Before Production</b><br><sub>Track B · AI agents · Testing · pytest · Synthetic test data · Deterministic assertions · LLM as a judge · Regression gate · pass@k · llama.cpp · 14:39</sub><br><br>For the fictional electronics retailer Voltmere Electronics, a local returns and warranty agent with eight tools answers 39 synthetic test cases built from its help center and orders, deduplicated and reviewed by hand. Ten deterministic pytest assertions and an LLM judge used only where the code can't decide are scored against a human review of every reply: the code catches 15 of 17 hallucinated replies on the reviewed prompt and 26 of 28 on a "friendlier" prompt, the judge adds none, and a regression gate fails the build. Five runs per case at temperature 0.7: pass@1 52%, pass^5 25%, 4 of 8 cases flaky.<br><br>📁 <a href="53-ai-agent-testing-framework/">53-ai-agent-testing-framework</a> · 📐 <a href="53-ai-agent-testing-framework/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/waA8oDPkv7M">Video</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/Wa94q-BqXfQ"><img src="assets/readme/thumbnails/54-opentelemetry-for-ai-agents.jpg" alt="Video 54 thumbnail" width="100%"></td>
    <td><b>54 · The OpenTelemetry Revolution for AI Agents: One Standard to Trace Every Agent, Tool and LLM Call</b><br><sub>Track B · AI agents · OpenTelemetry · GenAI semantic conventions · Distributed tracing · OpenTelemetry Collector · Jaeger · Arize Phoenix · llama.cpp · 13:09</sub><br><br>For the fictional home renovation company Thistlegate Renovations, three local agents (Concierge, Estimator, Scheduler) run as separate services and one W3C traceparent carries a single trace through every agent, tool and LLM call. GenAI spans go through an OpenTelemetry Collector that redacts emails and phone numbers and fans out to Jaeger, Phoenix and a file. The critical path and tokens per agent expose a duplicate cross-agent call, serial lookups and a prompt that pasted the whole catalog: after the fixes the median quote drops from 63.6 s to 34.5 s, tokens per request fall 71% and 12 of 12 quotes pass the checks (10 before). Head vs tail sampling and tracing overhead measured too.<br><br>📁 <a href="54-opentelemetry-for-ai-agents/">54-opentelemetry-for-ai-agents</a> · 📐 <a href="54-opentelemetry-for-ai-agents/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/Wa94q-BqXfQ">Video</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/sU6uPuFJb_o"><img src="assets/readme/thumbnails/55-apache-iceberg-ai-data-infrastructure.jpg" alt="Video 55 thumbnail" width="100%"></td>
    <td><b>55 · Apache Iceberg: Why Open Table Formats Matter for the Future of AI Data Infrastructure</b><br><sub>Track B · Apache Iceberg · Open table formats · Snapshots · Time travel · PyIceberg · DuckDB · Trino · scikit-learn · 12:00</sub><br><br>A bad batch lands in the data lake and a model's November F1 falls to 0.4719. For the fictional pharma cold-chain carrier Pellbrook Cold Chain, one real Iceberg table is walked from the catalog through metadata.json, Avro manifest lists and manifests to the Parquet files, with metadata pruning (1 of 20 and 2 of 20 files scanned). Snapshots show schema evolution without rewriting old files, time travel by snapshot id, and a rollback that undoes the bad batch; PyIceberg, DuckDB and Trino return identical results from the same files, and model runs record the snapshot they trained on. verify.py runs 57 checks. Includes a verified story (Netflix and the Apache Incubator proposal, 2018). <br><br>📁 <a href="55-apache-iceberg-ai-data-infrastructure/">55-apache-iceberg-ai-data-infrastructure</a> · 📐 <a href="55-apache-iceberg-ai-data-infrastructure/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/sU6uPuFJb_o">▶️ Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/7dGYKEEBn9Q"><img src="assets/readme/thumbnails/56-trino-iceberg-universal-sql-layer.jpg" alt="Video 56 thumbnail" width="100%"></td>
    <td><b>56 · Trino + Apache Iceberg: Building a Universal SQL Layer for AI Agents</b><br><sub>Track B · Trino · Apache Iceberg · Federated SQL · Pushdown · Partition pruning · AI agents · SQL gateway · Audit log · 14:14</sub><br><br>One question needs two databases: a year of elevator downtime history in Apache Iceberg and live contracts and open work orders in PostgreSQL. For the fictional elevator maintenance company Calder Lift &amp; Escalator, Trino sits in front of both as one universal SQL layer, and EXPLAIN shows why federation is fast: pushdown into PostgreSQL, broadcast joins and Iceberg partition pruning (1 of 48 files). A local Qwen3 8B agent gets three tools behind a governed SQL gateway (one read-only statement, allowlist, PII columns, limits) with Trino's own access rules as a second wall and a hash-chained audit log; three red-team attacks are blocked. verify.py runs 71 checks. Includes the story of Facebook's Presto, later renamed Trino. <br><br>📁 <a href="56-trino-iceberg-universal-sql-layer/">56-trino-iceberg-universal-sql-layer</a> · 📐 <a href="56-trino-iceberg-universal-sql-layer/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/7dGYKEEBn9Q">▶️ Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/2IsvaUYixlk"><img src="assets/readme/thumbnails/57-text-to-sql-semantic-layer-ontology.jpg" alt="Video 57 thumbnail" width="100%"></td>
    <td><b>57 · Text-to-SQL Is Not Enough: How AI Agents Should Understand Enterprise Data</b><br><sub>Track B · Text-to-SQL · Semantic layer · dbt MetricFlow · Cube · Enterprise ontology · RDF · OWL · SPARQL · DuckDB · AI agents · 13:46</sub><br><br>A Text-to-SQL query can run without a single error and still return the wrong business number. For the fictional B2B distributor Alderbrook Industrial Supply, fixed and reproducible queries that represent what a schema-comments-only SQL generator writes show three silent semantic bugs: join fan-out (Net Revenue 737,000 vs 453,000), draft, void and internal invoice leakage (Gross Revenue 624,500 vs 478,500) and a missed corporate group roll-up (Northstar Holding group 30,000 vs 212,500). A semantic layer written in dbt MetricFlow and Cube YAML, compiled into fan-out-proof CTE SQL on DuckDB, plus an enterprise ontology in RDF/OWL queried with SPARQL, returns the governed answers. verify.py runs 39 checks. Includes the story of Airbnb's Minerva metric platform. <br><br>📁 <a href="57-text-to-sql-semantic-layer-ontology/">57-text-to-sql-semantic-layer-ontology</a> · 📐 <a href="57-text-to-sql-semantic-layer-ontology/architecture.png">Architecture diagram</a> · <a href="https://youtu.be/2IsvaUYixlk">▶️ Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/sK-Tj37fCXs"><img src="assets/readme/thumbnails/58-ai-ready-lakehouse-raw-parquet-to-business-data.jpg" alt="Video 58 thumbnail" width="100%"></a></td>
    <td><b>58 · Building an AI-Ready Lakehouse: From Raw Parquet Files to AI-Accessible Business Data</b><br><sub>Track B · Lakehouse · Medallion architecture · Parquet · Delta Lake · Apache Iceberg · Data catalog · Column-level lineage · AI agents · 14:14</sub><br><br>An AI agent reads the raw Parquet files in a data lake and answers $1,476,077.87 for November dispatch revenue, 49.5% too high. For the fictional battery storage operator Cindercrest Grid Storage, we build the lakehouse in layers: Bronze raw drops with duplicates, bad values, bad timestamps and schema drift; a Silver layer with a schema contract and a Quarantine table, written to plain Parquet, a real Delta Lake table and a real Apache Iceberg table with identical results; and a Gold serving layer with a data catalog and column-level lineage back to the exact Bronze files. A governed agent discovers datasets in the catalog, refuses raw and quarantined tables, and answers $987,624.65 with provenance. verify.py runs 64 checks. Includes the story of Uber building Apache Hudi. <a href="https://youtu.be/sK-Tj37fCXs">▶️ Watch on YouTube</a><br><br>📁 <a href="58-ai-ready-lakehouse-raw-parquet-to-business-data/">58-ai-ready-lakehouse-raw-parquet-to-business-data</a> · 📐 <a href="58-ai-ready-lakehouse-raw-parquet-to-business-data/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/LqDjp3pe9Aw"><img src="assets/readme/thumbnails/59-mcp-trino-enterprise-data-tables.jpg" alt="Video 59 thumbnail" width="100%"></a></td>
    <td><b>59 · MCP + Trino: Giving AI Agents Access to Thousands of Enterprise Data Tables</b><br><sub>Track B · MCP · Trino · Apache Iceberg · PostgreSQL · Schema discovery · Federated SQL · SQL guardrails · Audit log · AI agents · 14:34</sub><br><br>An AI agent at the fictional rail freight and port operator Vantage Rail &amp; Port can see 1,335 tables across an Apache Iceberg lakehouse, PostgreSQL and a Trino memory catalog. An MCP server over Trino offers six narrow tools, so the agent narrows from catalogs to schemas to a keyword search and describes only the chosen tables: 1,950 tokens instead of 73,825 to paste every schema. One guarded federated query answers across all three systems, and a sqlglot syntax tree guard blocks DROP, INSERT, payroll reads and system catalogs, clamps unbounded queries to 100 rows, with Trino's own read-only access rules as a second wall and a hash-chained audit log. verify.py runs 59 checks. Includes the story of LinkedIn's SQL Bot. <a href="https://youtu.be/LqDjp3pe9Aw">▶️ Watch on YouTube</a><br><br>📁 <a href="59-mcp-trino-enterprise-data-tables/">59-mcp-trino-enterprise-data-tables</a> · 📐 <a href="59-mcp-trino-enterprise-data-tables/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/9VGG-98U1JY"><img src="assets/readme/thumbnails/60-governed-data-access-layer-ai-agents.jpg" alt="Video 60 thumbnail" width="100%"></a></td>
    <td><b>60 · How to Build a Governed Data Access Layer for Autonomous AI Agents</b><br><sub>Track B · Data governance · PostgreSQL · Row-Level Security · Column masking · Identity propagation · JWT · sqlglot · Hash-chained audit · Prompt injection · AI agents · 14:25</sub><br><br>An autonomous AI agent at the fictional multi-region lender Brampton Commercial Credit never holds a shared admin account. A governed gateway verifies the caller's short-lived signed token, evaluates the role policy and validates the SQL on its syntax tree, then runs it as a least-privilege role on PostgreSQL 16 with forced row-level security and column masking. The same SQL returns 5, 6 or 14 rows for a regional analyst, a regional manager and a compliance auditor, with tax IDs redacted, masked or full. 18 adversarial requests, including forged tokens, cross-region snooping and an indirect prompt injection, are blocked or contained, and every decision is sealed in a SHA-256 hash-chained audit ledger. verify.py runs 105 checks. Includes the story of the Slack AI indirect prompt injection (August 2024). <a href="https://youtu.be/9VGG-98U1JY">▶️ Watch on YouTube</a><br><br>📁 <a href="60-governed-data-access-layer-ai-agents/">60-governed-data-access-layer-ai-agents</a> · 📐 <a href="60-governed-data-access-layer-ai-agents/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/61-context-engineering-vs-prompt-engineering.jpg" alt="Video 61 thumbnail" width="100%"></td>
    <td><b>61 · The Rise of Context Engineering: Why Managing Context Beats Prompt Engineering</b><br><sub>AI agents · Context engineering · Prompt engineering · Token budgets · Lost in the middle · Scratchpad · Selection · Compaction · Isolation · tiktoken · SQLite · 15:32</sub><br><br>Two AI agents face the same eight turn cold chain incident at the fictional refrigerated fleet Northstar Fleet Logistics. The prompt engineered agent, with a long tuned prompt, full history and raw tool dumps, gets 4 of 8 right and uses 305,556 input tokens. The context engineered agent writes typed state to a SQLite scratchpad, selects only the top items for each turn, compresses 400 row telemetry dumps into six line summaries and isolates noisy depot logs in a worker window: 8 of 8 right with 6,461 tokens, 97.9 percent fewer. Includes the Lost in the Middle study (TACL 2024) and verify.py with 53 checks. Video: coming soon<br><br>📁 <a href="61-context-engineering-vs-prompt-engineering/">61-context-engineering-vs-prompt-engineering</a> · 📐 <a href="61-context-engineering-vs-prompt-engineering/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/62-ai-memory-knowledge-data-understanding.jpg" alt="Video 62 thumbnail" width="100%"></td>
    <td><b>62 · AI Memory, Knowledge &amp; Data Understanding: Why Agents Need All Three Layers</b><br><sub>AI agents · AI memory · Organizational knowledge · Live data · Knowledge graph · Temporal knowledge graph · Supersession · Conflict resolution · Provenance · SQLite · 12:55</sub><br><br>Three AI agents answer the same eight hospital supply orders at the fictional medical distributor Clearbrook Medical Supply. The memory only agent scores 1 of 8 and leaks stale stock from old notes. The live data only agent scores 2 of 8, picking cheaper non sterile exam gloves for a surgical kit because SQL knows prices but not clinical meaning. The unified three layer agent keeps AI memory (with supersession), a versioned semantic knowledge graph and live SQLite data in separate stores and resolves conflicts explicitly: 8 of 8, zero stale leaks, zero policy violations. Includes evidence from Zep on LongMemEval-S and verify.py with 71 checks. Video: coming soon<br><br>📁 <a href="62-ai-memory-knowledge-data-understanding/">62-ai-memory-knowledge-data-understanding</a> · 📐 <a href="62-ai-memory-knowledge-data-understanding/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/63-agent-ready-data-catalog.jpg" alt="Video 63 thumbnail" width="100%"></td>
    <td><b>63 · How to Build a Data Catalog That AI Agents Can Actually Understand</b><br><sub>AI agents · Data catalog · Metadata · Lineage · Join fan-out · Data governance · PII · Text-to-SQL · SQLite · 13:12</sub><br><br>Two AI data agents answer the same eight freight analytics questions at the fictional freight company Northstar Freight &amp; Logistics. The raw schema agent, which sees only table definitions and vague human comments, scores 1 of 8: it reads a deprecated table, inflates revenue 2.8x with a fan-out join, mixes cents with dollars and leaks a restricted driver identifier. The agent-ready catalog agent uses six machine-readable metadata layers, progressive discovery and a plan validator: 8 of 8, zero deprecated reads, zero fan-out bugs, zero PII leaks. Includes evidence from Spider 2.0 and verify.py with 157 checks. Video: <a href="https://youtu.be/MuZaRDjwkHA">Watch on YouTube</a><br><br>📁 <a href="63-agent-ready-data-catalog/">63-agent-ready-data-catalog</a> · 📐 <a href="63-agent-ready-data-catalog/architecture.png">Architecture diagram</a> · ▶️ <a href="https://youtu.be/MuZaRDjwkHA">Watch on YouTube</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/64-data-contracts-for-ai.jpg" alt="Video 64 thumbnail" width="100%"></td>
    <td><b>64 · Data Contracts for AI: Preventing Broken AI Applications When Data Schemas Change</b><br><sub>AI applications · Data contracts · Schema evolution · Backward compatibility · Data validation · Data quality · Quarantine · Schema drift · SQLite · 13:00</sub><br><br>Two AI pipelines face the same eight schema change and data quality incidents at the fictional fintech Harborline Payments. After a checkout service quietly renames amount_usd to amount_cents, the unprotected pipeline, which loads every batch straight into the feature store, handles 1 of 8 safely, with 7 silent corruptions, 494 corrupted fraud inputs and 453 broken support replies. The contract-enforced pipeline uses versioned contracts, a backward compatibility gate in continuous integration, runtime validation, data quality checks and a dead letter quarantine: 8 of 8, zero silent corruptions. Includes evidence from Data Validation for Machine Learning (SysML 2019) and verify.py with 282 checks. Video: <a href="https://youtu.be/f1RrieLRbaE">Watch on YouTube</a><br><br>📁 <a href="64-data-contracts-for-ai/">64-data-contracts-for-ai</a> · 📐 <a href="64-data-contracts-for-ai/architecture.png">Architecture diagram</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/65-agent-state-memory-lakebase-langgraph.jpg" alt="Video 65 thumbnail" width="100%"></td>
    <td><b>65 · Agent State and Memory on the Lakehouse: Lakebase, LangGraph, Synced Tables &amp; CoW Branching</b><br><sub>Lakebase · LangGraph · PostgresSaver · PostgresStore · Synced Tables · Copy-on-Write Branching · DuckDB · Parquet · 13:00</sub><br><br>At the fictional cold-chain carrier Kestrel Freight, a stale long-term memory entry routes a $14,200 pallet of chilled vaccine vials to an ambient dock. We build the Lakebase + LangGraph pattern locally on Postgres 17: 12 stateful workflows in 246.4 ms with 2 crash recoveries and 4 human-in-the-loop approvals, incremental Synced Tables to Parquet audited offline by DuckDB in 19.3 ms, and an instant copy-on-write debug branch (96.7 ms) with 48 PII rows masked and time-travel replay fixing SHP-8841 while production stays 100% untouched. Video: <a href="https://youtu.be/4y369sy7NvE">Watch on YouTube</a><br><br>📁 <a href="65-agent-state-memory-lakebase-langgraph/">65-agent-state-memory-lakebase-langgraph</a> · 📐 <a href="65-agent-state-memory-lakebase-langgraph/architecture.png">Architecture</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/66-ltap-real-time-lakehouse.jpg" alt="Video 66 thumbnail" width="100%"></td>
    <td><b>66 · LTAP &amp; the Real-Time Lakehouse: One Copy, Zero ETL, Millisecond Queries (Hands-On)</b><br><sub>LTAP · Real-Time Lakehouse · Reyden Pattern · Delta Lake · Apache Iceberg · DuckDB · Zero ETL · 12:57</sub><br><br>At the fictional microgrid operator Mariner Harbor Energy, 24 dispatch agents double-book depleted substation SUB-HARBOR-04 twenty-one times because a legacy two-copy ETL lakehouse lags 14 minutes behind OLTP — triggering $107,250 in peak-tariff penalties and 120 unmasked PII reads. We build and benchmark a unified single-copy LTAP stack locally on Delta Lake + DuckDB: 0 double-bookings, $0 penalty, 0.003 ms p50 concurrent point lookups (600 reads), 16.33 ms ACID Delta commits, 30.95 ms live DuckDB OLAP joins on 24,000 telemetry rows, and 0 governance drift across 610 audited reads. Video: <a href="https://youtu.be/yW0Cl1zkp3A">Watch on YouTube</a><br><br>📁 <a href="66-ltap-real-time-lakehouse/">66-ltap-real-time-lakehouse</a> · 📐 <a href="66-ltap-real-time-lakehouse/architecture.png">Architecture</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/67-multimodal-lakehouse-lance-lancedb.jpg" alt="Video 67 thumbnail" width="100%"></td>
    <td><b>67 · The Multimodal Lakehouse: Lance &amp; LanceDB for Images, Audio, Search &amp; SQL (Hands-On)</b><br><sub>Multimodal Lakehouse · Lance · LanceDB · Lance vs Parquet · Vector Search · BM25 · Hybrid Search · DuckDB · Polars · Pandas · 13:38</sub><br><br>At the fictional Solstice Reef Observatory, 2,000 autonomous underwater drone surveys, each with a real PNG coral reef frame, a WAV hydrophone clip, field notes, metadata and a 128-d multimodal embedding, are split across object buckets, Apache Parquet and a separate vector database, causing slow random lookups and schema drift. We build and benchmark a local multimodal lakehouse on Lance and LanceDB: 1-row point lookups at 0.313 ms p50 vs 11.833 ms for Parquet (37.7× faster), 64-row random training batches 11.5× faster, vector search 8.777 ms, BM25 full-text search 5.259 ms, hybrid search 15.147 ms, zero-copy Polars, DuckDB and Pandas analytics on the same table, and an ACID time travel rollback. Video: <a href="https://youtu.be/UVx_MYZWReI">Watch on YouTube</a><br><br>📁 <a href="67-multimodal-lakehouse-lance-lancedb/">67-multimodal-lakehouse-lance-lancedb</a> · 📐 <a href="67-multimodal-lakehouse-lance-lancedb/architecture.png">Architecture</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/68-context-governance-unity-catalog-semantic-layer.jpg" alt="Video 68 thumbnail" width="100%"></td>
    <td><b>68 · The Context &amp; Governance Layer: Unity Catalog, Semantic Layers &amp; Open Standards (Hands-On)</b><br><sub>Context Layer · Data Governance · Unity Catalog · Semantic Layer · Genie Ontology · Unity Catalog Metrics · Apache OSSIE · Apache Polaris · DuckDB · 11:33</sub><br><br>At the fictional Alderbrook Cloud, three teams queried raw lakehouse tables for Global Annual Recurring Revenue (ARR) and got three different answers ($44.74M, $35.77M, and $34.57M), while a customer support AI agent pulled 400 unmasked customer tax IDs across Europe and North America. We build and benchmark a local context and governance control plane with DuckDB, YAML business ontology and canonical metric views, and FastAPI: governed SQL, BI dashboard and AI agent all return $35,206,973.04 (0.00% drift) vs a raw AI agent error of +27.07%, a 29.86× join fan-out ($1.05B) prevented, ontology synonym resolution to certified metrics, regional GDPR row filters (161 of 400 accounts for the NA analyst, 0 leaked), PII column masking (0 of 400 PII rows exposed), raw-table blocking, and a DuckDB audit log of 15/15 queries. Video: <a href="https://youtu.be/SekxaXeCtWE">Watch on YouTube</a><br><br>📁 <a href="68-context-governance-unity-catalog-semantic-layer/">68-context-governance-unity-catalog-semantic-layer</a> · 📐 <a href="68-context-governance-unity-catalog-semantic-layer/architecture.png">Architecture</a></td>
  </tr>
  <tr>
    <td><img src="assets/readme/thumbnails/69-zero-copy-delta-iceberg-interoperability.jpg" alt="Video 69 thumbnail" width="100%"></td>
    <td><b>69 · Zero-Copy Lakehouse Interoperability: Delta Lake, Iceberg &amp; Open APIs (Hands-On)</b><br><sub>Zero-Copy Lakehouse · Delta Lake · Apache Iceberg · UniForm · Iceberg REST Catalog · Delta Sharing · Unity Catalog · Microsoft Fabric · Polars · PyIceberg · DuckDB · 11:19</sub><br><br>At the fictional Tidecrest Maritime, 250,000 container shipments were copied three times every night across Delta Lake, Apache Iceberg, and BI exports. We unpack 2026 zero-copy interoperability across Unity Catalog Open APIs, bidirectional Azure Databricks and Microsoft Fabric, and Snowflake/GCP on Iceberg, then build a runnable local implementation: ONE physical Parquet copy (4.90 MB, 0 bytes duplicated, identical Linux inodes) served via a local FastAPI Iceberg REST Catalog v1 + Delta Sharing server, queried with 0.00% drift across Polars (7.1 ms), DuckDB Iceberg (8.8 ms), DuckDB Delta (9.0 ms), and PyIceberg REST (71.1 ms), plus a +15,000-row streaming append and 16-group materialized view refresh synced in 148.8 ms with only 44.0 KB of Iceberg metadata (0.876% overhead, 66.4% storage saved vs 3-copy ETL). Video: <a href="https://youtu.be/qHuEgQGd3Bk">Watch on YouTube</a><br><br>📁 <a href="69-zero-copy-delta-iceberg-interoperability/">69-zero-copy-delta-iceberg-interoperability</a> · 📐 <a href="69-zero-copy-delta-iceberg-interoperability/architecture.png">Architecture</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/wz53HeRjcpk"><img src="assets/readme/thumbnails/70-embeddings-rerankers-late-interaction.jpg" alt="Video 70 thumbnail" width="100%"></a></td>
    <td><b>70 · Embeddings, Rerankers &amp; Late Interaction: ColBERT, ColPali &amp; Matryoshka (Hands-On)</b><br><sub>Embeddings · Late Interaction · ColBERT · ColPali · Nemotron ColEmbed V2 · ViDoRe V3 · Matryoshka MRL · BGE-Reranker · Cross-Encoder · MaxSim · Visual RAG · 13:41</sub><br><br>At the fictional Vespera Precision Optics, standard 768-d single-vector dense retrieval scored only 54.2% Recall@1 across 24 engineering queries because mean pooling blurs exact part numbers (VX-4420-D vs VX-4420-A), tolerances (±0.08 µm vs ±0.80 µm), and fault codes. We unpack and benchmark all four modern retrieval upgrades locally on CPU via ONNX Runtime with zero paid cloud keys: Matryoshka coarse-to-fine (64-d → 768-d with nomic-embed-text-v1.5, cutting hot RAM 12× from 2.86 GB to 0.24 GB per 1M docs at identical 54.2% R@1 / 0.6493 MRR), ColBERT v2.0 token-level MaxSim (100.0% R@1 and 1.0000 MRR in 15.8 ms/query across 87.2 avg tokens/doc), BAAI/bge-reranker-base cross-encoder reranking (100.0% R@1 at 474.2 ms, 30× slower on CPU, plus the Stage-1 recall ceiling lesson at 91.7% for MRL-64 Top-15 → ColBERT), and ColPali-style visual patch-grid MaxSim on 12 rendered calibration spec sheets (100.0% R@1 vs 58.3% for flat OCR).<br><br>▶ <a href="https://youtu.be/wz53HeRjcpk">Watch on YouTube</a> · 📁 <a href="70-embeddings-rerankers-late-interaction/">70-embeddings-rerankers-late-interaction</a> · 📐 <a href="70-embeddings-rerankers-late-interaction/architecture.png">Architecture</a></td>
  </tr>
  <tr>
    <td><a href="https://youtu.be/ibuOpCySZPo"><img src="assets/readme/thumbnails/71-training-data-curation-dedup-filtering.jpg" alt="Video 71 thumbnail" width="100%"></a></td>
    <td><b>71 · Training-Data Curation: Cleaning, Filtering &amp; 3-Tier Deduplication (Hands-On)</b><br><sub>Data-Centric AI · NVIDIA NeMo Curator · Hugging Face DataTrove · Data-Juicer · MinHash LSH · Semantic Dedup · Quality Filtering · PII Redaction · 09:57</sub><br><br>At the fictional Kestrel Biofoundry, a raw 180-document fermentation and synthetic biology corpus (15,355 tokens) was bloated with boilerplate, leaked emails/IDs, exact copies, near-duplicates, paraphrases, and low-signal junk. We compare NVIDIA NeMo Curator (Apache-2.0 across text, image, video, and audio), Hugging Face DataTrove, and Data-Juicer, then run a local 6-stage curation pipeline with zero paid cloud keys: extraction &amp; normalization, language detection, rule-based quality filtering with 38 PII tokens scrubbed across 16 docs, 3-tier deduplication (Exact SHA-256 -22, Fuzzy MinHash LSH 128-perm 32×4 -24, Semantic ONNX cosine 0.920 -16), and model-based quality filtering (-15, 0.819 kept vs 0.197 dropped), cutting training tokens by 67.9% (15,355 → 4,933 tokens, ~3.1× less compute) with 100% precision on all 60 core SOPs.<br><br>▶ <a href="https://youtu.be/ibuOpCySZPo">Watch on YouTube</a> · 📁 <a href="71-training-data-curation-dedup-filtering/">71-training-data-curation-dedup-filtering</a> · 📐 <a href="71-training-data-curation-dedup-filtering/architecture.png">Architecture</a></td>
  </tr>
</table>

<details>
<summary><b>Compact list</b></summary>

| # | Title | Folder | Video |
| --- | --- | --- | --- |
| 1 | Create an Eventhouse and ingest data | [01-eventhouse-create-and-ingest](01-eventhouse-create-and-ingest/) | [Watch](https://youtu.be/4E5-xwSKkG0) |
| 2 | Tables and materialized views | [02-tables-and-materialized-views](02-tables-and-materialized-views/) | [Watch](https://youtu.be/YYVZEckY2gY) |
| 3 | Ontology with Apache Ossie (incubating) | [03-ontology-with-apache-ossie](03-ontology-with-apache-ossie/) | [Watch](https://youtu.be/TV70PHBNNPk) |
| 4 | Semantic model in Apache Ossie (incubating) | [04-semantic-model-with-apache-ossie](04-semantic-model-with-apache-ossie/) | [Watch](https://youtu.be/6fAn39bPZb0) |
| 5 | Context layers for AI agents | [05-context-layers-for-ai](05-context-layers-for-ai/) | [Watch](https://youtu.be/DSXlY7Gruhg) |
| 6 | One business, four models: taxonomy, ontology, knowledge graph and semantic layer | [06-one-business-four-models](06-one-business-four-models/) | [Watch](https://youtu.be/3Nr_XUtVRY4) |
| 7 | One flight disruption, six data and AI trends: residency, decisions, governance, streaming, data quality and GraphRAG | [07-one-disruption-six-trends](07-one-disruption-six-trends/) | [Watch](https://youtu.be/8ndA5hIxuEg) |
| 8 | The semantic layer, hands-on with Saiku: cube, MDX, SQL and the AI Query API | [08-semantic-layer-with-saiku](08-semantic-layer-with-saiku/) | [Watch](https://youtu.be/TM_1xsWUr48) |
| 9 | Build an AI data engineering agent, hands-on: discover, clean, ask, contract and monitor with a local model | [09-ai-data-engineering-agent](09-ai-data-engineering-agent/) | [Watch](https://youtu.be/nl3S2voeCd0) |
| 10 | Define bank metrics once with MetricFlow, hands-on: simple, ratio, derived and cumulative metrics by region, product, segment and time | [10-metricflow-banking-metrics](10-metricflow-banking-metrics/) | [Watch](https://youtu.be/_eirsNuqM4w) |
| 11 | Text-to-SQL that knows the business, hands-on with WrenAI: raw text-to-SQL vs a semantic layer, scored on the same bank | [11-wrenai-semantic-text-to-sql](11-wrenai-semantic-text-to-sql/) | [Watch](https://youtu.be/TSkL_apn34c) |
| 12 | Cube semantic layer, hands-on: a local AI agent over MCP with row-level security and masking, plus SQL, REST and GraphQL on the same bank | [12-cube-semantic-layer-ai-agent](12-cube-semantic-layer-ai-agent/) | [Watch](https://youtu.be/_yO8wqrezmA) |
| 13 | Why your AI agent doesn't understand your business: context engineering with a raw schema, a curated context layer and context pollution, scored | [13-context-engineering-for-ai-agents](13-context-engineering-for-ai-agents/) | [Watch](https://youtu.be/rOq6GO1ihqg) |
| 16 | Context graphs for AI agents, hands-on: decision traces an agent can query, plain RAG vs a context graph on the same local model, plus a Microsoft Fabric graph export | [16-context-graphs-for-ai-agents](16-context-graphs-for-ai-agents/) | [Watch](https://youtu.be/zbb1ywHqW2A) |
| 17 | Trustworthy AI with Semantica, hands-on: provenance for every fact, conflict checks, policy versions, a guardrail and a hash-chained audit trail, plain RAG vs Semantica on the same local model | [17-trustworthy-ai-with-semantica](17-trustworthy-ai-with-semantica/) | [Watch](https://youtu.be/6Lx4JSycNIc) |
| 18 | Virtual knowledge graphs, hands-on with Ontop: an ontology and mappings over live PostgreSQL tables, SPARQL rewritten to SQL, measured against an ETL copy into a triple store, plus a Microsoft Fabric tie-in | [18-virtual-knowledge-graphs](18-virtual-knowledge-graphs/) | [Watch](https://youtu.be/9TE_qgn4qWE) |
| 19 | Supply chain semantic model with dbt MetricFlow, hands-on: an Apache Ossie model converted to MetricFlow semantic models, metric queries, saved queries and exports, a dashboard, every metric verified in plain SQL, and a local AI agent answering an SLA question | [19-supply-chain-semantic-model-dbt-metricflow](19-supply-chain-semantic-model-dbt-metricflow/) | [Watch](https://youtu.be/hHz3NcQyBXM) |
| 20 | Vector databases for AI, hands-on with Qdrant: embeddings, similarity metrics, HNSW, IVF and quantization, chunking, metadata filters, hybrid search with RRF and local RAG with citations, plus pgvector and DuckDB vss on the same vectors | [20-vector-databases-for-ai](20-vector-databases-for-ai/) | [Watch](https://youtu.be/39KPiE605VU) |
| 21 | Bank KPIs from Apache Ossie, hands-on: an Apache Ossie package converted with the official apache-ossie-cube converter into Cube Core, served from ClickHouse, and shown in an Apache Superset dashboard with the ontology business conditions and violation tiles | [21-banking-ossie-cube-superset](21-banking-ossie-cube-superset/) | [Watch](https://youtu.be/5r-Sm2JJBOA) |
| 22 | Bank knowledge graph from Apache Ossie, hands-on: an Apache Ossie ontology and CSV data converted to RDF and OWL, loaded into Apache Jena Fuseki, and queried with SPARQL for three-hop links to a suspicious activity report, plus what an OWL reasoner adds | [22-banking-ossie-jena-sparql](22-banking-ossie-jena-sparql/) | [Watch](https://youtu.be/tNREArdgAwA) |
| 23 | Insurance claim SLA KPIs from Apache Ossie, hands-on: an Apache Ossie semantic model and ontology consumed by Saiku over DuckDB, explored in the Query Editor and a claims SLA dashboard, with the same metrics checked in MetricFlow and a what-if on one claim | [23-insurance-ossie-saiku](23-insurance-ossie-saiku/) | [Watch](https://youtu.be/uyWbsv6VzJo) |
| 24 | P&C underwriting KPIs and ontology from Apache Ossie, hands-on: one Apache Ossie package with a semantic model and an ontology, the KPIs run by Saiku over DuckDB in the Query Editor and a dashboard, and the ontology served through Saiku's AI API and MCP to a local LLM | [24-insurance-underwriting-saiku](24-insurance-underwriting-saiku/) | [Watch](https://youtu.be/9hdJS5ZM3Es) |
| 25 | Apache Polaris hands-on: managing Apache OSSIE semantic models in the catalog — add, list, inspect, update with entity-version, delete and re-add, with the official Polaris Console and a lesson companion UI that shows the ontology from the package beside the model | [25-retail-ossie-polaris](25-retail-ossie-polaris/) | [Watch](https://youtu.be/gvI9FAhrXS4) |
| 26 | Semantica hands-on: building a context layer for AI with the official Explorer — entities, policy versions and decision traces for a fictional shop, then plain RAG vs a context pack on the same local model | [26-semantica-context-layer](26-semantica-context-layer/) | [Watch](https://youtu.be/XqZBkfYnmB4) |
| 27 | Build a Text-to-SQL agent using a semantic layer, hands-on: raw Text-to-SQL vs governed metrics side by side on revenue questions (ARR, NRR, churn, net revenue), checked against the close, fully local | [27-text-to-sql-semantic-layer](27-text-to-sql-semantic-layer/) | [Watch](https://youtu.be/ZVcqbNPDBH0) |
| 28 | MCP explained, hands-on: an MCP server that exposes a DuckDB warehouse and a semantic catalog to a local AI agent, with tools, resources, bearer auth, role permissions and an audit log | [28-mcp-enterprise-data-layer](28-mcp-enterprise-data-layer/) | [Watch](https://youtu.be/aGqvXJvb6y8) |
| 29 | NVIDIA Auto-Ontology hands-on: ground a text-to-SQL agent on a fictional coffee roaster with a certified ontology (Net Revenue $24,292.65 vs a raw $31,164.93) | [folder](29-nvidia-auto-ontology/) | [YouTube](https://youtu.be/a6RTWQb3XBU) |
| 30 | Why AI agents need real-time data: Kafka, Flink and an event-driven agent react to a shipment delay while a batch agent reading yesterday's snapshot misses it | [folder](30-realtime-data-ai-agents/) | [YouTube](https://youtu.be/yJxrknO2J8A) |
| 31 | Agent-ready data architecture: OKF context, Apache Ossie semantics, GraphRAG with human approval, and OPA policy outside the model, behind one MCP server | [folder](31-agent-ready-data-architecture/) | [YouTube](https://youtu.be/JibGkikgHFg) |
| 32 | Is the data warehouse dead? A local AI lakehouse: Iceberg and Delta tables read in place by DuckDB, governed metrics and an ontology in Saiku over MCP, LanceDB document search, and an agent that finds the what, the why and the fix | [folder](32-ai-native-lakehouse/) | [YouTube](https://youtu.be/ACUHuoZ9Xos) |
| 33 | Can AI agents build, monitor and repair data pipelines? A Dagster pipeline with a data contract and blocking checks breaks on an unannounced vendor unit change, and a local agent diagnoses it, tests a fix in a sandbox and waits for human approval before the rerun is validated in Saiku | [folder](33-agentic-dataops/) | [YouTube](https://youtu.be/igGWZZDv9iw) |
| 34 | GraphRAG vs traditional RAG, hands-on: a local knowledge graph with Leiden communities, local and global search, typed by an Apache Ossie ontology from Saiku, scored against vector RAG on six questions over three runs | [folder](34-graphrag-vs-rag/) | [YouTube](https://youtu.be/4IrpYXTuGKU) |
| 35 | Build an AI data agent that actually queries your enterprise data: a naive text-to-SQL baseline vs a data agent grounded in an Apache Ossie semantic model and ontology from Saiku over MCP, with self-correction, guardrails and a grounding check, scored on eight questions over three runs | [folder](35-ai-data-agent/) | [YouTube](https://youtu.be/yniqe_UnPRE) |

| 36 | What is a data agent? A simple explainer with a short history, the agent loop, use cases and a tiny hands-on script (three questions on the Lesson 35 stack: an answer, a guardrail, an honest "not in the data") | [folder](36-what-is-a-data-agent/) | [YouTube](https://youtu.be/LHNdb2d6muU) |
| 37 | Build an MCP server for a SQL database: discovery tools, a query guard and an engine wall, connected to Claude Desktop or a local agent (two right answers, two refusals, 11/11 guardrail checks) | [folder](37-mcp-server-for-sql-database/) | [YouTube](https://youtu.be/kyz0k8rOjFM) |
| 38 | Insurance Claims SLA KPIs with Saiku and DuckDB | [folder](38-insurance-claims-sla/) | [YouTube](https://youtu.be/NU4Skdhoi-0) |
| 39 | Build a supply chain data agent: a metric catalog, certified views, five tools (four read-only, one draft-only), evidence SQL and gold checks on the raw tables (4 of 4 answers verified, a change request turned into a draft) | [folder](39-supply-chain-data-agent/) | [YouTube](https://youtu.be/AEQD36b6GXw) |
| 40 | How text-to-SQL works inside: nine stages printed live (parse, schema linking, prompt, generate, sqlglot validation, safety, read-only execution, repair, verify), four runs with a fan-out repair and a wrong answer that passed every automatic check, and a failure lab (6 of 6 caught) | [folder](40-text-to-sql-internals/) | [YouTube](https://youtu.be/qvJ6XmUhhXQ) |
| 41 | Build a UI for an open-source ontology agent (OntoCast): starter ontology, proposed terms, extracted triples, SHACL validation, a live knowledge graph and SPARQL questions, with honest small-model results | [folder](41-ontology-agent-ui/) | [YouTube](https://youtu.be/hZet-u_zzCA) |
| 42 | Customer profitability at a fictional bank: an AI agent that combines an Apache OSSIE semantic model, an Apache OSSIE ontology and an OKF bundle of definitions and reporting policies, with governed answers | [folder](42-bank-customer-profitability/) | [YouTube](https://youtu.be/xlpqzOpjUJo) |
| 43 | Payment reconciliation with DataSQRL: a streaming SQRL pipeline, generated MCP tools and a local AI agent that finds, explains and prices every settlement break | [folder](43-payment-reconciliation-agent/) | [YouTube](https://youtu.be/a9h0246IjXY) |
| 44 | Grid reliability with Datus Agent: governed SAIDI and SAIFI metrics, business rules and a local LLM that get the outage number right | [folder](44-grid-reliability-datus-agent/) | [YouTube](https://youtu.be/d7jVE5uMDnI) |
| 45 | Predictive maintenance drift monitoring: ontology, Apache OSSIE metrics, OKF rules and a local agent that catches silent model drift | [folder](45-predictive-maintenance-drift-monitoring/) | [YouTube](https://youtu.be/Ra7xwVwBZmY) |
| 46 | The data work behind AI models: labeling guidelines, agreement and label cleaning, fine-tuning data files and filtered synthetic data, scored on a real holdout | [folder](46-data-work-behind-models/) | [YouTube](https://youtu.be/m_puvAQantg) |
| 47 | Skills vs MCP vs RAG vs Memory: one local agent, one tea shop, 20 questions answered five ways and scored on accuracy, freshness, latency and tokens | [folder](47-skills-mcp-rag-memory/) | [YouTube](https://youtu.be/AeH9mK-fqH8) |
| 48 | Self-hosted LLM for private data: redact PII locally with llama.cpp, compare quantizations, measure throughput and work out the real cost per token | [folder](48-self-hosted-llm-private-data/) | [YouTube](https://youtu.be/CH8gSPUeggg) |
| 49 | Taxonomy vs ontology vs knowledge graph: one gear rental domain built three ways, answered by SPARQL and SHACL vs a local LLM against gold, then an Apache OSSIE package in Saiku | [folder](49-taxonomy-ontology-knowledge-graph/) | [YouTube](https://youtu.be/4bIy_cp1j_E) |
| 50 | Why your AI agent fails silently: a local tool-calling agent traced with OpenTelemetry GenAI conventions into Langfuse and Arize Phoenix; trace rules vs logs vs ground truth | [folder](50-ai-agent-observability/) | [YouTube](https://youtu.be/VLMmCZ5FEyU) |
| 51 | How to monitor multi-agent systems in production: a LangGraph supervisor team traced with OpenTelemetry into self-hosted Langfuse; span-based alerts and production guards vs ground truth | [folder](51-monitor-multi-agent-systems/) | [YouTube](https://youtu.be/cB3V4BIa6ZE) |
| 52 | LLM evaluation vs agent evaluation: one local tool-using agent scored with Ragas and DeepEval RAG metrics, DeepEval agentic metrics, deterministic checks and a local Braintrust Eval(), against real task success | [folder](52-llm-vs-agent-evaluation/) | [YouTube](https://youtu.be/0haE8xEMeSM) |
| 53 | Building an AI agent testing framework: synthetic test data, deterministic pytest assertions, an LLM judge only where needed, a regression gate and pass@k, scored against a human review of every reply | [folder](53-ai-agent-testing-framework/) | [YouTube](https://youtu.be/waA8oDPkv7M) |
| 54 | The OpenTelemetry revolution for AI agents: three local agents traced with the GenAI semantic conventions, one W3C traceparent across services, a Collector fanning out to Jaeger and Phoenix; critical path and tokens per agent, fixes measured before and after | [folder](54-opentelemetry-for-ai-agents/) | [YouTube](https://youtu.be/Wa94q-BqXfQ) |
| 55 | Apache Iceberg: why open table formats matter for AI data infrastructure, hands-on with snapshots, time travel, rollback and three engines on one table | [folder](55-apache-iceberg-ai-data-infrastructure/) | [YouTube](https://youtu.be/sU6uPuFJb_o) |
| 56 | Trino + Apache Iceberg: building a universal SQL layer for AI agents, hands-on with federated queries, pushdown, partition pruning, a governed SQL gateway and a hash-chained audit log | [folder](56-trino-iceberg-universal-sql-layer/) | [YouTube](https://youtu.be/7dGYKEEBn9Q) |
| 57 | Text-to-SQL is not enough: how AI agents should understand enterprise data, hands-on with silent semantic bugs, a semantic layer in dbt MetricFlow and Cube, and an enterprise ontology in RDF/OWL | [folder](57-text-to-sql-semantic-layer-ontology/) | [YouTube](https://youtu.be/2IsvaUYixlk) |
| 58 | Building an AI-ready lakehouse: from raw Parquet files to AI-accessible business data, hands-on with Bronze, Silver and Gold layers, Delta Lake and Iceberg side by side, quarantine, a data catalog and column-level lineage | [folder](58-ai-ready-lakehouse-raw-parquet-to-business-data/) | [YouTube](https://youtu.be/sK-Tj37fCXs) |
| 59 | MCP + Trino: giving AI agents access to thousands of enterprise data tables, hands-on with an MCP server over Trino, progressive schema discovery, federated queries over Iceberg, PostgreSQL and memory, and SQL guardrails with an audit log | [folder](59-mcp-trino-enterprise-data-tables/) | [YouTube](https://youtu.be/LqDjp3pe9Aw) |
| 60 | How to build a governed data access layer for autonomous AI agents, hands-on with PostgreSQL forced row-level security, column masking, signed identity tokens propagated to the database session, sqlglot query validation, a hash-chained audit ledger and live attack tests | [folder](60-governed-data-access-layer-ai-agents/) | [YouTube](https://youtu.be/9VGG-98U1JY) |
| 61 | The rise of context engineering: why managing context beats prompt engineering, hands-on with a prompt engineered vs context engineered agent over an eight turn incident, the four pillars (Write scratchpad, Select, Compress, Isolate), token budgets, lost in the middle and a head to head scorecard | [folder](61-context-engineering-vs-prompt-engineering/) | [YouTube](https://youtu.be/9erXnDnDJuU) |
| 62 | AI memory, knowledge and data understanding: why agents need all three layers, hands-on with memory only, live data only and unified three layer agents over eight hospital supply tasks, memory supersession, a versioned semantic knowledge graph, live SQLite queries, conflict precedence, provenance and a head to head scorecard | [folder](62-ai-memory-knowledge-data-understanding/) | [Watch](https://youtu.be/WSm4cOdJrPo) |
| 63 | How to build a data catalog that AI agents can actually understand, hands-on with a raw schema agent vs an agent-ready catalog agent over eight freight analytics tasks, six catalog metadata layers, progressive discovery, join fan-out guards, PII rules, a plan validator and a head to head scorecard | [folder](63-agent-ready-data-catalog/) | [YouTube](https://youtu.be/MuZaRDjwkHA) |
| 64 | Data contracts for AI: preventing broken AI applications when data schemas change, hands-on with an unprotected pipeline vs a contract-enforced pipeline over eight schema change and data quality incidents, versioned contracts, schema evolution, a backward compatibility gate in CI, runtime validation, data quality checks, a dead letter quarantine and a head to head scorecard | [folder](64-data-contracts-for-ai/) | [YouTube](https://youtu.be/f1RrieLRbaE) |
| 65 | Agent state and memory on the lakehouse: Lakebase + LangGraph hands-on with PostgresSaver checkpoints, PostgresStore memory, crash recovery, human-in-the-loop interrupts, Synced Tables to Parquet + DuckDB, and copy-on-write database branching with PII masking and time-travel replay | [folder](65-agent-state-memory-lakebase-langgraph/) | [YouTube](https://youtu.be/4y369sy7NvE) |
| 66 | LTAP and the real-time lakehouse: unifying transactional and analytical workloads on one governed Delta Lake / Iceberg copy, hands-on comparison of legacy two-copy ETL vs unified LTAP single-copy (Reyden serving pattern + Delta Lake + DuckDB) with 0 double-bookings, sub-millisecond point lookups, live OLAP joins, and zero governance drift | [folder](66-ltap-real-time-lakehouse/) | [YouTube](https://youtu.be/yW0Cl1zkp3A) |
| 67 | The multimodal lakehouse: Lance and LanceDB for images, audio, search and SQL, hands-on with 2,000 real multimodal reef surveys (PNG, WAV, field notes, metadata, 128-d embeddings), Lance vs Parquet random access (37.7× faster point lookups, 11.5× faster training batches), vector, BM25 and hybrid search, zero-copy DuckDB, Polars and Pandas analytics, and ACID time travel rollback | [folder](67-multimodal-lakehouse-lance-lancedb/) | [YouTube](https://youtu.be/UVx_MYZWReI) |
| 68 | The context and governance layer: Unity Catalog, semantic layers and open standards (Genie Ontology, Unity Catalog Metrics, Apache OSSIE, Apache Polaris), hands-on with DuckDB, YAML business ontology and canonical metric views (0.0% ARR drift across SQL/BI/AI Agent vs +27.1% raw agent error, 29.86× join fan-out prevented), role-based GDPR row filters, PII column masking, raw-table blocking, and a live FastAPI audit control plane | [folder](68-context-governance-unity-catalog-semantic-layer/) | [YouTube](https://youtu.be/SekxaXeCtWE) |
| 69 | Zero-copy interoperability: Delta Lake, Iceberg and cross-platform access (Unity Catalog Open APIs, bidirectional Databricks + Microsoft Fabric, Snowflake & GCP on Iceberg), hands-on with ONE physical Parquet copy (4.90 MB, 0 B duplicated, identical Linux inodes), UniForm Iceberg v2 metadata bridge (44.0 KB = 0.876% overhead, 66.4% storage saved vs 3-copy ETL), FastAPI Iceberg REST v1 + Delta Sharing server, 0.00% drift across Polars, PyIceberg and DuckDB, and live +15k streaming + materialized view sync in 148.8 ms | [folder](69-zero-copy-delta-iceberg-interoperability/) | [YouTube](https://youtu.be/qHuEgQGd3Bk) |
| 70 | Embeddings, rerankers and late interaction (ColBERT, ColPali, NVIDIA Nemotron ColEmbed V2 on ViDoRe V3, Matryoshka MRL, BGE cross-encoder, LLM rerankers), hands-on local ONNX benchmark on 80 Vespera Precision Optics technical docs, 24 queries and 12 visual spec sheets: Dense 768-d 54.2% R@1, Matryoshka 64→768 12× hot RAM savings (0.24 GB/1M), ColBERT v2.0 MaxSim 100.0% R@1 in 15.8 ms, Dense + BGE-reranker 100.0% R@1 in 474.2 ms, Visual Patch MaxSim 100.0% vs 58.3% flat OCR | [folder](70-embeddings-rerankers-late-interaction/) | [Watch](https://youtu.be/wz53HeRjcpk) |
| 71 | Training-data curation (cleaning, rule-based & model-based quality filtering, PII redaction, 3-tier Exact SHA-256 + MinHash LSH + Semantic deduplication; NVIDIA NeMo Curator, Hugging Face DataTrove, Data-Juicer), hands-on 6-stage local pipeline on 180 Kestrel Biofoundry docs: 15,355 → 4,933 tokens (-67.9%, ~3.1× compute saved), 38 PII tokens scrubbed, 100% precision on 60/60 core SOPs | [folder](71-training-data-curation-dedup-filtering/) | [Watch](https://youtu.be/ibuOpCySZPo) |
</details>

## 🚀 Getting Started

1. **Pick a track** from [Learning Paths](#-learning-paths), or jump to any video in the [catalog](#-video-catalog).
2. **Watch the video**, then open its folder and follow the README step by step.
3. **Run it yourself**, then change the data or the question and see what breaks. That is where the learning sticks.

### Prerequisites

<details open>
<summary><b>Track A: Microsoft Fabric (folders 01 and 02)</b></summary>

- A Microsoft Fabric workspace on a Fabric-enabled capacity, and permission to create items in it
- For folder 02: Database Admin permission on the KQL database (you have it if you created the Eventhouse)
- The sample file in [01-eventhouse-create-and-ingest/data/](01-eventhouse-create-and-ingest/data/), or a fresh copy from its generator script

</details>

<details open>
<summary><b>Track B: Python (folders 03 to 08 and 10 to 13)</b></summary>

- Python 3.11 or later and Git
- Each folder has its own `requirements.txt` (for example PyYAML, rich, DuckDB, sqlglot, networkx, rdflib, owlrl, dbt-core and MetricFlow)
- Folders 03 and 04 also clone the Apache Ossie (incubating) repository; their READMEs show how
- Folder 08 also needs Java 21+ and the Saiku release download; its README shows how
- Folder 10 pins dbt-core, dbt-duckdb and dbt-metricflow versions tested together; it runs on Python 3.11 or 3.12
- Folder 11 reuses the folder 10 warehouse and calls a local model behind an OpenAI-compatible API (the video uses llama.cpp with Qwen3-4B-Instruct-2507); it pins wrenai and wren-pydantic and runs on Python 3.12
- Folder 12 also reuses the folder 10 warehouse, installs Cube Core from npm (Node.js 20+, no Docker) and calls the same kind of local model through an MCP server; it runs on Python 3.12
- Folder 13 calls a local model (the video uses llama.cpp with Qwen2.5-Coder-3B-Instruct) through any OpenAI-compatible API
- Folders 16 and 17 call a local model (the videos use llama.cpp with Qwen2.5-7B-Instruct Q4_K_M) through any OpenAI-compatible API; folder 17 installs Semantica 0.7.0 from PyPI
- Folder 18 also needs PostgreSQL (a local Docker container works), Java 17+ and the Ontop 5.5 CLI; its README shows how
- Folder 20 runs Qdrant as a single binary (no Docker), embeds on the CPU with FastEmbed, and calls a local model (the video uses llama.cpp with Qwen3-4B-Instruct-2507 Q4_K_M) through any OpenAI-compatible API; its optional pgvector step needs PostgreSQL 17 with pgvector 0.8
- Apart from folders 11, 12, 13, 16, 17 and 20, no LLM is called; no paid API key is needed anywhere

```bash
git clone https://github.com/aniket-work/data-for-ai.git
cd data-for-ai/05-context-layers-for-ai    # or any folder from 03 to 08, 10 to 18, or 20
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# then follow the folder's README
```

</details>

<details open>
<summary><b>Track C: Agentic data management (folder 09)</b></summary>

- Python 3.11 or later and Git
- A local model behind an OpenAI-compatible API with tool calling: the video uses llama.cpp with Qwen3-4B-Instruct-2507 (about 2.5 GB); Ollama, LM Studio, vLLM or oMLX also work
- No cloud account and no API key; the folder README shows how to point the agent at your server

</details>

> [!IMPORTANT]
> Never put passwords, connection strings, workspace or tenant identifiers, or other private details into this repo or into a pull request.

## 🗂️ Repo Structure

```text
data-for-ai/
├── 01-eventhouse-create-and-ingest/      Track A · Eventhouse, Get data, first KQL
├── 02-tables-and-materialized-views/     Track A · tables, duplicates, materialized views
├── 03-ontology-with-apache-ossie/        Track B · ontology, semantic model, mapping
├── 04-semantic-model-with-apache-ossie/  Track B · datasets, metrics, name resolution
├── 05-context-layers-for-ai/             Track B · five layers, one context graph
├── 06-one-business-four-models/          Track B · taxonomy, ontology, KG, semantic layer
├── 07-one-disruption-six-trends/         Track B · six lenses, one scorecard
├── 08-semantic-layer-with-saiku/         Track B · OLAP cube, MDX, SQL, AI Query API
├── 09-ai-data-engineering-agent/         Track C · local data agent, guardrails, data contract
├── 10-metricflow-banking-metrics/        Track B · dbt semantic models, MetricFlow metrics, generated SQL
├── 11-wrenai-semantic-text-to-sql/       Track B · WrenAI MDL, raw vs semantic text-to-SQL, scored eval
├── 12-cube-semantic-layer-ai-agent/      Track B · Cube views, access policies, SQL/REST/GraphQL, MCP agent
├── 13-context-engineering-for-ai-agents/ Track B · six context layers, guard, raw vs curated vs polluted
├── assets/readme/                        Images for this page (and their HTML sources)
├── LICENSE
└── README.md
```

Inside a lesson folder you will usually find:

| Path | What it holds |
| --- | --- |
| `README.md` | The written lesson: concepts, prerequisites and step-by-step instructions |
| `data/` | Sample data, or the script that regenerates it |
| `kql/` or `*.py` | The queries and code used in the video |
| `models/`, `context/`, `ontology/` … | Lesson-specific YAML, Turtle or JSON documents |
| `diagrams/` | Diagrams as PNG, SVG, interactive HTML and their source |
| `docs/` | Concept notes, and from folder 03 on, the slides from the video |

## 🛣️ Roadmap

- [x] Track A: Eventhouse basics (01) and materialized views (02)
- [x] Track B: Apache Ossie ontology and semantic model, context layers, four models, six trends, semantic layer with Saiku (03 to 08)
- [x] Track B: bank metrics defined once with MetricFlow on dbt and DuckDB (10), part 1 of a series on one fictional bank
- [x] Track C: an AI data engineering agent with a local model (09)
- [x] Track B: text-to-SQL with and without a semantic layer, using WrenAI on the same bank (11), part 2 of the bank series
- [x] Track B: the bank's semantic layer with Cube, served over SQL, REST, GraphQL and MCP to an AI agent with access controls (12), part 3, completing the bank series
- [x] Track B: context engineering for AI agents: raw schema vs a curated context layer vs context pollution, with the same local model (13)
- [ ] Next: Microsoft Fabric Eventhouse part: update policies and stored functions (folder 14)
- [ ] Launch the **dataforai.club** website with written guides and learning paths
- [ ] More series on the data side of AI, one video and one folder at a time

New lessons land here first as a numbered folder, then in the catalog above as soon as the video is live.

## 🤝 Community and Contributing

Found a typo, a broken step or a version change? Contributions are welcome.

- **Report a problem:** open an [issue](https://github.com/aniket-work/data-for-ai/issues) and name the folder and step.
- **Suggest a fix:** open a pull request. Keep it small and focused on one folder.
- **Ask a question or suggest a topic:** leave a comment under the matching YouTube video.

Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. If this repo helps you, a ⭐ helps others find it.

## 📣 Connect

<p align="center">
  <a href="https://www.youtube.com/@data-4-ai"><img src="https://img.shields.io/badge/Subscribe-YouTube-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="Subscribe on YouTube"></a>
  <a href="https://github.com/aniket-work/data-for-ai"><img src="https://img.shields.io/badge/Star-GitHub-181717?style=for-the-badge&logo=github&logoColor=white" alt="Star on GitHub"></a>
  <img src="https://img.shields.io/badge/dataforai.club-Coming%20soon-64748B?style=for-the-badge" alt="dataforai.club website coming soon">
</p>

## 📚 Official Starting Points

- [Eventhouse overview](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/eventhouse)
- [Get started with Real-Time Intelligence](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/get-started-with-real-time-intelligence)
- [Apache Ossie (incubating)](https://github.com/apache/ossie)
- [Saiku](https://github.com/spiculedata/saiku)
- [MetricFlow](https://github.com/dbt-labs/metricflow) and [dbt-duckdb](https://github.com/duckdb/dbt-duckdb)
- [WrenAI](https://github.com/Canner/WrenAI)
- [Cube](https://github.com/cube-js/cube) and the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [llama.cpp](https://github.com/ggml-org/llama.cpp) and [DuckDB](https://duckdb.org/docs/)

## 📄 License

Released under the [MIT License](LICENSE). Microsoft Fabric and other product names are trademarks of their respective owners; this is an independent learning project.

<p align="center"><sub><b>Data for AI</b> · Learn → Build → Publish → Iterate</sub></p>
