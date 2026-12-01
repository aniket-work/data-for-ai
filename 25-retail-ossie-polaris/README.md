# 25 — Apache Polaris Hands-On: Managing Apache OSSIE Semantic Models

**Stack:** Apache OSSIE (incubating) package → Apache Polaris 1.9.1 (beta semantic-model API) → official Polaris Console + Lesson 25 Semantic Model Explorer
**Domain:** fictional omnichannel retailer **Ashgrove Mercantile** (all names and figures are made up)
**Period:** Q3 2026 (1 July 2026 to 30 September 2026), as of 2026-09-30

## Learning objective

You already have an Apache OSSIE package for a retail book of business. This lesson shows how to **manage that semantic model in Apache Polaris**, the open catalog: add it, list and select it, inspect it, update it with optimistic concurrency, delete it, and register it again.

The same package also carries an **ontology** (merchant, channels, customers, products, orders, returns and inventory, and how they relate). Polaris 1.9.1 catalogs the semantic model document only — `version` plus `semantic_model`. The ontology is not stored as a catalog entity. We still show both, side by side, in the lesson companion UI: the model from Polaris, the ontology from the package.

Polaris stores and vends the model. It does **not** execute metrics, and it is **not** an OWL reasoner.

## Architecture

![Architecture: OSSIE package, Iceberg tables in the retail namespace, Apache Polaris catalog, official Console and the lesson explorer](docs/polaris-architecture.png)

## What lives where

| What | Defined in | Becomes |
|------|------------|---------|
| KPI formulas | `ossie/semantic_model.yaml` (12 metrics) | the document you register in Polaris |
| Concepts and links | `ossie/ontology.yaml` (12 concepts) | shown from the package, beside the cataloged model |
| Concept → dataset | `ossie/mapping.yaml` | ties the two together |
| Physical tables | Iceberg tables in namespace `retail` | `dataset.source` values such as `retail.orders` |
| Catalog | Apache Polaris 1.9.1 | add / list / load / update / drop |
| Official UI | Polaris Console at http://localhost:8080 | catalogs, the `retail` namespace, Iceberg tables |
| Lesson companion UI | explorer at http://localhost:8280 | register, inspect, update, delete the OSSIE model, with the ontology beside it |

## The metrics (Q3 2026, documented figures)

These are the intended values for the Ashgrove book. Polaris catalogs the definitions; it does not run the SQL.

| Metric | Formula (from `semantic_model.yaml`) | Value |
|--------|--------------------------------------|-------|
| `net_sales` | sum of line net amounts | 4,800,000 |
| `order_count` | distinct orders | 16,000 |
| `average_order_value` | net sales / order count | 300 |
| `units_sold` | sum of line quantities | 28,800 |
| `units_per_transaction` | units sold / order count | 1.80 |
| `cost_of_goods` | sum of line cost | 2,640,000 |
| `gross_margin` | (net sales − cost of goods) / net sales | 0.45 |
| `return_amount` | sum of return amounts | 384,000 |
| `return_rate` | return amount / net sales | 0.08 |
| `on_time_fulfillment_rate` | share of orders fulfilled on time | 0.945 |
| `digital_sales` | net sales through the digital channel | 2,976,000 (62%) |
| `sell_through_rate` | units sold / (units sold + units on hand) | 0.72 |

![How the retail KPIs are built from orders, returns and inventory](docs/retail-kpis.png)

## The ontology (12 concepts)

Store and digital channels extend Channel. An Order is placed by a Customer and sold through a Channel. An OrderLine is part of an Order and is for a Product. A Return is against an Order. An InventoryPosition is for a Product.

![Ontology: merchant, channels, customer, product, order, return and inventory](docs/retail-ontology.png)

## Run the demo

Prerequisites: Docker with Docker Compose v2, Python 3.11 or later, network access to pull images. The official Polaris Console image is not on Docker Hub; `run-local.sh` builds it once from [apache/polaris-tools](https://github.com/apache/polaris-tools).

```bash
cd 25-retail-ossie-polaris
./run-local.sh              # catalog, namespace, Iceberg tables, Console, explorer
./run-local.sh --register   # also register the OSSIE semantic model
./run-local.sh --check      # add, list, update, delete and re-add against a live Polaris
./run-local.sh --down       # stop the stack
```

Local demo credentials (not for production): client id `demo`, client secret `local-demo`.

That script:

1. Starts Apache Polaris 1.9.1 with `ENABLE_SEMANTIC_MODELS=true`, RustFS for object storage, the official Polaris Console, and this lesson's explorer.
2. Creates catalog `ashgrove`, namespace `retail`, and the eight Iceberg tables the model points at (`retail.orders`, `retail.sales_result`, and so on). Polaris rejects a model whose `dataset.source` does not resolve to an existing table.
3. Optionally registers `ashgrove_retail` and runs the CRUD check.

Open the **official Polaris Console** at http://localhost:8080 (sign in with `demo` / `local-demo`) and browse catalog `ashgrove`, namespace `retail`, and the Iceberg tables. Then open the **Lesson 25 Polaris Semantic Model Explorer** at http://localhost:8280:

1. Click **Connect**, then **Register package**. The model is stored in Polaris.
2. Select `ashgrove_retail`. Metrics, datasets and `retail.<table>` sources appear on the left; the 12 ontology concepts appear on the right, loaded from `ossie/ontology.yaml`.
3. Click **Update description**. The `entity-version` changes (optimistic concurrency). A stale version returns HTTP 409.
4. Click **Delete from catalog**, then register the package again.

## The catalog API

Feature flag (off by default; already on in this compose file):

```
polaris.features."ENABLE_SEMANTIC_MODELS"=true
```

Endpoints, under the catalog prefix:

```
GET/POST    /api/catalog/polaris/v1/{catalog}/namespaces/{namespace}/semantic-models
GET/PUT/DELETE  /api/catalog/polaris/v1/{catalog}/namespaces/{namespace}/semantic-models/{name}
```

The create body wraps the Ossie document as a JSON string:

```json
{
  "name": "ashgrove_retail",
  "document": {
    "version": "0.3.0.dev0",
    "semantic_model": "{...json string of the model...}"
  }
}
```

An update must send the `entity-version` you last read. `dataset.source` must be a namespace-qualified identifier such as `retail.orders`.

## Honest limits

- The semantic-model API in Polaris 1.9.1 is **beta** and may change.
- Polaris does not execute the metric SQL.
- Polaris does not store or reason over the ontology. The package still carries it, and the explorer shows it next to the cataloged model.

## License

The lesson code in this folder is for the Data for AI series. Apache Polaris, Apache Iceberg and Apache OSSIE are trademarks of the Apache Software Foundation.
