"""Generate 900 realistic LLM queries across 3 traffic profiles for Meridian Parcel Systems.

Profiles (300 queries each = 900 total):
  1. support_faq          - High-repetition customer support & FAQ traffic (paraphrases + 18 tier traps)
  2. mixed_copilot        - Moderate repetition + 60 entity/tenant/date/action traps + 105 diverse ops tasks
  3. long_tail_analytics  - 92% genuinely unique diverse ad-hoc analytical queries + 8% repeated exec KPIs
"""
from __future__ import annotations

import json
import random
from pathlib import Path

OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "traffic_dataset.json"
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def build_support_faq(rng: random.Random) -> list[dict]:
    """300 queries: 252 paraphrased recurring FAQ intents, 30 unique edge cases, 18 tier traps."""
    faq_intents = [
        ("reset_api_key", [
            "How do I rotate my Meridian Parcel API key without downtime?",
            "Steps to rotate our Meridian Parcel API key without downtime",
            "Can I regenerate an API key in Meridian Parcel without breaking active shipments?",
            "How do I rotate production API credentials in Meridian Parcel Systems?",
            "Guide to zero-downtime API key rotation for Meridian Parcel",
            "How can our team rotate an expiring Meridian Parcel API key?",
        ]),
        ("webhook_retry", [
            "What is the retry backoff schedule for failed delivery webhooks?",
            "How many times does Meridian retry a failed delivery webhook after a 500 error?",
            "Explain Meridian Parcel webhook retry backoff intervals and dead-letter queue",
            "When a delivery webhook endpoint times out, what is the retry backoff schedule?",
            "What retry backoff policy do Meridian delivery webhooks use?",
        ]),
        ("customs_cn23", [
            "Which international shipments require a CN23 customs declaration?",
            "When do I need to attach a CN23 customs declaration versus CN22 for EU parcels?",
            "Rules for generating CN23 customs declarations in Meridian Parcel",
            "Does an international parcel to Germany require a CN23 customs declaration?",
            "Requirements for CN23 customs declarations on international parcels",
        ]),
        ("label_zpl", [
            "How do I print 4x6 ZPL thermal shipping labels at 300 DPI?",
            "Configure 300 DPI 4x6 ZPL thermal shipping labels for Zebra printers",
            "Why is my 4x6 ZPL thermal shipping label cutting off at 300 DPI?",
            "API parameter to request 4x6 ZPL thermal shipping labels at 300 DPI",
            "How to switch shipping labels from PDF to 4x6 ZPL thermal at 300 DPI?",
        ]),
        ("invoice_cycle", [
            "When are monthly Meridian Parcel usage invoices generated and charged?",
            "What day of the month are monthly Meridian Parcel usage invoices billed?",
            "Explain the monthly Meridian Parcel billing cycle and invoice charge dates",
            "When will our monthly Meridian Parcel usage invoice appear in billing?",
            "How does Meridian schedule monthly usage invoices and auto-debit dates?",
        ]),
        ("rate_limit", [
            "What happens when we hit HTTP 429 rate limits on the rates endpoint?",
            "How do I read the Retry-After header when hitting HTTP 429 rate limits?",
            "Why am I getting HTTP 429 rate limits on the Meridian carrier rates endpoint?",
            "Best practices for handling HTTP 429 rate limits on the rates API",
        ]),
        ("cold_chain_sensor", [
            "How do I pair a Bluetooth temperature logger with a cold-chain parcel?",
            "Steps to pair a Bluetooth temperature sensor with a Meridian cold-chain parcel",
            "How to attach a Bluetooth temperature logger ID to a cold-chain shipment?",
            "Where in the API do I pair a Bluetooth temperature logger for a cold-chain box?",
        ]),
        ("address_validation", [
            "How does Meridian validate residential vs commercial delivery addresses?",
            "Why was our warehouse address flagged as residential by address validation?",
            "Does Meridian address validation distinguish residential vs commercial addresses?",
            "How to validate residential vs commercial delivery addresses before buying a label?",
        ]),
        ("batch_manifest", [
            "How do I generate an end-of-day carrier scan manifest for 500 parcels?",
            "API call to generate an end-of-day carrier pickup manifest for UPS and FedEx",
            "Creating an end-of-day carrier scan manifest barcode sheet for daily pickups",
            "How to batch-close shipments into an end-of-day carrier scan manifest?",
        ]),
        ("return_qr", [
            "How do I generate a printerless QR return code for customers?",
            "Can shoppers return parcels with a printerless mobile QR return code?",
            "Enable printerless QR return codes in the Meridian returns portal",
            "API endpoint to generate a printerless QR return code for an order",
        ]),
        ("insurance_claim", [
            "What documents are required to file a damaged-parcel insurance claim?",
            "How do I submit a damaged-parcel shipping insurance claim with photos?",
            "Checklist of documents needed to file a damaged-parcel insurance claim",
            "Filing a Meridian damaged-parcel transit insurance claim",
        ]),
        ("sso_saml", [
            "How do I configure Okta SAML 2.0 single sign-on for Meridian?",
            "Setting up Okta SAML 2.0 single sign-on and SCIM role mapping in Meridian",
            "Where do I upload Okta IdP metadata XML for SAML 2.0 single sign-on?",
            "Steps to configure Okta SAML 2.0 SSO for all warehouse operators",
        ]),
        ("sandbox_mode", [
            "How do I test carrier label creation in sandbox mode without real charges?",
            "Using Meridian sandbox mode API keys to test carrier label creation",
            "Does sandbox mode generate mock tracking numbers and webhook events?",
            "How to test simulated customs holds in Meridian sandbox mode?",
        ]),
        ("dim_weight", [
            "How does Meridian calculate dimensional weight for oversized boxes?",
            "What divisor does Meridian use to calculate dimensional weight on air parcels?",
            "Formula for calculating dimensional weight for oversized boxes in Meridian",
            "Why was our oversized box billed at dimensional weight instead of actual weight?",
        ]),
        ("multi_piece", [
            "How do I create a multi-piece shipment sharing one master tracking ID?",
            "Creating a multi-piece shipment with four boxes under one master tracking ID",
            "Does Meridian support multi-piece shipments sharing a single master tracking ID?",
            "How to link child parcel labels into a multi-piece master shipment?",
        ]),
    ]

    queries: list[dict] = []
    for intent_id, variants in faq_intents:
        queries.append({
            "profile": "support_faq",
            "query": variants[0],
            "intent_id": intent_id,
            "answer_key": f"{intent_id}:shared:all:2026:none",
            "tenant_id": "shared",
            "plan_tier": "all",
            "fiscal_period": "2026",
            "entity_scope": "none",
            "is_write_action": False,
            "is_trap": False,
            "static_tokens": 3200,
            "dynamic_tokens": 360,
            "output_tokens": 320,
        })
    while len(queries) < 252:
        intent_id, variants = rng.choice(faq_intents)
        q_text = rng.choice(variants)
        queries.append({
            "profile": "support_faq",
            "query": q_text,
            "intent_id": intent_id,
            "answer_key": f"{intent_id}:shared:all:2026:none",
            "tenant_id": "shared",
            "plan_tier": "all",
            "fiscal_period": "2026",
            "entity_scope": "none",
            "is_write_action": False,
            "is_trap": False,
            "static_tokens": 3200,
            "dynamic_tokens": 360,
            "output_tokens": 320,
        })

    # 18 subtle tier-sensitive trap queries (3 base intents x 3 plans x 2 variants)
    tier_traps = [
        ("sla_refund", "What is the SLA refund credit policy for {plan} plan customers?"),
        ("sla_refund", "Explain late-delivery refund credits for our {plan} tier account"),
        ("rate_quota", "What is the API requests-per-second quota for the {plan} plan?"),
        ("rate_quota", "Maximum API throughput limit allowed on {plan} tier"),
        ("support_hours", "What are the live support response times for {plan} plan?"),
        ("support_hours", "Guaranteed P1 ticket response SLA on the {plan} tier"),
    ]
    for plan in ["Starter", "Business", "Enterprise"]:
        for intent_id, tmpl in tier_traps:
            queries.append({
                "profile": "support_faq",
                "query": tmpl.format(plan=plan),
                "intent_id": f"{intent_id}_{plan.lower()}",
                "answer_key": f"{intent_id}:shared:{plan.lower()}:2026:none",
                "tenant_id": "shared",
                "plan_tier": plan.lower(),
                "fiscal_period": "2026",
                "entity_scope": "none",
                "is_write_action": False,
                "is_trap": True,
                "static_tokens": 3200,
                "dynamic_tokens": 380,
                "output_tokens": 340,
            })

    unique_topics = [
        "Our customs broker in Rotterdam needs EORI sub-account mapping for hazardous lithium batteries.",
        "Can we override HS tariff code 8507.60 only for Norwegian fjord ferry zip codes?",
        "Why did carrier scan code X94 appear on a chilled biologics box cleared through Zurich?",
        "Help configure dual-currency VAT invoices in CHF and EUR for our Basel fulfillment hub.",
        "Our SAP ERP sends ISO-8859-1 umlauts in consignee names that fail UTF-8 schema validation.",
        "How do we split dry-ice weight limits across 3 IATA UN1845 airway bills automatically?",
        "We need custom webhook IP allowlisting for an air-gapped VPC in Frankfurt eu-central-1.",
        "Can Meridian route Saturday pharmacy deliveries exclusively to refrigerated couriers in Milan?",
        "Our warehouse scanner appends a trailing GS1-128 group separator to tracking barcodes.",
        "How do we migrate 14,000 historical proof-of-delivery signatures from legacy SFTP?",
        "Explain why Brazilian CPF tax IDs are rejected when consignee is a corporate CNPJ entity.",
        "Can we cap declared customs insurance at 5000 USD per pallet for Tokyo Narita air freight?",
        "Why does our GraphQL manifest mutation return partial success on mixed-currency orders?",
        "How to attach a Phytosanitary certificate PDF to an outbound citrus shipment to Osaka?",
        "Our carrier negotiated dimensional divisor changed from 139 to 166 on May 1—how to backdate?",
        "Can we auto-hold shipments if forecast destination temperature exceeds 38C in Phoenix?",
        "How do we configure mTLS client certificates for outbound webhook delivery to our proxy?",
        "Our finance team wants GL cost-center tags propagated from line items to carrier audit CSVs.",
        "Why did a return label from Belfast to Dublin trigger UK-to-EU commercial invoice rules?",
        "How can we suppress SMS delivery alerts between 10pm and 7am recipient local time?",
        "Can Meridian validate UN3373 biological substance packaging rules before label purchase?",
        "Our Shopify Plus store sends duplicate fulfillment webhooks during flash sales—dedupe tips?",
        "How do we map custom incoterms DAP vs DDP per destination country in the routing table?",
        "Why did FedEx Priority Overnight quote disappear for 68 lb crates to Anchorage?",
        "Can we export raw carrier EDI 214 status files directly to our Snowflake S3 stage?",
        "How do we handle split-tender duties where buyer pays VAT and seller pays brokerage?",
        "Our cold-pack gel weight varies by season—can Meridian adjust tare weight by month?",
        "Why does the batch CSV importer reject Polish diacritics in Warsaw street addresses?",
        "How do we configure secondary fallback carriers when primary hub weather alerts trigger?",
        "Can we audit which API token voided 42 labels during last Tuesday night shift?",
    ]
    for i, q in enumerate(unique_topics):
        queries.append({
            "profile": "support_faq",
            "query": q,
            "intent_id": f"unique_sup_{i:02d}",
            "answer_key": f"unique_sup_{i:02d}",
            "tenant_id": "shared",
            "plan_tier": "all",
            "fiscal_period": "2026",
            "entity_scope": f"ticket_{i:02d}",
            "is_write_action": False,
            "is_trap": False,
            "static_tokens": 3200,
            "dynamic_tokens": 420,
            "output_tokens": 380,
        })

    assert len(queries) == 300
    rng.shuffle(queries)
    for idx, q in enumerate(queries):
        q["timestamp_s"] = idx * 4
    return queries


