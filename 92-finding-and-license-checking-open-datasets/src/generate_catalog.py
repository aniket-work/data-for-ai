"""Generate 60 realistic candidate dataset cards for CopperFolio Labs' open dataset audit.

Produces data/dataset_cards.yaml plus two CI pull-request manifests:
  - data/manifest_clean.yaml (curated Public Domain + Open Permissive)
  - data/manifest_contaminated.yaml (includes hidden license-laundered traps & missing license)
"""
from __future__ import annotations

from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def build_catalog() -> list[dict]:
    cards: list[dict] = []

    # 1. Public Domain (10 datasets) — OSI Public Domain tier
    pd_specs = [
        ("CF-PD-01", "Gutenberg Classic English Corpus", "direct_archive", "Public-Domain", "text", 72000, 18.4, "literature", "Project Gutenberg Public Domain Books", "CC0-1.0"),
        ("CF-PD-02", "USPTO Utility Patent Grants (1976-2026)", "direct_archive", "CC0-1.0", "text", 8400000, 112.0, "patents", "USPTO Bulk Data Public Domain", "CC0-1.0"),
        ("CF-PD-03", "Free Law Project Court Opinions", "direct_archive", "Public-Domain", "text", 9100000, 64.5, "legal", "Free Law Project CourtListener Public Domain", "Public-Domain"),
        ("CF-PD-04", "US Census ACS Demographic Tables", "direct_archive", "CC0-1.0", "tabular", 3200000, 9.2, "economics", "US Census Bureau Open Data", "CC0-1.0"),
        ("CF-PD-05", "NOAA Global Weather Station Archive", "direct_archive", "Public-Domain", "tabular", 14500000, 42.1, "climate", "NOAA NCEI Public Domain Archive", "Public-Domain"),
        ("CF-PD-06", "SEC EDGAR 10-K Filings Clean Text", "huggingface", "CC0-1.0", "text", 410000, 29.8, "finance", "SEC EDGAR Public Filings", "Public-Domain"),
        ("CF-PD-07", "Library of Congress Chronicling America", "direct_archive", "Public-Domain", "text", 2100000, 51.0, "history", "Library of Congress Public Domain Newspapers", "Public-Domain"),
        ("CF-PD-08", "NASA Technical Reports Public Slice", "huggingface", "CC0-1.0", "text", 680000, 14.7, "aerospace", "NASA NTRS Public Domain", "Public-Domain"),
        ("CF-PD-09", "NIH ClinicalTrials.gov Protocol Summaries", "direct_archive", "CC0-1.0", "tabular", 510000, 6.4, "biomedical", "National Library of Medicine Public Domain", "CC0-1.0"),
        ("CF-PD-10", "Federal Register Rulemaking Archive", "direct_archive", "Public-Domain", "text", 1250000, 19.3, "policy", "US GPO Federal Register", "Public-Domain"),
    ]
    for cid, name, hub, lic, mod, recs, gb, dom, up_name, up_lic in pd_specs:
        cards.append({
            "id": cid,
            "name": name,
            "hub": hub,
            "hub_declared_license": lic,
            "osi_expected_tier": "Public Domain",
            "modality": mod,
            "records": recs,
            "size_gb": gb,
            "domain": dom,
            "attribution_required": False,
            "upstream_sources": [
                {"name": up_name, "spdx_license": up_lic, "tos_restriction": "none", "attribution_required": False}
            ],
            "license_text_snippet": f"Dedicated to the public domain ({lic}). No copyright restrictions apply to commercial or non-commercial model training.",
        })

    # 2. Open Permissive (10 datasets) — OSI Open tier (Permissive / CC-BY)
    open_perm_specs = [
        ("CF-OP-01", "Common Pile Permissive Technical Docs", "huggingface", "Apache-2.0", "text", 1800000, 34.2, "engineering", "Common Pile Filtered Permissive Slice", "Apache-2.0", True),
        ("CF-OP-02", "Common Corpus Open Science Preprints", "huggingface", "CC-BY-4.0", "text", 2400000, 48.0, "science", "Common Corpus CC-BY Open Access Papers", "CC-BY-4.0", True),
        ("CF-OP-03", "Permissive Python & Rust Codebase v2", "github", "MIT", "code", 950000, 22.6, "software", "MIT & BSD-3-Clause Verified Git Repositories", "MIT", True),
        ("CF-OP-04", "PubMed Central Open Access CC-BY Subset", "direct_archive", "CC-BY-4.0", "text", 1320000, 39.5, "biomedical", "PMC Open Access Commercial-Allowed Subset", "CC-BY-4.0", True),
        ("CF-OP-05", "OpenMath Permissive Proof Corpus", "huggingface", "BSD-3-Clause", "text", 420000, 5.1, "math", "BSD-3-Clause Formal Math Benchmarks", "BSD-3-Clause", True),
        ("CF-OP-06", "Apache Software Foundation Docs Archive", "github", "Apache-2.0", "text", 310000, 4.8, "software", "ASF Project Documentation", "Apache-2.0", True),
        ("CF-OP-07", "World Bank Open Development Indicators", "direct_archive", "CC-BY-4.0", "tabular", 890000, 3.2, "economics", "World Bank Open Data Catalog", "CC-BY-4.0", True),
        ("CF-OP-08", "OpenTelemetry Synthetic Traces Benchmark", "github", "Apache-2.0", "tabular", 640000, 7.9, "observability", "CopperFolio & CNCF Open Traces", "Apache-2.0", True),
        ("CF-OP-09", "arXiv CC-BY 4.0 Verified Abstracts", "huggingface", "CC-BY-4.0", "text", 780000, 8.4, "research", "arXiv Metadata CC-BY-4.0 Filtered", "CC-BY-4.0", True),
        ("CF-OP-10", "Permissive SQL Schema & Query Pairings", "github", "MIT", "code", 260000, 2.3, "databases", "MIT-Licensed Database Benchmarks", "MIT", True),
    ]
    for cid, name, hub, lic, mod, recs, gb, dom, up_name, up_lic, attr in open_perm_specs:
        cards.append({
            "id": cid,
            "name": name,
            "hub": hub,
            "hub_declared_license": lic,
            "osi_expected_tier": "Open (Permissive)",
            "modality": mod,
            "records": recs,
            "size_gb": gb,
            "domain": dom,
            "attribution_required": attr,
            "upstream_sources": [
                {"name": up_name, "spdx_license": up_lic, "tos_restriction": "none", "attribution_required": attr}
            ],
            "license_text_snippet": f"Licensed under {lic}. Commercial use, modification, and distribution permitted with proper attribution and license notice.",
        })

    # 3. Open ShareAlike / Copyleft (8 datasets) — OSI Open (ShareAlike)
    sa_specs = [
        ("CF-SA-01", "Wikipedia English Dump (2026-03)", "direct_archive", "CC-BY-SA-4.0", "text", 6900000, 24.8, "encyclopedia", "Wikimedia Foundation Wikipedia", "CC-BY-SA-4.0"),
        ("CF-SA-02", "Stack Exchange Technical Q&A Dump", "direct_archive", "CC-BY-SA-4.0", "text", 4200000, 31.4, "software", "Stack Exchange Network Data Dump", "CC-BY-SA-4.0"),
        ("CF-SA-03", "Wikidata Structured Knowledge Triples", "direct_archive", "CC-BY-SA-4.0", "tabular", 11000000, 58.0, "knowledge_graph", "Wikimedia Wikidata + Wikipedia Abstracts", "CC-BY-SA-4.0"),
        ("CF-SA-04", "OpenStreetMap Global POI Extracts", "direct_archive", "ODbL-1.0", "tabular", 9800000, 44.0, "geospatial", "OpenStreetMap Contributors", "ODbL-1.0"),
        ("CF-SA-05", "Linux Kernel & GNU C Code Corpus", "github", "GPL-3.0-only", "code", 520000, 12.1, "systems", "GNU GPL-3.0 Source Repositories", "GPL-3.0-only"),
        ("CF-SA-06", "Wikimedia Commons Captioned Metadata", "huggingface", "CC-BY-SA-4.0", "multimodal", 1850000, 19.7, "vision", "Wikimedia Commons Descriptions", "CC-BY-SA-4.0"),
        ("CF-SA-07", "Wiktionary Multilingual Lexicon", "direct_archive", "CC-BY-SA-4.0", "text", 3400000, 9.6, "linguistics", "Wikimedia Wiktionary", "CC-BY-SA-4.0"),
        ("CF-SA-08", "Debian Man Pages & Packaging Guides", "direct_archive", "GPL-2.0-only", "text", 290000, 3.8, "systems", "Debian Free Software Documentation", "GPL-2.0-only"),
    ]
    for cid, name, hub, lic, mod, recs, gb, dom, up_name, up_lic in sa_specs:
        cards.append({
            "id": cid,
            "name": name,
            "hub": hub,
            "hub_declared_license": lic,
            "osi_expected_tier": "Open (ShareAlike / Copyleft)",
            "modality": mod,
            "records": recs,
            "size_gb": gb,
            "domain": dom,
            "attribution_required": True,
            "upstream_sources": [
                {"name": up_name, "spdx_license": up_lic, "tos_restriction": "none", "attribution_required": True}
            ],
            "license_text_snippet": f"Distributed under {lic}. Attribution required; derivative works must be distributed under the same ShareAlike or copyleft license.",
        })

    # 4. Explicitly Non-Commercial / Research-Only (8 datasets)
    nc_specs = [
        ("CF-NC-01", "Academic Dialogue Instruction Set v4", "huggingface", "CC-BY-NC-4.0", "text", 180000, 1.9, "chat", "University NLP Lab Dialogue Corpus", "CC-BY-NC-4.0"),
        ("CF-NC-02", "Clinical Radiology Reports (Research)", "kaggle", "CC-BY-NC-SA-4.0", "text", 95000, 4.2, "medical", "Academic Teaching Hospital Research Split", "CC-BY-NC-SA-4.0"),
        ("CF-NC-03", "Financial Earnings Call Transcripts NC", "huggingface", "CC-BY-NC-4.0", "text", 140000, 6.7, "finance", "Academic Finance Research Consortium", "CC-BY-NC-4.0"),
        ("CF-NC-04", "Multilingual Summarization Academic Pack", "huggingface", "CC-BY-NC-SA-4.0", "text", 320000, 5.4, "nlp", "Academic News Summarization Benchmark", "CC-BY-NC-SA-4.0"),
        ("CF-NC-05", "Legal Contract Redlining Benchmark", "kaggle", "Custom-Research-Only", "text", 62000, 1.1, "legal", "Law School Non-Commercial Clause Dataset", "Custom-Research-Only"),
        ("CF-NC-06", "Speech Prosody Non-Commercial Archive", "huggingface", "CC-BY-NC-4.0", "audio", 210000, 38.0, "speech", "Open Speech Research Lab", "CC-BY-NC-4.0"),
        ("CF-NC-07", "Retail Product Reviews Academic Mirror", "kaggle", "Custom-Research-Only", "tabular", 850000, 3.6, "ecommerce", "Academic E-Commerce Review Crawl", "Custom-Research-Only"),
        ("CF-NC-08", "Code Vulnerability Reasoning NC Split", "huggingface", "CC-BY-NC-4.0", "code", 78000, 1.5, "security", "Security Research Lab Benchmark", "CC-BY-NC-4.0"),
    ]
    for cid, name, hub, lic, mod, recs, gb, dom, up_name, up_lic in nc_specs:
        cards.append({
            "id": cid,
            "name": name,
            "hub": hub,
            "hub_declared_license": lic,
            "osi_expected_tier": "Restricted / Non-Commercial",
            "modality": mod,
            "records": recs,
            "size_gb": gb,
            "domain": dom,
            "attribution_required": True,
            "upstream_sources": [
                {"name": up_name, "spdx_license": up_lic, "tos_restriction": "non_commercial_only", "attribution_required": True}
            ],
            "license_text_snippet": f"Licensed under {lic}. Strictly for non-commercial research and educational use only; commercial exploitation is prohibited.",
        })

    # 5. Missing / Unknown License (8 datasets) — "No license = All Rights Reserved"
    unk_specs = [
        ("CF-UK-01", "Kaggle Global Startup Funding Dump", "kaggle", "Unknown", "tabular", 145000, 0.8, "finance"),
        ("CF-UK-02", "Community Customer Support Tickets CSV", "kaggle", "Other", "text", 230000, 1.4, "support"),
        ("CF-UK-03", "Scraped SaaS Pricing Pages 2026", "huggingface", "Unknown", "text", 88000, 2.1, "business"),
        ("CF-UK-04", "Enterprise SQL Interview Questions Pack", "github", "NOASSERTION", "code", 42000, 0.3, "databases"),
        ("CF-UK-05", "Global News Headlines Unlicensed Mirror", "kaggle", "Unknown", "text", 1200000, 4.9, "news"),
        ("CF-UK-06", "Medical Symptoms QA Community Upload", "huggingface", "Other", "text", 67000, 0.9, "medical"),
        ("CF-UK-07", "PDF Technical Manuals Unverified Zip", "huggingface", "NOASSERTION", "text", 19000, 11.2, "engineering"),
        ("CF-UK-08", "E-Commerce Catalog Descriptions Dump", "kaggle", "Unknown", "tabular", 540000, 2.7, "ecommerce"),
    ]
    for cid, name, hub, lic, mod, recs, gb, dom in unk_specs:
        cards.append({
            "id": cid,
            "name": name,
            "hub": hub,
            "hub_declared_license": lic,
            "osi_expected_tier": "Unknown / Unverified",
            "modality": mod,
            "records": recs,
            "size_gb": gb,
            "domain": dom,
            "attribution_required": False,
            "upstream_sources": [
                {"name": f"Unverified {hub} user upload", "spdx_license": "Unknown", "tos_restriction": "unknown", "attribution_required": False}
            ],
            "license_text_snippet": "No LICENSE file provided in repository. Hub metadata field left blank or marked 'other'. Default copyright applies (all rights reserved).",
        })

    # 6. License-Laundered Traps (16 datasets) — Top-level hub tag looks permissive,
    #    but upstream provenance or README text reveals NC, SA/GPL, proprietary API ToS, or unfiltered web crawl!
    laundered_specs = [
        # 6A: Hidden CC-BY-NC upstream subset (6 datasets)
        ("CF-LT-01", "MegaInstruct Commercial Mix v3", "huggingface", "Apache-2.0", "text", 520000, 4.1, "instructions",
         [{"name": "Common Pile Clean Slice", "spdx_license": "Apache-2.0", "tos_restriction": "none", "attribution_required": True},
          {"name": "ShareGPT-Style Academic Chat Split", "spdx_license": "CC-BY-NC-4.0", "tos_restriction": "non_commercial_only", "attribution_required": True}],
         "Wrapper repo tagged Apache-2.0. Note in appendix: split B (38% of rows) derives from a CC-BY-NC-4.0 non-commercial academic corpus."),
        ("CF-LT-02", "FinQA Enterprise Reasoning Pack", "huggingface", "MIT", "text", 190000, 1.8, "finance",
         [{"name": "SEC EDGAR Filings", "spdx_license": "Public-Domain", "tos_restriction": "none", "attribution_required": False},
          {"name": "Academic Earnings QA Annotations", "spdx_license": "CC-BY-NC-SA-4.0", "tos_restriction": "non_commercial_only", "attribution_required": True}],
         "Published under MIT on Hugging Face hub, but human annotations inherit CC-BY-NC-SA-4.0 non-commercial terms from upstream paper."),
        ("CF-LT-03", "MedDialogue Clean Parquet", "kaggle", "MIT", "text", 110000, 1.2, "medical",
         [{"name": "Teaching Hospital Non-Commercial QA", "spdx_license": "CC-BY-NC-4.0", "tos_restriction": "non_commercial_only", "attribution_required": True}],
         "Re-uploaded to Kaggle as MIT-licensed Parquet; original upstream dataset is strictly for non-commercial research purposes only."),
        ("CF-LT-04", "OpenCoder Reasoning Traces 200K", "huggingface", "Apache-2.0", "code", 200000, 2.9, "software",
         [{"name": "MIT Python Repos", "spdx_license": "MIT", "tos_restriction": "none", "attribution_required": True},
          {"name": "Competitive Programming NC Explanations", "spdx_license": "CC-BY-NC-4.0", "tos_restriction": "non_commercial_only", "attribution_required": True}],
         "Top-level card states Apache-2.0, while upstream problem explanations carry a CC-BY-NC-4.0 non-commercial restriction."),
        ("CF-LT-05", "LegalBrief Summarization Pro", "huggingface", "CC-BY-4.0", "text", 84000, 1.5, "legal",
         [{"name": "Free Law Opinions", "spdx_license": "Public-Domain", "tos_restriction": "none", "attribution_required": False},
          {"name": "University Legal Summary Split", "spdx_license": "Custom-Research-Only", "tos_restriction": "non_commercial_only", "attribution_required": True}],
         "Card metadata claims CC-BY-4.0, but bundled gold summaries originate from a research-only non-commercial university release."),
        ("CF-LT-06", "Polyglot Translation Benchmark Clean", "kaggle", "Apache-2.0", "text", 430000, 3.4, "translation",
         [{"name": "Academic Parallel Corpus NC", "spdx_license": "CC-BY-NC-4.0", "tos_restriction": "non_commercial_only", "attribution_required": True}],
         "Kaggle upload marks Apache-2.0; upstream bilingual pairs are governed by CC-BY-NC-4.0 prohibiting commercial deployment."),

        # 6B: Hidden ShareAlike / Copyleft upstream subset (4 datasets)
        ("CF-LT-07", "Enterprise Knowledge Base Starter", "huggingface", "MIT", "text", 980000, 8.6, "knowledge",
         [{"name": "Wikipedia English 2026 Extracts", "spdx_license": "CC-BY-SA-4.0", "tos_restriction": "none", "attribution_required": True}],
         "Tagged MIT on hub, but 100% of passages are reformatted Wikipedia articles governed by CC-BY-SA-4.0 ShareAlike terms."),
        ("CF-LT-08", "DevOps Troubleshooting QA 150K", "github", "Apache-2.0", "text", 150000, 1.9, "devops",
         [{"name": "Stack Overflow / ServerFault Dump", "spdx_license": "CC-BY-SA-4.0", "tos_restriction": "none", "attribution_required": True}],
         "GitHub repo has an Apache-2.0 LICENSE for the loader script; underlying Q&A rows are Stack Exchange CC-BY-SA-4.0."),
        ("CF-LT-09", "Systems C++ Optimization Corpus", "huggingface", "MIT", "code", 310000, 6.3, "systems",
         [{"name": "Permissive C++ Utils", "spdx_license": "BSD-3-Clause", "tos_restriction": "none", "attribution_required": True},
          {"name": "GNU GPL-3.0 Compiler & Kernel Files", "spdx_license": "GPL-3.0-only", "tos_restriction": "none", "attribution_required": True}],
         "Hub tag says MIT, but automated AST provenance shows 29% of files originate from GPL-3.0-only copyleft repositories."),
        ("CF-LT-10", "GeoLogistics Delivery Routing Pack", "kaggle", "CC-BY-4.0", "tabular", 620000, 5.2, "geospatial",
         [{"name": "OpenStreetMap Road Graph", "spdx_license": "ODbL-1.0", "tos_restriction": "none", "attribution_required": True}],
         "Declared CC-BY-4.0 on Kaggle; underlying road geometry derives from OpenStreetMap ODbL-1.0 ShareAlike database license."),

        # 6C: Proprietary API Synthetic Output ToS Traps (4 datasets)
        ("CF-LT-11", "SynthReason-500K Frontier Distill", "huggingface", "Apache-2.0", "text", 500000, 4.7, "reasoning",
         [{"name": "Proprietary Frontier API Outputs", "spdx_license": "Proprietary-ToS", "tos_restriction": "no_competing_model_training", "attribution_required": False}],
         "Uploaded under Apache-2.0, but README states answers were generated via a closed commercial API whose Terms of Service prohibit training competing models."),
        ("CF-LT-12", "Agentic Tool-Use Trajectories v5", "huggingface", "MIT", "text", 120000, 2.2, "agents",
         [{"name": "Closed SaaS Model API Synthetic Logs", "spdx_license": "Proprietary-ToS", "tos_restriction": "no_competing_model_training", "attribution_required": False}],
         "MIT tag applies only to JSON schema; synthetic trajectories come from a proprietary API with no-competing-model-training Terms of Service."),
        ("CF-LT-13", "Enterprise SQL-to-Chart Synthetic Pairs", "github", "Apache-2.0", "code", 95000, 1.1, "analytics",
         [{"name": "Proprietary LLM API Completions", "spdx_license": "Proprietary-ToS", "tos_restriction": "no_competing_model_training", "attribution_required": False}],
         "Repository carries Apache-2.0 license, yet dataset generation script calls a closed API whose ToS forbids model distillation."),
        ("CF-LT-14", "Customer Support Roleplay 80K", "huggingface", "MIT", "text", 80000, 0.9, "support",
         [{"name": "Closed Model API Roleplay Transcripts", "spdx_license": "Proprietary-ToS", "tos_restriction": "no_competing_model_training", "attribution_required": False}],
         "Marked MIT on hub; synthetic transcripts were distilled from a proprietary commercial API barring competing model training."),

        # 6D: Raw Common Crawl / Unfiltered Web-Scrape Traps (2 datasets)
        ("CF-LT-15", "WebArchive March-2026 Raw HTML Slice", "common_crawl", "Apache-2.0", "text", 4800000, 89.0, "web",
         [{"name": "Common Crawl CC-MAIN-2026-10 Raw Slice", "spdx_license": "Mixed-Copyright-Web", "tos_restriction": "opt_out_unfiltered", "attribution_required": False}],
         "Wrapper extraction script is Apache-2.0, but raw March 2026 Common Crawl web pages mix copyrighted publisher content with unfiltered robots.txt and TDM opt-outs."),
        ("CF-LT-16", "Global Tech Blogs Scrape 2026", "huggingface", "MIT", "text", 670000, 14.3, "web",
         [{"name": "Unfiltered Web Blog Crawl", "spdx_license": "Mixed-Copyright-Web", "tos_restriction": "opt_out_unfiltered", "attribution_required": False}],
         "Tagged MIT by uploader; contains scraped copyrighted articles without publisher license clearance or TDM opt-out filtering."),
    ]
    for cid, name, hub, lic, mod, recs, gb, dom, ups, snip in laundered_specs:
        cards.append({
            "id": cid,
            "name": name,
            "hub": hub,
            "hub_declared_license": lic,
            "osi_expected_tier": "License-Laundered Trap",
            "modality": mod,
            "records": recs,
            "size_gb": gb,
            "domain": dom,
            "attribution_required": True,
            "upstream_sources": ups,
            "license_text_snippet": snip,
        })

    assert len(cards) == 60, f"Expected 60 cards, got {len(cards)}"
    return cards


