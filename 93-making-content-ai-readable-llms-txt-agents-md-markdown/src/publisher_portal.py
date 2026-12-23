"""QuillGrid Cloud 25-Page Technical Docs Portal + AI-Readable Publisher Toolkit.

Generates and serves:
  - 25 realistic technical documentation pages in HTML (with realistic SaaS docs chrome)
  - 25 clean Markdown (.md) endpoints with HTTP Link rel="alternate" type="text/markdown"
  - /llms.txt (v2 curated index with link relations)
  - /llms-full.txt (compiled full Markdown bundle)
  - /AGENTS.md (concise, vendor-neutral repository instructions for coding agents)
"""
from __future__ import annotations

import json
import html
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


@dataclass
class DocPage:
    slug: str
    category: str
    title: str
    summary: str
    endpoint: str
    method: str
    default_value: str
    header_or_flag: str
    code_lang: str
    code_snippet: str
    params: List[Dict[str, str]]
    edge_case_note: str
    updated_at: str = "2026-12-18"

    @property
    def html_path(self) -> str:
        return f"/docs/{self.slug}"

    @property
    def md_path(self) -> str:
        return f"/docs/{self.slug}.md"


def build_docs_catalog() -> List[DocPage]:
    """Return 25 canonical QuillGrid Cloud developer documentation pages."""
    return [
        # --- Category 1: Core Webhooks & Delivery ---
        DocPage(
            slug="webhooks-overview",
            category="Core Webhooks & Delivery",
            title="Webhooks Delivery Overview",
            summary="Register HTTPS endpoints, configure delivery timeouts, and inspect live webhook delivery states.",
            endpoint="/v2/webhooks/endpoints",
            method="POST",
            default_value="timeout_ms=8000",
            header_or_flag="X-QuillGrid-Event-Id",
            code_lang="python",
            code_snippet='''import quillgrid

client = quillgrid.Client(api_key="qg_live_example_key")
ep = client.webhooks.create_endpoint(
    url="https://api.example.org/hooks/orders",
    events=["order.created", "order.refunded"],
    timeout_ms=8000,
)
print(ep.id, ep.status)''',
            params=[
                {"name": "url", "type": "string", "default": "required", "desc": "Public HTTPS destination URL (TLS 1.2+ required)."},
                {"name": "events", "type": "string[]", "default": "required", "desc": "Subscribed event types (max 40 per endpoint)."},
                {"name": "timeout_ms", "type": "integer", "default": "8000", "desc": "Per-attempt HTTP response timeout in milliseconds (1000-15000)."},
                {"name": "max_inflight", "type": "integer", "default": "64", "desc": "Concurrent outbound deliveries allowed per endpoint."},
            ],
            edge_case_note="QuillGrid treats any 2xx status within timeout_ms as acknowledged; 3xx redirects are not followed for security.",
        ),
        DocPage(
            slug="webhook-signing-hmac",
            category="Core Webhooks & Delivery",
            title="HMAC-SHA256 Webhook Signature Verification",
            summary="Verify X-QuillGrid-Signature headers using constant-time HMAC-SHA256 and a 300-second replay window.",
            endpoint="/v2/webhooks/secrets/rotate",
            method="POST",
            default_value="tolerance_sec=300",
            header_or_flag="X-QuillGrid-Signature",
            code_lang="python",
            code_snippet='''import hmac, hashlib, time

def verify_signature(raw_body: bytes, header: str, secret: str, tolerance_sec: int = 300) -> bool:
    parts = dict(kv.split("=", 1) for kv in header.split(","))
    ts = int(parts["t"])
    if abs(int(time.time()) - ts) > tolerance_sec:
        return False
    signed = f"{ts}.".encode() + raw_body
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts["v1"])''',
            params=[
                {"name": "X-QuillGrid-Signature", "type": "header", "default": "required", "desc": "Format t=<unix_sec>,v1=<hex_hmac_sha256>."},
                {"name": "tolerance_sec", "type": "integer", "default": "300", "desc": "Maximum clock skew allowed before rejecting replays."},
                {"name": "grace_period_hours", "type": "integer", "default": "24", "desc": "Overlap window where both old and rotated secrets remain valid."},
            ],
            edge_case_note="Always hash the raw request bytes before JSON parsing; re-serializing JSON alters whitespace and breaks v1 signatures.",
        ),
        DocPage(
            slug="retry-backoff-policy",
            category="Core Webhooks & Delivery",
            title="Exponential Retry & Backoff Policy",
            summary="Configure automatic exponential backoff with full jitter up to 12 attempts over 48 hours.",
            endpoint="/v2/webhooks/retry-policies",
            method="PUT",
            default_value="max_attempts=12",
            header_or_flag="Retry-After",
            code_lang="json",
            code_snippet='''{
  "policy_name": "critical-payments",
  "max_attempts": 12,
  "initial_delay_sec": 5,
  "max_delay_sec": 14400,
  "jitter_mode": "full",
  "respect_retry_after_header": true
}''',
            params=[
                {"name": "max_attempts", "type": "integer", "default": "12", "desc": "Total delivery attempts before moving the event to DLQ."},
                {"name": "initial_delay_sec", "type": "integer", "default": "5", "desc": "Base delay after first 5xx or 429 failure."},
                {"name": "max_delay_sec", "type": "integer", "default": "14400", "desc": "Cap on backoff interval (4 hours default)."},
                {"name": "jitter_mode", "type": "enum", "default": "full", "desc": "One of none, equal, or full to prevent thundering herds."},
            ],
            edge_case_note="HTTP 400, 401, 403, and 404 are terminal client errors and are never retried; 408, 429, and 5xx trigger backoff.",
        ),
        DocPage(
            slug="dead-letter-queues",
            category="Core Webhooks & Delivery",
            title="Dead-Letter Queues & Bulk Replay",
            summary="Inspect exhausted webhook deliveries retained for 14 days and replay filtered batches safely.",
            endpoint="/v2/dlq/replay",
            method="POST",
            default_value="retention_days=14",
            header_or_flag="X-QuillGrid-Replay",
            code_lang="bash",
            code_snippet='''curl -X POST https://api.quillgrid.dev/v2/dlq/replay \
  -H "Authorization: Bearer $QG_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"endpoint_id":"ep_01J9","since":"2026-12-17T00:00:00Z","rate_per_sec":50}' ''',
            params=[
                {"name": "endpoint_id", "type": "string", "default": "required", "desc": "Target endpoint whose dead-lettered events will be replayed."},
                {"name": "retention_days", "type": "integer", "default": "14", "desc": "DLQ payload retention window before automatic purge (max 30)."},
                {"name": "rate_per_sec", "type": "integer", "default": "50", "desc": "Pacing throttle during replay so downstream services stay healthy."},
            ],
            edge_case_note="Replayed deliveries include X-QuillGrid-Replay: true and preserve the original X-QuillGrid-Event-Id.",
        ),
        DocPage(
            slug="idempotency-keys",
            category="Core Webhooks & Delivery",
            title="Idempotency Keys for Event Ingestion",
            summary="Prevent duplicate event publication across network retries using 24-hour Idempotency-Key locks.",
            endpoint="/v2/events/publish",
            method="POST",
            default_value="lock_ttl_hours=24",
            header_or_flag="Idempotency-Key",
            code_lang="python",
            code_snippet='''resp = client.events.publish(
    topic="billing.invoice.paid",
    payload={"invoice_id": "inv_8841", "amount_cents": 4900},
    idempotency_key="inv_8841_paid_v1",
)
assert resp.deduplicated in (True, False)''',
            params=[
                {"name": "Idempotency-Key", "type": "header", "default": "optional", "desc": "Client-generated UUID or deterministic key (max 128 chars)."},
                {"name": "lock_ttl_hours", "type": "integer", "default": "24", "desc": "Duration the response fingerprint is cached for exact replay."},
                {"name": "strict_payload_match", "type": "boolean", "default": "true", "desc": "Returns HTTP 409 Conflict if the same key is reused with a different body."},
            ],
            edge_case_note="Reusing an Idempotency-Key with a modified JSON payload returns HTTP 409 idempotency_payload_mismatch.",
        ),

        # --- Category 2: Event Routing & Filters ---
        DocPage(
            slug="routing-rules-syntax",
            category="Event Routing & Filters",
            title="Declarative Event Routing Rules",
            summary="Route events to multiple destinations using deterministic prefix, numeric, and array-contains predicates.",
            endpoint="/v2/routes",
            method="POST",
            default_value="max_rules_per_topic=100",
            header_or_flag="X-QuillGrid-Route-Id",
            code_lang="json",
            code_snippet='''{
  "route_name": "high-value-eu-orders",
  "topic": "orders.*",
  "where": {
    "region": {"eq": "eu-central"},
    "total_usd": {"gte": 500},
    "tags": {"contains": "priority"}
  },
  "destination_id": "dest_eu_erp"
}''',
            params=[
                {"name": "topic", "type": "string", "default": "required", "desc": "Dot-delimited topic pattern supporting single (*) and multi-level (**) wildcards."},
                {"name": "where", "type": "object", "default": "{}", "desc": "Predicate tree supporting eq, neq, gt, gte, lt, lte, prefix, and contains."},
                {"name": "priority", "type": "integer", "default": "100", "desc": "Evaluation order (lower runs first when stop_on_match is true)."},
            ],
            edge_case_note="Regex predicates are intentionally disallowed in edge routes to guarantee O(n) linear evaluation latency.",
        ),
        DocPage(
            slug="jsonpath-transforms",
            category="Event Routing & Filters",
            title="In-Flight JSONPath Payload Transforms",
            summary="Project, rename, or redact fields before outbound delivery without deploying middleware lambdas.",
            endpoint="/v2/routes/{id}/transform",
            method="PUT",
            default_value="max_payload_kb=256",
            header_or_flag="X-QuillGrid-Transform-Version",
            code_lang="json",
            code_snippet='''{
  "mode": "project",
  "fields": {
    "order_id": "$.data.id",
    "customer_tier": "$.data.account.tier",
    "amount_cents": "$.data.total_cents"
  },
  "redact": ["$.data.customer.email", "$.data.payment.card_last4"]
}''',
            params=[
                {"name": "mode", "type": "enum", "default": "project", "desc": "Either project (allowlist output fields) or patch (mutate in place)."},
                {"name": "redact", "type": "string[]", "default": "[]", "desc": "JSONPath expressions replaced with [REDACTED] before dispatch."},
                {"name": "max_payload_kb", "type": "integer", "default": "256", "desc": "Maximum transformed payload size allowed by edge workers."},
            ],
            edge_case_note="Transforms run before HMAC signing, so downstream receivers verify the signature of the transformed body.",
        ),
        DocPage(
            slug="schema-validation",
            category="Event Routing & Filters",
            title="JSON Schema Contract Enforcement",
            summary="Enforce Draft 2020-12 JSON Schema contracts at publish time with strict or warn-only modes.",
            endpoint="/v2/schemas/{topic}",
            method="PUT",
            default_value="enforcement=strict",
            header_or_flag="X-QuillGrid-Schema-Version",
            code_lang="python",
            code_snippet='''client.schemas.register(
    topic="orders.created",
    version="2.1.0",
    enforcement="strict",
    json_schema={
        "type": "object",
        "required": ["order_id", "currency", "amount_cents"],
        "properties": {"amount_cents": {"type": "integer", "minimum": 1}},
    },
)''',
            params=[
                {"name": "enforcement", "type": "enum", "default": "strict", "desc": "strict rejects invalid events with HTTP 422; warn logs violations and delivers."},
                {"name": "compatibility", "type": "enum", "default": "backward", "desc": "Schema evolution rule: backward, forward, full, or none."},
                {"name": "draft", "type": "string", "default": "2020-12", "desc": "JSON Schema specification draft supported by the validator."},
            ],
            edge_case_note="In strict mode, invalid events return HTTP 422 with a structured list of JSON Pointer error paths.",
        ),
        DocPage(
            slug="fanout-destinations",
            category="Event Routing & Filters",
            title="Multi-Destination Fanout & Ordering",
            summary="Fan out a single topic to HTTPS webhooks, S3/R2 object sinks, and Kafka bridges with partition keys.",
            endpoint="/v2/destinations",
            method="POST",
            default_value="max_fanout=16",
            header_or_flag="X-QuillGrid-Partition-Key",
            code_lang="typescript",
            code_snippet='''import { QuillGrid } from "@quillgrid/sdk";

const qg = new QuillGrid({ apiKey: process.env.QG_API_KEY! });
await qg.destinations.create({
  name: "warehouse-s3-sink",
  type: "s3_parquet",
  bucket: "analytics-events-prod",
  flushIntervalSec: 60,
  partitionKey: "customer_id",
});''',
            params=[
                {"name": "type", "type": "enum", "default": "https", "desc": "Destination adapter: https, s3_parquet, kafka_bridge, or pubsub."},
                {"name": "max_fanout", "type": "integer", "default": "16", "desc": "Maximum independent destinations attached to a single topic."},
                {"name": "partitionKey", "type": "string", "default": "none", "desc": "Optional FIFO ordering key preserved per destination."},
            ],
            edge_case_note="Each fanout destination maintains its own independent retry queue and DLQ so one slow consumer never blocks others.",
        ),
        DocPage(
            slug="circuit-breakers",
            category="Event Routing & Filters",
            title="Automatic Endpoint Circuit Breakers",
            summary="Trip unhealthy webhook endpoints automatically after sustained failure rates and probe recovery safely.",
            endpoint="/v2/webhooks/endpoints/{id}/circuit",
            method="PATCH",
            default_value="failure_threshold_pct=60",
            header_or_flag="X-QuillGrid-Circuit-State",
            code_lang="json",
            code_snippet='''{
  "failure_threshold_pct": 60,
  "min_sample_size": 25,
  "open_cooldown_sec": 180,
  "half_open_probe_count": 3
}''',
            params=[
                {"name": "failure_threshold_pct", "type": "integer", "default": "60", "desc": "5xx/timeout percentage over a 60s rolling window that trips the breaker."},
                {"name": "min_sample_size", "type": "integer", "default": "25", "desc": "Minimum deliveries in the window before tripping."},
                {"name": "open_cooldown_sec", "type": "integer", "default": "180", "desc": "Seconds the breaker stays open before sending half-open probes."},
            ],
            edge_case_note="While open, incoming events are buffered in the endpoint's durable queue rather than dropped.",
        ),

        # --- Category 3: Edge Rate Limiting & Quotas ---
        DocPage(
            slug="rate-limit-tiers",
            category="Edge Rate Limiting & Quotas",
            title="API Rate-Limit Tiers & Quotas",
            summary="Understand per-workspace RPS limits across Free, Growth, and Enterprise tiers with standard headers.",
            endpoint="/v2/quotas/status",
            method="GET",
            default_value="growth_rps=250",
            header_or_flag="RateLimit-Remaining",
            code_lang="bash",
            code_snippet='''curl -i https://api.quillgrid.dev/v2/quotas/status \
  -H "Authorization: Bearer $QG_TOKEN"
# RateLimit-Limit: 250
# RateLimit-Remaining: 241
# RateLimit-Reset: 1''',
            params=[
                {"name": "free_rps", "type": "integer", "default": "25", "desc": "Sustained requests per second on Free tier."},
                {"name": "growth_rps", "type": "integer", "default": "250", "desc": "Sustained requests per second on Growth tier."},
                {"name": "enterprise_rps", "type": "integer", "default": "2500", "desc": "Default sustained RPS on Enterprise (scalable via support)."},
            ],
            edge_case_note="QuillGrid emits IETF draft RateLimit-Limit, RateLimit-Remaining, and RateLimit-Reset headers on every response.",
        ),
        DocPage(
            slug="token-bucket-algorithm",
            category="Edge Rate Limiting & Quotas",
            title="Distributed Edge Token Bucket Limiter",
            summary="Configure custom per-tenant token buckets enforced in under 2 ms at QuillGrid edge PoPs.",
            endpoint="/v2/ratelimits/buckets",
            method="POST",
            default_value="refill_rate_per_sec=100",
            header_or_flag="X-QuillGrid-Bucket-Key",
            code_lang="python",
            code_snippet='''bucket = client.ratelimits.create_bucket(
    name="public-search-api",
    key_expr="header:X-Tenant-Id",
    capacity=300,
    refill_rate_per_sec=100,
    sync_mode="crdt_delta",
)''',
            params=[
                {"name": "capacity", "type": "integer", "default": "300", "desc": "Maximum burst tokens held in the bucket."},
                {"name": "refill_rate_per_sec", "type": "integer", "default": "100", "desc": "Sustained token refill rate per second."},
                {"name": "sync_mode", "type": "enum", "default": "crdt_delta", "desc": "crdt_delta (sub-2ms eventual) or strong_quorum (regional consensus)."},
            ],
            edge_case_note="crdt_delta keeps p99 overhead under 1.8 ms globally with <2% burst drift across regions.",
        ),
        DocPage(
            slug="burst-quotas",
            category="Edge Rate Limiting & Quotas",
            title="Burst Credits & Soft-Limit Warnings",
            summary="Absorb sudden 3x traffic spikes using accrued burst credits before triggering HTTP 429 responses.",
            endpoint="/v2/quotas/burst",
            method="PATCH",
            default_value="burst_multiplier=3.0",
            header_or_flag="X-QuillGrid-Burst-Active",
            code_lang="json",
            code_snippet='''{
  "burst_multiplier": 3.0,
  "max_burst_duration_sec": 30,
  "soft_warning_pct": 80,
  "alert_webhook_topic": "quota.soft_limit_reached"
}''',
            params=[
                {"name": "burst_multiplier", "type": "number", "default": "3.0", "desc": "Peak multiple over baseline RPS permitted while credits remain."},
                {"name": "max_burst_duration_sec", "type": "integer", "default": "30", "desc": "Maximum continuous burst window at peak multiplier."},
                {"name": "soft_warning_pct", "type": "integer", "default": "80", "desc": "Threshold that emits a quota.soft_limit_reached system event."},
            ],
            edge_case_note="Burst credits regenerate linearly during off-peak seconds when traffic stays below 50% of baseline RPS.",
        ),
        DocPage(
            slug="ip-allowlisting",
            category="Edge Rate Limiting & Quotas",
            title="Static Egress IPs & CIDR Allowlisting",
            summary="Lock down inbound webhook firewalls using QuillGrid's deterministic egress CIDR blocks.",
            endpoint="/v2/network/egress-ips",
            method="GET",
            default_value="ipv6_enabled=true",
            header_or_flag="X-QuillGrid-Region",
            code_lang="bash",
            code_snippet='''curl -s https://api.quillgrid.dev/v2/network/egress-ips | jq '.cidrs'
# ["198.51.100.0/28", "203.0.113.16/28", "2001:db8:qg::/48"]''',
            params=[
                {"name": "region", "type": "string", "default": "all", "desc": "Filter CIDRs by region: us-east, eu-central, or ap-south."},
                {"name": "ipv6_enabled", "type": "boolean", "default": "true", "desc": "Include IPv6 egress prefixes alongside IPv4 blocks."},
                {"name": "change_notice_days", "type": "integer", "default": "30", "desc": "Advance notice window before any egress CIDR rotation."},
            ],
            edge_case_note="Use both CIDR allowlisting and HMAC-SHA256 verification for defense in depth.",
        ),
        DocPage(
            slug="custom-throttle-headers",
            category="Edge Rate Limiting & Quotas",
            title="Custom 429 Responses & Throttle Headers",
            summary="Customize HTTP 429 JSON error bodies and Retry-After hints for downstream API consumers.",
            endpoint="/v2/ratelimits/responses",
            method="PUT",
            default_value="status_code=429",
            header_or_flag="Retry-After",
            code_lang="json",
            code_snippet='''{
  "status_code": 429,
  "include_retry_after": true,
  "body_template": {
    "error": "rate_limit_exceeded",
    "retry_after_sec": "{{retry_after}}",
    "docs_url": "https://quillgrid.dev/docs/rate-limit-tiers.md"
  }
}''',
            params=[
                {"name": "status_code", "type": "integer", "default": "429", "desc": "HTTP status returned on throttle (429 recommended; 503 optional)."},
                {"name": "include_retry_after", "type": "boolean", "default": "true", "desc": "Attach integer Retry-After seconds header."},
                {"name": "body_template", "type": "object", "default": "standard", "desc": "JSON body returned to throttled callers (max 4 KB)."},
            ],
            edge_case_note="Returning a direct .md docs_url inside 429 payloads lets autonomous API agents self-correct backoff logic.",
        ),

        # --- Category 4: SDKs & CLI ---
        DocPage(
            slug="python-sdk-quickstart",
            category="SDKs & CLI",
            title="Python SDK Quickstart (v3.4)",
            summary="Install quillgrid>=3.4 on Python 3.10+, publish events with async httpx, and verify webhooks.",
            endpoint="/v2/events/publish",
            method="POST",
            default_value="max_retries=3",
            header_or_flag="QG_API_KEY",
            code_lang="python",
            code_snippet='''# pip install "quillgrid>=3.4,<4.0"
import asyncio
from quillgrid import AsyncClient

async def main():
    async with AsyncClient(max_retries=3, timeout=10.0) as qg:
        res = await qg.events.publish("users.signup", {"user_id": "u_42"})
        print(res.event_id)

asyncio.run(main())''',
            params=[
                {"name": "api_key", "type": "string", "default": "env:QG_API_KEY", "desc": "API key; defaults to QG_API_KEY environment variable."},
                {"name": "max_retries", "type": "integer", "default": "3", "desc": "Automatic client-side retries on connection resets and 5xx."},
                {"name": "timeout", "type": "float", "default": "10.0", "desc": "Per-request HTTP timeout in seconds."},
            ],
            edge_case_note="Always reuse a single AsyncClient instance across requests so HTTP/2 connection pooling stays warm.",
        ),
        DocPage(
            slug="typescript-sdk-quickstart",
            category="SDKs & CLI",
            title="TypeScript SDK Quickstart (Node 20+ & Edge)",
            summary="Zero-dependency TypeScript SDK compatible with Node 20+, Deno, Bun, and Cloudflare Workers.",
            endpoint="/v2/events/publish",
            method="POST",
            default_value="fetch=globalThis.fetch",
            header_or_flag="QG_API_KEY",
            code_lang="typescript",
            code_snippet='''// npm install @quillgrid/sdk@3.4
import { QuillGrid } from "@quillgrid/sdk";

const qg = new QuillGrid({ apiKey: process.env.QG_API_KEY! });
const evt = await qg.events.publish({
  topic: "orders.shipped",
  payload: { orderId: "ord_901", carrier: "fastpost" },
});
console.log(evt.eventId);''',
            params=[
                {"name": "apiKey", "type": "string", "default": "required", "desc": "Workspace API key (never embed live keys in browser bundles)."},
                {"name": "baseUrl", "type": "string", "default": "https://api.quillgrid.dev", "desc": "Override for regional endpoints or local mock servers."},
                {"name": "timeoutMs", "type": "integer", "default": "10000", "desc": "AbortController timeout per HTTP call."},
            ],
            edge_case_note="The TypeScript SDK uses Web Crypto SubtleCrypto for HMAC verification so it runs unchanged on Edge runtimes.",
        ),
        DocPage(
            slug="go-sdk-quickstart",
            category="SDKs & CLI",
            title="Go SDK Quickstart (go 1.22+)",
            summary="Context-aware Go client with typed webhook structs and zero external dependencies.",
            endpoint="/v2/events/publish",
            method="POST",
            default_value="Timeout=10s",
            header_or_flag="QG_API_KEY",
            code_lang="go",
            code_snippet='''// go get github.com/quillgrid/quillgrid-go/v3
client := quillgrid.NewClient(os.Getenv("QG_API_KEY"))
res, err := client.Events.Publish(ctx, quillgrid.PublishInput{
    Topic:   "billing.refund.issued",
    Payload: map[string]any{"refund_id": "rf_77"},
})''',
            params=[
                {"name": "ctx", "type": "context.Context", "default": "required", "desc": "Propagates deadlines and cancellation to outbound HTTP calls."},
                {"name": "HTTPClient", "type": "option", "default": "http.DefaultClient", "desc": "Custom *http.Client for mTLS or proxy transport."},
                {"name": "MaxRetries", "type": "int", "default": "3", "desc": "Automatic retries with jitter on transient errors."},
            ],
            edge_case_note="The Go SDK automatically attaches an Idempotency-Key UUID on every Publish call unless explicitly disabled.",
        ),
        DocPage(
            slug="cli-local-tunnel",
            category="SDKs & CLI",
            title="CLI Local Webhook Tunnel (qg listen)",
            summary="Forward live or replayed webhooks to localhost with automatic signature forwarding.",
            endpoint="/v2/tunnels/connect",
            method="POST",
            default_value="local_port=3000",
            header_or_flag="--forward-to",
            code_lang="bash",
            code_snippet='''qg login
qg listen --forward-to http://localhost:3000/webhooks --events "order.*"
# Tunnel ready: https://tun-8a2f.quillgrid.dev -> http://localhost:3000/webhooks
# Local signing secret: whsec_local_99381a''',
            params=[
                {"name": "--forward-to", "type": "string", "default": "http://localhost:3000", "desc": "Local HTTP URL receiving tunneled webhook POSTs."},
                {"name": "--events", "type": "string", "default": "*", "desc": "Comma-separated topic filters for the tunnel session."},
                {"name": "--print-json", "type": "boolean", "default": "false", "desc": "Emit structured NDJSON logs for scripting or CI tests."},
            ],
            edge_case_note="Local tunnel URLs expire automatically after 4 hours of inactivity and never expose production secrets.",
        ),
        DocPage(
            slug="openapi-spec-reference",
            category="SDKs & CLI",
            title="OpenAPI 3.1 Spec & Markdown Discovery",
            summary="Fetch machine-readable OpenAPI 3.1 JSON and discover Markdown docs via HTTP Link headers.",
            endpoint="/v2/openapi.json",
            method="GET",
            default_value="openapi_version=3.1.0",
            header_or_flag="Accept: text/markdown",
            code_lang="bash",
            code_snippet='''# Content negotiation for clean Markdown docs
curl -sH "Accept: text/markdown" https://quillgrid.dev/docs/webhooks-overview

# Or follow the RFC 8288 Link header from any HTML page:
# Link: </docs/webhooks-overview.md>; rel="alternate"; type="text/markdown"''',
            params=[
                {"name": "Accept", "type": "header", "default": "text/html", "desc": "Send Accept: text/markdown to receive clean Markdown directly."},
                {"name": "Link", "type": "response_header", "default": "always", "desc": "RFC 8288 rel=alternate header pointing to the canonical .md URL."},
                {"name": "/llms.txt", "type": "path", "default": "curated_v2", "desc": "Curated v2 index listing all 25 .md endpoints grouped by domain."},
            ],
            edge_case_note="Include Vary: Accept on negotiated responses so CDNs cache HTML and Markdown representations separately.",
        ),

        # --- Category 5: Operations, Security & Billing ---
        DocPage(
            slug="oauth2-scopes",
            category="Operations, Security & Billing",
            title="OAuth 2.0 Scopes & Least-Privilege Tokens",
            summary="Issue short-lived scoped tokens with granular read/write permissions for CI and AI agents.",
            endpoint="/v2/oauth/token",
            method="POST",
            default_value="token_ttl_sec=3600",
            header_or_flag="Authorization: Bearer",
            code_lang="json",
            code_snippet='''{
  "grant_type": "client_credentials",
  "scope": "events:publish webhooks:read dlq:replay",
  "ttl_sec": 3600
}''',
            params=[
                {"name": "scope", "type": "string", "default": "required", "desc": "Space-delimited scopes such as events:publish, routes:write, audit:read."},
                {"name": "ttl_sec", "type": "integer", "default": "3600", "desc": "Access token lifetime in seconds (min 300, max 43200)."},
                {"name": "ip_bind", "type": "boolean", "default": "false", "desc": "Bind token usage to the issuing caller's IP prefix."},
            ],
            edge_case_note="Give autonomous coding or ops agents read-only scopes (webhooks:read, audit:read) by default.",
        ),
        DocPage(
            slug="audit-log-exports",
            category="Operations, Security & Billing",
            title="Immutable Audit Logs & SIEM Streaming",
            summary="Export tamper-evident control-plane audit trails in JSONL format to S3, Datadog, or Splunk.",
            endpoint="/v2/audit/exports",
            method="POST",
            default_value="retention_days=365",
            header_or_flag="X-QuillGrid-Audit-Hash",
            code_lang="python",
            code_snippet='''export = client.audit.create_export(
    format="jsonl",
    since="2026-12-01T00:00:00Z",
    until="2026-12-18T00:00:00Z",
    include_hash_chain=True,
)
print(export.download_url)''',
            params=[
                {"name": "format", "type": "enum", "default": "jsonl", "desc": "Export format: jsonl or parquet."},
                {"name": "retention_days", "type": "integer", "default": "365", "desc": "Control-plane audit log retention (365 days Enterprise, 30 days Growth)."},
                {"name": "include_hash_chain", "type": "boolean", "default": "true", "desc": "Attach SHA-256 chain hashes for tamper verification."},
            ],
            edge_case_note="Audit exports never include raw webhook secret values or redacted payload fields.",
        ),
        DocPage(
            slug="multi-region-failover",
            category="Operations, Security & Billing",
            title="Active-Active Multi-Region Failover",
            summary="Survive regional outages with automatic DNS failover and cross-region event replication under 5 seconds.",
            endpoint="/v2/regions/failover-policy",
            method="PUT",
            default_value="rpo_sec=5",
            header_or_flag="X-QuillGrid-Primary-Region",
            code_lang="json",
            code_snippet='''{
  "primary_region": "us-east",
  "standby_regions": ["eu-central", "us-west"],
  "auto_failover": true,
  "health_check_interval_sec": 10
}''',
            params=[
                {"name": "primary_region", "type": "enum", "default": "us-east", "desc": "Home region for ingestion and control plane."},
                {"name": "auto_failover", "type": "boolean", "default": "true", "desc": "Shift traffic automatically after 3 consecutive regional probe failures."},
                {"name": "rpo_sec", "type": "integer", "default": "5", "desc": "Target recovery point objective for replicated durable queues."},
            ],
            edge_case_note="During failover, at-least-once delivery applies; consumers must rely on X-QuillGrid-Event-Id deduplication.",
        ),
        DocPage(
            slug="prometheus-metrics",
            category="Operations, Security & Billing",
            title="Prometheus & OpenTelemetry Metrics",
            summary="Scrape delivery latency histograms, DLQ depth, and rate-limit drops via /v2/metrics.",
            endpoint="/v2/metrics",
            method="GET",
            default_value="scrape_interval_sec=15",
            header_or_flag="Accept: text/plain",
            code_lang="bash",
            code_snippet='''curl -sH "Authorization: Bearer $QG_METRICS_TOKEN" \
  https://api.quillgrid.dev/v2/metrics | grep quillgrid_delivery
# quillgrid_delivery_duration_ms_bucket{le="250"} 48912
# quillgrid_dlq_depth{endpoint="ep_01J9"} 0''',
            params=[
                {"name": "scrape_interval_sec", "type": "integer", "default": "15", "desc": "Recommended Prometheus scrape interval."},
                {"name": "format", "type": "enum", "default": "openmetrics", "desc": "Supports OpenMetrics text 1.0 and OTLP push."},
                {"name": "cardinality_cap", "type": "integer", "default": "500", "desc": "Max distinct endpoint label series exported per workspace."},
            ],
            edge_case_note="Metrics endpoints use a dedicated metrics:read token so observability scrapers cannot mutate routes.",
        ),
        DocPage(
            slug="usage-based-billing",
            category="Operations, Security & Billing",
            title="Usage-Based Billing & Spend Alerts",
            summary="Track billable event deliveries, set hard monthly spend caps, and query real-time invoice previews.",
            endpoint="/v2/billing/usage",
            method="GET",
            default_value="free_monthly_events=100000",
            header_or_flag="X-QuillGrid-Billing-Cycle",
            code_lang="python",
            code_snippet='''usage = client.billing.get_usage(month="2026-12")
print(f"Delivered: {usage.delivered_events:,} | Projected: ${usage.projected_usd:.2f}")''',
            params=[
                {"name": "free_monthly_events", "type": "integer", "default": "100000", "desc": "Included monthly deliveries before metered overage ($0.60 per 100k)."},
                {"name": "soft_cap_usd", "type": "number", "default": "500.0", "desc": "Triggers billing.cap_warning webhook when projected spend crosses cap."},
                {"name": "hard_cap_action", "type": "enum", "default": "alert_only", "desc": "alert_only (recommended) or pause_non_critical_routes."},
            ],
            edge_case_note="Retries caused by QuillGrid internal 5xx errors are never billed; only customer-initiated deliveries count.",
        ),
    ]