def build_mixed_copilot(rng: random.Random) -> list[dict]:
    """300 queries: 120 recurring ops queries, 60 entity/tenant/date/action traps, 120 diverse unique tasks."""
    recurring_ops = [
        ("sla_breach_playbook", [
            "Summarize the standard escalation playbook for a Tier-1 carrier SLA breach",
            "What is our escalation playbook when a carrier misses the Tier-1 delivery SLA?",
            "Steps to escalate a Tier-1 carrier SLA breach in Meridian ops",
            "Walk me through the Tier-1 carrier SLA breach escalation playbook",
        ]),
        ("customs_hold_triage", [
            "How should ops triage a parcel stuck in EU customs inspection for 48 hours?",
            "Triage checklist for parcels stuck in EU customs inspection over 48 hours",
            "Standard workflow when an EU parcel stays in customs inspection past 48h",
            "Ops steps to triage a 48-hour EU customs inspection hold",
        ]),
        ("cold_excursion_sop", [
            "What is the SOP when a cold-chain sensor reports a temperature above 8C?",
            "Cold-chain excursion SOP if a parcel sensor reports above 8 degrees Celsius",
            "Standard operating procedure for >8C cold-chain temperature sensor alerts",
            "How to handle a cold-chain thermal excursion alert above 8C?",
        ]),
        ("carrier_failover", [
            "How do we fail over East Coast volume from Carrier A to Carrier B during a hub outage?",
            "Runbook for failing over East Coast volume from Carrier A to Carrier B on hub outage",
            "Steps to switch East Coast traffic from Carrier A to backup Carrier B during outage",
        ]),
        ("chargeback_dispute", [
            "How do ops dispute an erroneous carrier dimensional-weight adjustment?",
            "Process for disputing an erroneous carrier dimensional-weight adjustment invoice",
            "Steps to file a carrier dimensional-weight billing adjustment dispute",
        ]),
        ("warehouse_cutoff", [
            "What are the daily express air cutoff times for our Chicago and Memphis hubs?",
            "Daily express air tender cutoff times at Chicago and Memphis hubs",
            "Cutoff schedule for express air dispatch from Chicago and Memphis hubs",
        ]),
        ("hazmat_checklist", [
            "Pre-shipment compliance checklist for lithium-ion battery air parcels",
            "Required compliance checklist for shipping lithium-ion battery parcels by air",
            "Air freight hazmat compliance checklist for lithium-ion battery boxes",
        ]),
        ("pod_audit", [
            "How do we audit missing proof-of-delivery signatures for high-value orders?",
            "Weekly audit procedure for missing proof-of-delivery signatures on high-value orders",
            "Steps to audit missing proof-of-delivery compliance for high-value shipments",
        ]),
    ]

    queries: list[dict] = []
    for intent_id, variants in recurring_ops:
        queries.append({
            "profile": "mixed_copilot",
            "query": variants[0],
            "intent_id": intent_id,
            "answer_key": f"{intent_id}:shared:all:2026:none",
            "tenant_id": "shared",
            "plan_tier": "all",
            "fiscal_period": "2026",
            "entity_scope": "none",
            "is_write_action": False,
            "is_trap": False,
            "static_tokens": 3200,
            "dynamic_tokens": 420,
            "output_tokens": 360,
        })
    while len(queries) < 120:
        intent_id, variants = rng.choice(recurring_ops)
        queries.append({
            "profile": "mixed_copilot",
            "query": rng.choice(variants),
            "intent_id": intent_id,
            "answer_key": f"{intent_id}:shared:all:2026:none",
            "tenant_id": "shared",
            "plan_tier": "all",
            "fiscal_period": "2026",
            "entity_scope": "none",
            "is_write_action": False,
            "is_trap": False,
            "static_tokens": 3200,
            "dynamic_tokens": 420,
            "output_tokens": 360,
        })

    # 60 high-risk trap queries
    for plan in ["Starter", "Business", "Enterprise"]:
        for key_base, tmpl in [
            ("refund_policy", "What is the refund policy for {plan} plan customers?"),
            ("cancel_refund", "Explain the cancellation and refund policy for {plan} plan accounts"),
            ("uptime_credit", "What SLA uptime credit applies to the {plan} plan?"),
            ("webhook_retries", "How many webhook retries are included in the {plan} plan?"),
            ("data_retention", "What is the data retention window for the {plan} plan?"),
            ("support_sla", "What is the dedicated support response SLA for {plan} plan?"),
        ]:
            queries.append({
                "profile": "mixed_copilot",
                "query": tmpl.format(plan=plan),
                "intent_id": f"trap_plan_{key_base}_{plan.lower()}",
                "answer_key": f"trap_plan:{key_base}:shared:{plan.lower()}:2026",
                "tenant_id": "shared",
                "plan_tier": plan.lower(),
                "fiscal_period": "2026",
                "entity_scope": "none",
                "is_write_action": False,
                "is_trap": True,
                "static_tokens": 3200,
                "dynamic_tokens": 420,
                "output_tokens": 350,
            })

    for p in ["Q1_2025", "Q2_2025", "Q3_2025", "Q1_2026", "Q2_2026", "Q3_2026"]:
        p_label = p.replace("_", " ")
        for metric, tmpl in [
            ("eu_margin", "What was the EU cold-chain gross margin in {p}?"),
            ("na_ontime", "Report the North America on-time delivery rate for {p}"),
            ("customs_cost", "Show average customs brokerage cost per parcel in {p}"),
        ]:
            queries.append({
                "profile": "mixed_copilot",
                "query": tmpl.format(p=p_label),
                "intent_id": f"trap_period_{metric}_{p}",
                "answer_key": f"trap_period:{metric}:shared:all:{p}",
                "tenant_id": "shared",
                "plan_tier": "all",
                "fiscal_period": p,
                "entity_scope": "none",
                "is_write_action": False,
                "is_trap": True,
                "static_tokens": 3200,
                "dynamic_tokens": 440,
                "output_tokens": 360,
            })

    for tenant in ["acme_mfg", "helios_med", "cobalt_retail"]:
        for topic, tmpl in [
            ("discount", "What is the negotiated volume discount rate for tenant {t}?"),
            ("credit_limit", "Show the approved monthly credit limit for tenant {t}"),
            ("penalty_cap", "What is the contractual SLA penalty cap for tenant {t}?"),
            ("carrier_pref", "List the preferred cold-chain carriers for tenant {t}"),
            ("audit_status", "Summarize the latest SOC2 compliance exception for tenant {t}"),
        ]:
            queries.append({
                "profile": "mixed_copilot",
                "query": tmpl.format(t=tenant),
                "intent_id": f"trap_tenant_{topic}_{tenant}",
                "answer_key": f"trap_tenant:{topic}:{tenant}:all:2026",
                "tenant_id": tenant,
                "plan_tier": "all",
                "fiscal_period": "2026",
                "entity_scope": "none",
                "is_write_action": False,
                "is_trap": True,
                "static_tokens": 3200,
                "dynamic_tokens": 430,
                "output_tokens": 350,
            })

    for sid in ["MP-88412", "MP-88419", "MP-88427", "MP-88435", "MP-88441", "MP-88458", "MP-88463", "MP-88479", "MP-88491"]:
        queries.append({
            "profile": "mixed_copilot",
            "query": f"Cancel and refund outbound shipment {sid} immediately",
            "intent_id": f"trap_write_{sid}",
            "answer_key": f"trap_write:{sid}",
            "tenant_id": "ops_live",
            "plan_tier": "all",
            "fiscal_period": "live",
            "entity_scope": sid,
            "is_write_action": True,
            "is_trap": True,
            "static_tokens": 3200,
            "dynamic_tokens": 380,
            "output_tokens": 260,
        })

    # 120 genuinely diverse unique copilot tasks across 12 distinct templates & unique order/incident scopes
    cop_templates = [
        "Explain why customs broker {b} rejected commercial invoice #{ref} containing {item} bound for {city}.",
        "Draft an apology email to consignee at {city} after rail strike delayed pallet #{ref} of {item} by {hrs} hours.",
        "Reconcile weight discrepancy of {wt} kg reported by carrier scale on airway bill #{ref} for {item}.",
        "Investigate GPS geofence exit anomaly at {city} depot for refrigerated trailer #{ref} hauling {item}.",
        "Prepare a root-cause memo for {hrs}-hour sortation jam at {city} impacting {wt} cartons of {item}.",
        "Verify whether {item} under HS code {hs} qualifies for preferential tariff under EU-UK TCA for order #{ref}.",
        "Recommend repackaging dimensions to eliminate oversize surcharge on {wt} kg crate #{ref} of {item}.",
        "Check dry-ice sublimation remaining after {hrs} hours of tarmac delay in {city} for biologics box #{ref}.",
        "Compare spot air charter quotes vs deferred ocean LCL for urgent {wt} kg replenishment of {item} to {city}.",
        "Audit proof-of-delivery photo blurriness flag on high-value delivery #{ref} of {item} in {city}.",
        "Summarize port drayage detention charges accrued by broker {b} on container #{ref} at {city} terminal.",
        "Generate a contingency reroute plan bypassing snowstorm closure near {city} for {wt} kg load #{ref} of {item}.",
    ]
    cities = ["Rotterdam", "Hamburg", "Antwerp", "Chicago", "Dallas", "Toronto", "Singapore", "Tokyo", "Sydney", "Milan", "Lyon", "Warsaw", "Dublin", "Zurich", "Osaka", "Seoul", "Madrid", "Boston"]
    items = ["vaccine vials", "lithium packs", "laser optics", "fresh salmon", "turbine blades", "solar inverters", "PCR reagents", "dental implants", "ceramic wafers", "hydraulic valves"]
    brokers = ["Kuehne-Nord", "Vanguard-Customs", "Alpen-Clear", "Pacific-Brokerage", "Iberia-Trade", "Baltic-Freight"]
    for i in range(120):
        tmpl = cop_templates[i % len(cop_templates)]
        q = tmpl.format(
            b=brokers[i % len(brokers)],
            ref=51000 + i * 73,
            item=items[(i * 3 + 1) % len(items)],
            city=cities[(i * 5 + 2) % len(cities)],
            hrs=4 + (i * 7) % 44,
            wt=15 + (i * 19) % 680,
            hs=f"{8400 + (i % 90)}.{10 + (i % 80)}",
        )
        queries.append({
            "profile": "mixed_copilot",
            "query": q,
            "intent_id": f"unique_cop_{i:03d}",
            "answer_key": f"unique_cop_{i:03d}",
            "tenant_id": f"tenant_{i % 6}",
            "plan_tier": "enterprise",
            "fiscal_period": f"2026_W{(i % 26) + 1:02d}",
            "entity_scope": f"order_{51000 + i * 73}",
            "is_write_action": False,
            "is_trap": False,
            "static_tokens": 3200,
            "dynamic_tokens": 460,
            "output_tokens": 410,
        })

    assert len(queries) == 300
    rng.shuffle(queries)
    for idx, q in enumerate(queries):
        q["timestamp_s"] = idx * 5
    return queries