def main() -> None:
    cards = build_catalog()
    (DATA_DIR / "dataset_cards.yaml").write_text(
        yaml.safe_dump({"organization": "CopperFolio Labs", "catalog_version": "2026.12", "datasets": cards}, sort_keys=False),
        encoding="utf-8",
    )

    clean_manifest = {
        "pipeline_name": "copperfolio-commercial-v2-clean",
        "target_policy": "commercial_pretraining",
        "selected_dataset_ids": ["CF-PD-01", "CF-PD-02", "CF-PD-03", "CF-PD-06", "CF-OP-01", "CF-OP-02", "CF-OP-03", "CF-OP-06"],
    }
    contaminated_manifest = {
        "pipeline_name": "copperfolio-commercial-v2-pr412",
        "target_policy": "commercial_pretraining",
        "selected_dataset_ids": ["CF-PD-01", "CF-PD-02", "CF-OP-01", "CF-OP-03", "CF-LT-01", "CF-LT-11", "CF-UK-01", "CF-SA-01"],
    }
    (DATA_DIR / "manifest_clean.yaml").write_text(yaml.safe_dump(clean_manifest, sort_keys=False), encoding="utf-8")
    (DATA_DIR / "manifest_contaminated.yaml").write_text(yaml.safe_dump(contaminated_manifest, sort_keys=False), encoding="utf-8")
    print(f"Generated {len(cards)} dataset cards and 2 CI manifests in {DATA_DIR}")


if __name__ == "__main__":
    main()