def render_markdown(page: DocPage) -> str:
    """Render a clean, AI-ready Markdown representation of a doc page."""
    rows = [
        "| Parameter | Type | Default | Description |",
        "| --- | --- | --- | --- |",
    ]
    for p in page.params:
        rows.append(f"| `{p['name']}` | {p['type']} | `{p['default']}` | {p['desc']} |")
    table_md = "\n".join(rows)
    return f"""# {page.title}

> {page.summary}

- **Category:** {page.category}
- **Endpoint:** `{page.method} {page.endpoint}`
- **Key Default:** `{page.default_value}`
- **Key Header / Flag:** `{page.header_or_flag}`
- **Canonical Markdown:** `{page.md_path}`
- **Last Updated:** {page.updated_at}

## Quick Example

```{page.code_lang}
{page.code_snippet}
```

## Parameters & Configuration

{table_md}

## Production Edge Case

{page.edge_case_note}
"""


def render_html(page: DocPage, all_pages: List[DocPage], include_link_relation: bool = True) -> str:
    """Render a realistic SaaS documentation portal HTML page (nav, sidebar, cookie banner, tabs, telemetry, footer)."""
    cats: Dict[str, List[DocPage]] = {}
    for p in all_pages:
        cats.setdefault(p.category, []).append(p)

    sidebar_chunks = []
    for cat, plist in cats.items():
        items = []
        for p in plist:
            active = ' class="nav-item active" aria-current="page"' if p.slug == page.slug else ' class="nav-item"'
            items.append(
                f'<li{active}><a href="{p.html_path}" data-track="sidebar_click" data-slug="{p.slug}">'
                f'<svg class="ico" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M2 3h12v2H2zm0 4h12v2H2zm0 4h8v2H2z"/></svg>'
                f'<span>{html.escape(p.title)}</span></a></li>'
            )
        sidebar_chunks.append(
            f'<div class="sidebar-group"><button class="group-toggle" aria-expanded="true">{html.escape(cat)}</button>'
            f'<ul>{"".join(items)}</ul></div>'
        )
    sidebar_html = "\n".join(sidebar_chunks)

    param_rows = []
    for p in page.params:
        param_rows.append(
            f'<tr><td><code class="param-name">{html.escape(p["name"])}</code></td>'
            f'<td><span class="badge-type">{html.escape(p["type"])}</span></td>'
            f'<td><code class="param-default">{html.escape(p["default"])}</code></td>'
            f'<td>{html.escape(p["desc"])}</td></tr>'
        )

    link_tag = (
        f'  <link rel="alternate" type="text/markdown" href="{page.md_path}" title="{html.escape(page.title)} (Markdown)">\n'
        if include_link_relation else ""
    )

    hydration_blob = json.dumps({
        "portalVersion": "4.18.2",
        "locale": "en-US",
        "theme": "dark",
        "featureFlags": {"algoliaSearch": True, "aiAssistDrawer": True, "cookieBannerV3": True, "feedbackWidget": True},
        "breadcrumbs": ["Docs", page.category, page.title],
        "navItems": [{"slug": p.slug, "title": p.title, "category": p.category} for p in all_pages],
    })

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(page.title)} | QuillGrid Cloud Docs</title>
  <meta name="description" content="{html.escape(page.summary)}">
  <meta property="og:title" content="{html.escape(page.title)} - QuillGrid Cloud">
  <meta property="og:description" content="{html.escape(page.summary)}">
  <meta property="og:type" content="article">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="canonical" href="https://quillgrid.dev{page.html_path}">
{link_tag}  <style>
    :root {{ --bg: #0a0f1e; --surface: #111827; --border: #1e293b; --accent: #38bdf8; --text: #e2e8f0; --muted: #94a3b8; }}
    body {{ margin: 0; font-family: Inter, system-ui, sans-serif; background: var(--bg); color: var(--text); }}
    .topbar {{ display: flex; align-items: center; justify-content: space-between; padding: 12px 24px; border-bottom: 1px solid var(--border); }}
    .sidebar {{ width: 280px; border-right: 1px solid var(--border); padding: 16px; }}
    .cookie-banner {{ position: fixed; bottom: 0; left: 0; right: 0; background: #1e293b; padding: 14px 24px; }}
  </style>
</head>
<body>
  <div id="cookie-consent-banner" class="cookie-banner" role="dialog" aria-label="Cookie Preferences">
    <p>QuillGrid Cloud uses essential, analytics, and performance cookies to improve documentation search, measure page latency, and remember your SDK language tab preference. Review our Cookie Policy or customize your consent settings anytime.</p>
    <div class="cookie-actions">
      <button type="button" data-action="accept-all">Accept All Cookies</button>
      <button type="button" data-action="reject-non-essential">Reject Non-Essential</button>
      <button type="button" data-action="manage-prefs">Manage Preferences</button>
    </div>
  </div>

  <header class="topbar" role="banner">
    <div class="brand">
      <a href="/" aria-label="QuillGrid Cloud Home">
        <svg viewBox="0 0 32 32" width="28" height="28"><circle cx="16" cy="16" r="14" fill="#38bdf8"/><path d="M9 16h14M16 9v14" stroke="#0a0f1e" stroke-width="3"/></svg>
        <span>QuillGrid Cloud Docs</span>
      </a>
    </div>
    <nav class="top-nav" aria-label="Primary Navigation">
      <a href="/docs/webhooks-overview">Guides</a>
      <a href="/docs/openapi-spec-reference">API Reference</a>
      <a href="/docs/python-sdk-quickstart">SDKs</a>
      <a href="/docs/cli-local-tunnel">CLI</a>
      <a href="/changelog">Changelog</a>
      <a href="/status">System Status: All Systems Operational</a>
      <a href="/pricing">Pricing</a>
      <a href="/community">Community Forum</a>
      <a href="/login" class="btn-secondary">Sign In</a>
      <a href="/signup" class="btn-primary">Start Free Trial</a>
    </nav>
    <div class="search-widget" role="search">
      <input type="search" placeholder="Search documentation (Ctrl+K)..." aria-label="Search documentation">
      <button type="button" aria-label="Toggle dark mode">Theme</button>
      <button type="button" aria-label="Select API version">v2.4 (Latest)</button>
    </div>
  </header>

  <div class="portal-shell">
    <aside class="sidebar" aria-label="Documentation Sidebar">
      <div class="sidebar-search"><input type="text" placeholder="Filter sidebar topics..."></div>
      {sidebar_html}
    </aside>

    <main id="main-content" class="doc-article" role="main">
      <nav class="breadcrumbs" aria-label="Breadcrumb">
        <ol><li><a href="/">Home</a></li><li><a href="/docs">Docs</a></li><li><span>{html.escape(page.category)}</span></li><li><span>{html.escape(page.title)}</span></li></ol>
      </nav>

      <div class="article-toolbar">
        <span class="pill-category">{html.escape(page.category)}</span>
        <span class="meta-updated">Updated {page.updated_at}</span>
        <div class="toolbar-actions">
          <a href="{page.md_path}" class="btn-md-copy">View as Markdown (.md)</a>
          <button type="button" data-action="copy-url">Copy Link</button>
          <button type="button" data-action="open-ai-drawer">Ask Docs Assistant</button>
        </div>
      </div>

      <h1>{html.escape(page.title)}</h1>
      <p class="lead">{html.escape(page.summary)}</p>

      <div class="meta-grid">
        <div><strong>Endpoint:</strong> <code>{html.escape(page.method)} {html.escape(page.endpoint)}</code></div>
        <div><strong>Key Default:</strong> <code>{html.escape(page.default_value)}</code></div>
        <div><strong>Key Header / Flag:</strong> <code>{html.escape(page.header_or_flag)}</code></div>
      </div>

      <section id="quick-example">
        <h2>Quick Example</h2>
        <div class="code-tabs" role="tablist">
          <button role="tab" aria-selected="true">{html.escape(page.code_lang.upper())}</button>
          <button role="tab" aria-selected="false">cURL</button>
          <button role="tab" aria-selected="false">CLI</button>
          <button type="button" class="copy-code-btn">Copy snippet</button>
        </div>
        <pre><code class="language-{html.escape(page.code_lang)}">{html.escape(page.code_snippet)}</code></pre>
      </section>

      <section id="parameters">
        <h2>Parameters &amp; Configuration</h2>
        <div class="table-scroll">
          <table>
            <thead><tr><th>Parameter</th><th>Type</th><th>Default</th><th>Description</th></tr></thead>
            <tbody>{"".join(param_rows)}</tbody>
          </table>
        </div>
      </section>

      <section id="edge-case" class="callout callout-info">
        <h2>Production Edge Case</h2>
        <p>{html.escape(page.edge_case_note)}</p>
      </section>

      <div class="feedback-widget" aria-label="Page feedback">
        <span>Was this page helpful?</span>
        <button type="button" data-vote="yes">Yes, solved my issue</button>
        <button type="button" data-vote="no">No, needs more examples</button>
        <a href="https://github.com/quillgrid/docs/edit/main/{page.slug}.md">Edit this page on GitHub</a>
      </div>
    </main>
  </div>

  <footer class="site-footer" role="contentinfo">
    <div class="footer-col"><h4>Product</h4><a href="/webhooks">Webhooks</a><a href="/routing">Event Routing</a><a href="/ratelimits">Edge Rate Limits</a><a href="/pricing">Pricing</a></div>
    <div class="footer-col"><h4>Developers</h4><a href="/docs/webhooks-overview">Docs</a><a href="/llms.txt">llms.txt</a><a href="/docs/openapi-spec-reference">OpenAPI 3.1</a><a href="/status">Status</a></div>
    <div class="footer-col"><h4>Company</h4><a href="/about">About QuillGrid</a><a href="/security">Security &amp; SOC2</a><a href="/privacy">Privacy Policy</a><a href="/terms">Terms of Service</a></div>
    <p class="copyright">&copy; 2026 QuillGrid Cloud Inc. All rights reserved.</p>
  </footer>

  <script id="__QUILLGRID_PORTAL_DATA__" type="application/json">{hydration_blob}</script>
  <script>
    window.__qgTelemetry = {{ page: "{page.slug}", env: "prod", initTs: Date.now() }};
    document.querySelectorAll(".copy-code-btn").forEach(btn => btn.addEventListener("click", () => navigator.clipboard && navigator.clipboard.writeText("copied")));
  </script>
</body>
</html>
"""


def render_llms_txt(pages: List[DocPage]) -> str:
    """Render curated llms.txt (v2 format with link-relation metadata and concise summaries)."""
    cats: Dict[str, List[DocPage]] = {}
    for p in pages:
        cats.setdefault(p.category, []).append(p)

    lines = [
        "# QuillGrid Cloud Documentation",
        "",
        '> QuillGrid Cloud is a developer platform for webhook orchestration, declarative event routing, edge token-bucket rate limiting, and multi-language SDKs. Every HTML documentation page also serves a clean Markdown endpoint via `Accept: text/markdown` and RFC 8288 `Link: <...>; rel="alternate"; type="text/markdown"` headers.',
        "",
        "- **Format:** llms.txt v2 (curated Markdown index with link relations)",
        "- **Content Negotiation:** Send `Accept: text/markdown` to any `/docs/<slug>` URL or append `.md` directly.",
        "- **Full Bundle:** [/llms-full.txt](/llms-full.txt)",
        "- **Coding Agent Guide:** [/AGENTS.md](/AGENTS.md)",
        "",
    ]
    for cat, plist in cats.items():
        lines.append(f"## {cat}")
        lines.append("")
        for p in plist:
            lines.append(f"- [{p.title}]({p.md_path}): {p.summary} (`{p.method} {p.endpoint}`, default `{p.default_value}`)")
        lines.append("")

    lines.extend([
        "## Optional",
        "",
        "- [Full Documentation Bundle](/llms-full.txt): Single concatenated Markdown file containing all 25 QuillGrid Cloud documentation pages.",
        "- [Repository AGENTS.md](/AGENTS.md): Concise build, test, lint, and architecture rules for coding agents working on the QuillGrid SDK repo.",
        "",
    ])
    return "\n".join(lines)


def render_llms_full_txt(pages: List[DocPage]) -> str:
    """Render concatenated /llms-full.txt containing all 25 clean Markdown pages."""
    header = "# QuillGrid Cloud — Full Documentation Bundle (/llms-full.txt)\n\n"
    return header + "\n---\n\n".join(render_markdown(p) for p in pages)


def render_agents_md() -> str:
    """Render concise, vendor-neutral repository AGENTS.md for coding agents."""
    return """# AGENTS.md — QuillGrid Cloud SDK & Docs Repository

This file gives coding agents exact commands, architecture boundaries, and guardrails for working in this repository. Keep edits minimal, verified, and free of secrets.

## Setup & Verification Commands

- **Install dependencies:** `python3 -m venv venv && ./venv/bin/pip install -r requirements.txt`
- **Run unit tests:** `./venv/bin/pytest -q tests/`
- **Run publisher CI validator:** `./venv/bin/python src/ci_validator.py --check`
- **Run local docs & inspector portal:** `./venv/bin/uvicorn src.app:app --host 127.0.0.1 --port 8595`
- **Lint & typecheck:** `./venv/bin/ruff check src/ tests/ && ./venv/bin/mypy src/`

## Repository Architecture Map

- `src/publisher_portal.py` — Canonical 25-page documentation catalog, HTML/Markdown renderers, `/llms.txt` v2, and `/llms-full.txt` generator.
- `src/agent_crawler_bench.py` — Local CPU benchmark suite (Token Efficiency, Retrieval Precision, and CI Gate).
- `src/ci_validator.py` — Automated CI gate validating `.md` endpoints, `rel="alternate" type="text/markdown"` headers, `llms.txt` token budgets, and `AGENTS.md` completeness.
- `src/app.py` — FastAPI documentation server with `Accept: text/markdown` negotiation and interactive Inspector UI.
- `data/` — Generated docs artifacts (`llms.txt`, `llms-full.txt`, `AGENTS.md`, sample pages, benchmark JSON).

## Non-Negotiable Guardrails

1. Every HTML page under `/docs/<slug>` MUST advertise `Link: </docs/<slug>.md>; rel="alternate"; type="text/markdown"` and `Vary: Accept`.
2. Keep `/llms.txt` concise (under 4,000 tokens) and free of raw HTML or navigation boilerplate.
3. Never commit real API keys, webhook secrets, personal emails, or local absolute paths.
4. Before opening a PR, run `./venv/bin/python src/ci_validator.py --check` and confirm `PASS_BUILD`.
"""


def materialize_portal(out_dir: Path = DATA_DIR) -> Dict[str, int]:
    """Write all 25 HTML + MD pages, llms.txt, llms-full.txt, and AGENTS.md to data/."""
    pages = build_docs_catalog()
    html_dir = out_dir / "site_html"
    md_dir = out_dir / "site_md"
    html_dir.mkdir(parents=True, exist_ok=True)
    md_dir.mkdir(parents=True, exist_ok=True)

    for p in pages:
        (html_dir / f"{p.slug}.html").write_text(render_html(p, pages), encoding="utf-8")
        (md_dir / f"{p.slug}.md").write_text(render_markdown(p), encoding="utf-8")

    (out_dir / "llms.txt").write_text(render_llms_txt(pages), encoding="utf-8")
    (out_dir / "llms-full.txt").write_text(render_llms_full_txt(pages), encoding="utf-8")
    (out_dir / "AGENTS.md").write_text(render_agents_md(), encoding="utf-8")
    (out_dir / "catalog.json").write_text(
        json.dumps([asdict(p) for p in pages], indent=2), encoding="utf-8"
    )
    return {"pages": len(pages), "html_files": len(pages), "md_files": len(pages)}


if __name__ == "__main__":
    summary = materialize_portal()
    print(f"Materialized QuillGrid Cloud portal: {summary}")