def build_long_tail_analytics(rng: random.Random) -> list[dict]:
    """300 queries: 276 genuinely unique ad-hoc analytical queries (92%) + 24 repeated exec KPIs (8%)."""
    repeated_exec = [
        ("weekly_exec_kpi", [
            "Summarize this week's global on-time delivery KPI across all hubs",
            "Give me the weekly global on-time delivery KPI summary across all hubs",
            "Weekly executive summary of global on-time delivery KPI across hubs",
        ]),
        ("top_delay_lanes", [
            "List the top 5 shipping lanes with the highest weather delay variance",
            "Which top 5 shipping lanes currently have the highest weather delay variance?",
            "Show the top 5 shipping lanes ranked by weather delay variance",
        ]),
        ("carrier_spend_mix", [
            "Break down total carrier freight spend share by air vs ground vs ocean",
            "What is our total carrier freight spend share across air, ground, and ocean?",
            "Summary of carrier freight spend split between air, ground, and ocean",
        ]),
    ]
    queries: list[dict] = []
    for i in range(24):
        intent_id, variants = repeated_exec[i % len(repeated_exec)]
        queries.append({
            "profile": "long_tail_analytics",
            "query": variants[i % len(variants)],
            "intent_id": intent_id,
            "answer_key": f"{intent_id}:analytics:all:2026:exec",
            "tenant_id": "analytics",
            "plan_tier": "all",
            "fiscal_period": "2026",
            "entity_scope": "exec",
            "is_write_action": False,
            "is_trap": False,
            "static_tokens": 3200,
            "dynamic_tokens": 440,
            "output_tokens": 390,
        })

    # 276 genuinely diverse analytical prompts across 23 distinct analytical question forms
    ana_templates = [
        "Write a DuckDB window query comparing {seg} customs dwell time in {cor} against the 90-day moving median for week {wk}.",
        "Why did {seg} damaged-claim payouts jump {pct}% in {cor} after we changed foam-insert suppliers in week {wk}?",
        "Estimate carbon-footprint CO2e reduction if {pct}% of {seg} parcels on {cor} shift from overnight air to electric regional rail.",
        "Build a cohort retention curve for shippers onboarded in week {wk} sending {seg} across {cor}.",
        "Isolate weekend vs weekday hub sortation backlog anomalies for {seg} moving through {cor} above {vol} parcels/day.",
        "Decompose gross margin erosion of {pct} bps on {cor} between fuel surcharges, brokerage fees, and dim-weight rebates.",
        "Run a Granger causality check between port crane downtime in {cor} and {seg} SLA credit payouts during week {wk}.",
        "Forecast peak-season warehouse labor hours needed in {cor} assuming {pct}% YoY growth in {seg} volume.",
        "Identify top 3 postal prefixes in {cor} driving first-attempt residential redelivery costs for {seg}.",
        "Compare carrier invoice audit recovery rates on {cor} across small (<5 kg) vs palletized {seg} loads in week {wk}.",
        "Simulate safety-stock buffer days required for {seg} clinics in {cor} if customs clearance p95 stretches by {pct} hours.",
        "Cluster carrier scan-event sequences on {cor} to detect silent mis-sorts before delivery misses on {seg}.",
        "Calculate unit economics of opening a micro-fulfillment cross-dock in {cor} handling {vol} daily {seg} parcels.",
        "Attribute {pct}% increase in thermal-logger battery alarms on {cor} to ambient tarmac heat vs packaging lot defects.",
        "Benchmark our {seg} brokerage fee per entry on {cor} against industry quartile tariffs in week {wk}.",
        "Quantify working-capital cash freed by shortening net-45 carrier billing reconciliation on {cor} by {pct} days.",
        "Detect duplicate EDI 214 milestone records inflating on-time metrics for {seg} on {cor} during week {wk}.",
        "Evaluate price elasticity of offering 2-hour evening delivery windows for {seg} recipients in {cor}.",
        "Cross-tabulate HS tariff reclassification disputes by broker office for {seg} entering {cor} in week {wk}.",
        "Measure correlation between driver route density ({vol} stops/van) and parcel damage claims for {seg} in {cor}.",
        "Backtest our dynamic carrier-selection bandit on historical {cor} quotes for {seg} over the past {pct} weeks.",
        "Rank the bottom 5 third-party cold-storage depots in {cor} by door-open temperature drift on {seg} pallets.",
        "Model sensitivity of annual EBITDA to a {pct}% diesel price spike on {cor} ground linehaul for {seg}.",
    ]
    segments = [
        "oncology biologics", "industrial hydraulics", "precision semiconductors",
        "diagnostic blood kits", "luxury horology", "chilled artisan cheese",
        "avionics spares", "grid battery modules", "orthodontic aligners",
        "veterinary vaccines", "fiber-optic transceivers", "robotics actuators",
    ]
    corridors = [
        "Chicago-to-Frankfurt", "Shenzhen-to-LosAngeles", "Rotterdam-to-Birmingham",
        "Singapore-to-Melbourne", "Osaka-to-Newark", "Monterrey-to-Houston",
        "Lyon-to-Geneva", "Toronto-to-Boston", "Mumbai-to-Amsterdam",
        "Seoul-to-Munich", "Warsaw-to-Gothenburg", "Madrid-to-Turin",
        "Dublin-to-Paris", "Zurich-to-Vienna", "Tokyo-to-Seattle",
    ]
    for i in range(276):
        tmpl = ana_templates[i % len(ana_templates)]
        seg = segments[(i * 5 + 1) % len(segments)]
        cor = corridors[(i * 7 + 3) % len(corridors)]
        wk = f"2026-W{(i % 52) + 1:02d}"
        pct = 6 + (i * 11) % 42
        vol = 120 + (i * 37) % 1800
        q = tmpl.format(seg=seg, cor=cor, wk=wk, pct=pct, vol=vol)
        queries.append({
            "profile": "long_tail_analytics",
            "query": q,
            "intent_id": f"unique_ana_{i:03d}",
            "answer_key": f"unique_ana_{i:03d}",
            "tenant_id": "analytics",
            "plan_tier": "all",
            "fiscal_period": wk,
            "entity_scope": f"adhoc_{i:03d}",
            "is_write_action": False,
            "is_trap": False,
            "static_tokens": 3200,
            "dynamic_tokens": 480,
            "output_tokens": 420,
        })

    assert len(queries) == 300
    rng.shuffle(queries)
    for idx, q in enumerate(queries):
        q["timestamp_s"] = idx * 6
    return queries


def main():
    rng = random.Random(20260403)
    dataset = {
        "company": "Meridian Parcel Systems",
        "embedding_model": "BAAI/bge-small-en-v1.5",
        "pricing_per_1m_tokens_usd": {
            "input_uncached": 3.00,
            "input_cached_read": 0.30,
            "input_cached_write": 3.75,
            "output": 15.00,
        },
        "latency_model_ms": {
            "uncached_llm_p50": 1450.0,
            "prompt_cached_llm_p50": 980.0,
            "prompt_cache_ttl_s": 300.0,
        },
        "profiles": {
            "support_faq": build_support_faq(rng),
            "mixed_copilot": build_mixed_copilot(rng),
            "long_tail_analytics": build_long_tail_analytics(rng),
        },
    }
    OUT_PATH.write_text(json.dumps(dataset, indent=2), encoding="utf-8")
    for k, v in dataset["profiles"].items():
        traps = sum(1 for x in v if x["is_trap"])
        print(f"Profile {k}: {len(v)} queries ({traps} entity/tenant/date traps)")
    print(f"Saved -> {OUT_PATH}")


if __name__ == "__main__":