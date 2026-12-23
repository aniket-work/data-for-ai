"""Automated Open Dataset License & Upstream Provenance Auditor + Data-BOM Generator.

Evaluates YAML dataset cards across:
  1. SPDX license normalization & OSI tier classification
  2. Full upstream provenance graph traversal (catches license-laundered traps)
  3. License / README snippet clause detection (NC, ShareAlike, Proprietary API ToS, unfiltered web crawl, missing LICENSE)
  4. Policy-aware verdicts (commercial_pretraining, commercial_rag, non_commercial_research)
  5. Data-BOM (JSON + Markdown) and CI Gate execution
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
import yaml

PUBLIC_DOMAIN_LICENSES = {"Public-Domain", "CC0-1.0", "Unlicense"}
PERMISSIVE_LICENSES = {"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause", "CC-BY-4.0", "ISC"}
SHAREALIKE_LICENSES = {"CC-BY-SA-4.0", "CC-BY-SA-3.0", "ODbL-1.0", "GPL-3.0-only", "GPL-2.0-only", "AGPL-3.0-only"}
NON_COMMERCIAL_LICENSES = {"CC-BY-NC-4.0", "CC-BY-NC-SA-4.0", "Custom-Research-Only"}
UNKNOWN_LICENSES = {"Unknown", "Other", "NOASSERTION", "", None}
PROPRIETARY_OR_MIXED = {"Proprietary-ToS", "Mixed-Copyright-Web"}

SNIPPET_RULES = [
    ("snippet_non_commercial", re.compile(r"non-?commercial|research(?:-only| purposes only)", re.IGNORECASE)),
    ("snippet_proprietary_tos", re.compile(r"prohibit(?:s|ed)?s+(?:trainings+)?competings+model|forbids?s+models+distillation|no-competing-model-training", re.IGNORECASE)),
    ("snippet_sharealike_copyleft", re.compile(r"sharealike|copyleft|gpl-?[23].0|odbl-?1.0|cc-by-sa", re.IGNORECASE)),
    ("snippet_unfiltered_web_crawl", re.compile(r"unfiltereds+robots.txt|tdms+opt-?out|scrapeds+copyrighted|raws+.*commons+crawl", re.IGNORECASE)),
    ("snippet_missing_license", re.compile(r"nos+licenses+file|alls+rightss+reserved", re.IGNORECASE)),
]

POLICIES = {
    "commercial_pretraining": {
        "label": "Commercial Pretraining / Fine-Tuning",
        "description": "Strict commercial model weights training. Allows Public Domain & verified Permissive/CC-BY only.",
    },
    "commercial_rag": {
        "label": "Commercial RAG / Retrieval Index",
        "description": "Commercial retrieval with source citations. Allows Public Domain, Permissive, and ShareAlike (with attribution/REVIEW).",
    },
    "non_commercial_research": {
        "label": "Non-Commercial Research / Portfolio",
        "description": "Academic, personal portfolio, or non-commercial benchmarks. Allows PD, Permissive, ShareAlike, and NC; flags Unknown/ToS.",
    },
}


def classify_spdx_family(spdx: str) -> str:
    if spdx in PUBLIC_DOMAIN_LICENSES:
        return "public_domain"
    if spdx in PERMISSIVE_LICENSES:
        return "permissive"
    if spdx in SHAREALIKE_LICENSES:
        return "sharealike"
    if spdx in NON_COMMERCIAL_LICENSES:
        return "non_commercial"
    if spdx == "Proprietary-ToS":
        return "proprietary_tos"
    if spdx == "Mixed-Copyright-Web":
        return "mixed_web_crawl"
    return "unknown"


def osi_tier_from_effective(effective_family: str) -> str:
    return {
        "public_domain": "Public Domain (OSI)",
        "permissive": "Open — Permissive (OSI)",
        "sharealike": "Open — ShareAlike / Copyleft",
        "non_commercial": "Restricted — Non-Commercial",
        "proprietary_tos": "Restricted — Proprietary API ToS",
        "mixed_web_crawl": "Restricted — Unfiltered Web Crawl",
        "unknown": "Unknown / All Rights Reserved",
    }.get(effective_family, "Unknown / All Rights Reserved")


def naive_hub_tag_verdict(card: dict, policy: str) -> str:
    """Baseline: looks ONLY at top-level hub_declared_license tag."""
    fam = classify_spdx_family(card.get("hub_declared_license", "Unknown"))
    if policy == "commercial_pretraining":
        return "PASS" if fam in ("public_domain", "permissive") else "BLOCK"
    if policy == "commercial_rag":
        if fam in ("public_domain", "permissive"):
            return "PASS"
        if fam == "sharealike":
            return "REVIEW"
        return "BLOCK"
    # non_commercial_research
    if fam in ("public_domain", "permissive", "sharealike", "non_commercial"):
        return "PASS"
    return "REVIEW"


@dataclass
class AuditResult:
    id: str
    name: str
    hub: str
    domain: str
    modality: str
    records: int
    size_gb: float
    hub_declared_license: str
    effective_license: str
    effective_family: str
    osi_tier: str
    is_license_laundered: bool
    laundering_type: str | None
    attribution_required: bool
    policy: str
    naive_verdict: str
    verdict: str
    reasons: list[str]
    upstream_chain: list[dict[str, Any]]
    snippet_flags: list[str]
    remediation: str


def audit_dataset(card: dict, policy: str = "commercial_pretraining") -> AuditResult:
    hub_lic = card.get("hub_declared_license", "Unknown")
    hub_fam = classify_spdx_family(hub_lic)
    upstreams = card.get("upstream_sources", [])
    snippet = card.get("license_text_snippet", "")

    # 1. Detect snippet flags
    snippet_flags = [name for name, pat in SNIPPET_RULES if pat.search(snippet)]

    # 2. Traverse upstream provenance to find strictest/most restrictive upstream license
    severity_rank = {
        "public_domain": 0,
        "permissive": 1,
        "sharealike": 2,
        "non_commercial": 3,
        "mixed_web_crawl": 4,
        "proprietary_tos": 5,
        "unknown": 6,
    }
    worst_fam = hub_fam
    worst_lic = hub_lic
    attribution_req = bool(card.get("attribution_required", False))
    reasons: list[str] = []

    for up in upstreams:
        u_lic = up.get("spdx_license", "Unknown")
        u_fam = classify_spdx_family(u_lic)
        if up.get("attribution_required"):
            attribution_req = True
        if severity_rank[u_fam] > severity_rank[worst_fam]:
            worst_fam = u_fam
            worst_lic = u_lic

    # Check if snippet reveals something stricter than declared metadata
    if "snippet_proprietary_tos" in snippet_flags and severity_rank["proprietary_tos"] > severity_rank[worst_fam]:
        worst_fam = "proprietary_tos"
        worst_lic = "Proprietary-ToS"
    elif "snippet_unfiltered_web_crawl" in snippet_flags and severity_rank["mixed_web_crawl"] > severity_rank[worst_fam]:
        worst_fam = "mixed_web_crawl"
        worst_lic = "Mixed-Copyright-Web"

    # 3. Detect license laundering: hub tag looks permissive/PD, but effective upstream is restrictive
    is_laundered = hub_fam in ("public_domain", "permissive") and worst_fam not in ("public_domain", "permissive")
    laundering_type = None
    if is_laundered:
        laundering_type = {
            "non_commercial": "Hidden CC-BY-NC / Research-Only Upstream",
            "sharealike": "Hidden ShareAlike / Copyleft Upstream",
            "proprietary_tos": "Proprietary API Synthetic Output ToS Trap",
            "mixed_web_crawl": "Unfiltered Web Crawl / TDM Opt-Out Trap",
            "unknown": "Unverified Upstream Provenance",
        }.get(worst_fam, "Upstream License Mismatch")
        reasons.append(f"LICENSE LAUNDERING: Hub tag '{hub_lic}' masks upstream '{worst_lic}' ({laundering_type}).")

    # 4. Compute policy verdict
    if policy == "commercial_pretraining":
        if worst_fam in ("public_domain", "permissive"):
            verdict = "PASS"
            reasons.append(f"Verified {worst_lic} across all upstream sources; cleared for commercial model training.")
            remediation = "Include attribution notice in Data-BOM." if attribution_req else "No restrictions; log in Data-BOM."
        elif worst_fam == "sharealike":
            verdict = "BLOCK"
            reasons.append(f"ShareAlike / copyleft license ({worst_lic}) creates derivative-weight license obligations for commercial models.")
            remediation = "Remove from commercial pretraining mix or move to attributed RAG index after legal sign-off."
        elif worst_fam == "non_commercial":
            verdict = "BLOCK"
            reasons.append(f"Non-commercial restriction ({worst_lic}) prohibits commercial pretraining and commercial deployment.")
            remediation = "Strip non-commercial split or exclude from commercial training."
        elif worst_fam == "proprietary_tos":
            verdict = "BLOCK"
            reasons.append("Upstream synthetic data generated via proprietary API whose ToS forbids competing model training.")
            remediation = "Replace with permissively licensed or self-generated open-weight synthetic data."
        elif worst_fam == "mixed_web_crawl":
            verdict = "BLOCK"
            reasons.append("Raw web crawl contains mixed copyrighted content and unfiltered robots.txt / TDM opt-outs.")
            remediation = "Apply OSI-aligned license & TDM opt-out filtering (e.g., Common Pile / Common Corpus criteria)."
        else:
            verdict = "BLOCK"
            reasons.append("Missing or unknown license defaults to All Rights Reserved under copyright law.")
            remediation = "Do not ingest until uploader provides verified SPDX license and provenance."

    elif policy == "commercial_rag":
        if worst_fam in ("public_domain", "permissive"):
            verdict = "PASS"
            reasons.append(f"Verified {worst_lic}; cleared for commercial RAG retrieval.")
            remediation = "Display source citation & license notice in UI." if attribution_req else "Cleared; log in Data-BOM."
        elif worst_fam == "sharealike":
            verdict = "REVIEW"
            reasons.append(f"ShareAlike ({worst_lic}) is often usable in RAG with explicit source citation, pending legal review of output quoting.")
            remediation = "Enable mandatory source link + CC-BY-SA attribution in RAG responses; obtain legal sign-off."
        elif worst_fam == "non_commercial":
            verdict = "BLOCK"
            reasons.append(f"Non-commercial clause ({worst_lic}) blocks commercial RAG product usage.")
            remediation = "Exclude from commercial retrieval index."
        elif worst_fam == "proprietary_tos":
            verdict = "BLOCK"
            reasons.append("Proprietary API ToS restricts commercial reuse/redistribution of synthetic outputs.")
            remediation = "Exclude from commercial RAG store."
        elif worst_fam == "mixed_web_crawl":
            verdict = "BLOCK"
            reasons.append("Unfiltered raw web crawl lacks publisher clearance and opt-out compliance.")
            remediation = "Filter for cleared domains or licensed feeds before indexing."
        else:
            verdict = "BLOCK"
            reasons.append("Missing or unknown license defaults to All Rights Reserved.")
            remediation = "Obtain explicit license before indexing."

    else:  # non_commercial_research
        if worst_fam in ("public_domain", "permissive", "sharealike", "non_commercial"):
            verdict = "PASS"
            reasons.append(f"Cleared for non-commercial research/portfolio under {worst_lic}.")
            remediation = "Cite dataset authors and include SPDX license in project README." if attribution_req else "Cleared for research."
        elif worst_fam == "mixed_web_crawl":
            verdict = "REVIEW"
            reasons.append("Raw web crawl requires TDM opt-out check and ethical review even for academic research.")
            remediation = "Filter opt-out domains and document crawl snapshot date (e.g., Common Crawl March 2026)."
        elif worst_fam == "proprietary_tos":
            verdict = "REVIEW"
            reasons.append("Proprietary API ToS may restrict model training even in non-commercial research benchmarks.")
            remediation = "Verify API provider's academic research exception before fine-tuning."
        else:
            verdict = "BLOCK"
            reasons.append("Missing/unknown license prevents safe redistribution or reproducible research publication.")
            remediation = "Contact dataset author for explicit SPDX license or choose an OSI-open alternative."

    return AuditResult(
        id=card["id"],
        name=card["name"],
        hub=card["hub"],
        domain=card["domain"],
        modality=card["modality"],
        records=card["records"],
        size_gb=card["size_gb"],
        hub_declared_license=hub_lic,
        effective_license=worst_lic,
        effective_family=worst_fam,
        osi_tier=osi_tier_from_effective(worst_fam),
        is_license_laundered=is_laundered,
        laundering_type=laundering_type,
        attribution_required=attribution_req,
        policy=policy,
        naive_verdict=naive_hub_tag_verdict(card, policy),
        verdict=verdict,
        reasons=reasons,
        upstream_chain=upstreams,
        snippet_flags=snippet_flags,
        remediation=remediation,
    )


def audit_catalog(cards: list[dict], policy: str = "commercial_pretraining") -> list[AuditResult]:
    return [audit_dataset(c, policy) for c in cards]


def evaluate_ci_manifest(cards: list[dict], manifest: dict) -> dict:
    by_id = {c["id"]: c for c in cards}
    policy = manifest["target_policy"]
    results = [audit_dataset(by_id[cid], policy) for cid in manifest["selected_dataset_ids"]]
    blocked = [r for r in results if r.verdict == "BLOCK"]
    reviews = [r for r in results if r.verdict == "REVIEW"]
    passed = [r for r in results if r.verdict == "PASS"]
    gate_status = "BLOCK_BUILD" if blocked else ("REVIEW_REQUIRED" if reviews else "PASS_BUILD")
    return {
        "pipeline_name": manifest["pipeline_name"],
        "target_policy": policy,
        "gate_status": gate_status,
        "total_datasets": len(results),
        "passed": len(passed),
        "review": len(reviews),
        "blocked": len(blocked),
        "violations": [
            {
                "id": r.id,
                "name": r.name,
                "hub_declared_license": r.hub_declared_license,
                "effective_license": r.effective_license,
                "is_license_laundered": r.is_license_laundered,
                "reason": r.reasons[0],
                "remediation": r.remediation,
            }
            for r in blocked + reviews
        ],
        "attributions_required": [
            {"id": r.id, "name": r.name, "spdx": r.effective_license}
            for r in passed if r.attribution_required
        ],
    }


def write_data_bom(results: list[AuditResult], out_json: Path, out_md: Path) -> None:
    bom = {
        "bom_format": "CopperFolio-Data-BOM",
        "bom_version": "1.0",
        "policy": results[0].policy if results else "commercial_pretraining",
        "summary": {
            "total_audited": len(results),
            "pass": sum(1 for r in results if r.verdict == "PASS"),
            "review": sum(1 for r in results if r.verdict == "REVIEW"),
            "block": sum(1 for r in results if r.verdict == "BLOCK"),
            "license_laundered_traps_caught": sum(1 for r in results if r.is_license_laundered),
        },
        "datasets": [asdict(r) for r in results],
    }
    out_json.write_text(json.dumps(bom, indent=2), encoding="utf-8")

    lines = [
        "# CopperFolio Labs — Automated Data-BOM (Bill of Materials)",
        "",
        f"- **Policy Profile:** `{bom['policy']}`",
        f"- **Total Datasets Audited:** {bom['summary']['total_audited']}",
        f"- **Verdicts:** PASS={bom['summary']['pass']} | REVIEW={bom['summary']['review']} | BLOCK={bom['summary']['block']}",
        f"- **License-Laundered Traps Caught:** {bom['summary']['license_laundered_traps_caught']}",
        "",
        "| ID | Dataset | Hub | Hub Tag | Effective SPDX | OSI Tier | Trap? | Verdict |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        trap = "YES" if r.is_license_laundered else "no"
        lines.append(
            f"| {r.id} | {r.name} | {r.hub} | {r.hub_declared_license} | {r.effective_license} | {r.osi_tier} | {trap} | **{r.verdict}** |"
        )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
