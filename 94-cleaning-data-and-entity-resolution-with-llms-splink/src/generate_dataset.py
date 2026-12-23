"""Generate a realistic dirty B2B supplier registry for HarborForge Industrial Supply.

Produces:
- data/ground_truth_entities.csv (90 canonical industrial suppliers)
- data/dirty_suppliers.csv (240 messy source records across 4 upstream systems)
- data/dataset_summary.json
"""
from __future__ import annotations

import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

SEED = 9402
rng = random.Random(SEED)

CITIES = [
    ("Chicago", "IL", "606"),
    ("Houston", "TX", "770"),
    ("Cleveland", "OH", "441"),
    ("Detroit", "MI", "482"),
    ("Pittsburgh", "PA", "152"),
    ("Newark", "NJ", "071"),
    ("Columbus", "OH", "432"),
    ("Milwaukee", "WI", "532"),
    ("Charlotte", "NC", "282"),
    ("Seattle", "WA", "981"),
    ("Phoenix", "AZ", "850"),
    ("Dallas", "TX", "752"),
]

PREFIXES = [
    "Apex", "Midwest", "Great Lakes", "Tri-State", "Keystone", "Ironclad",
    "Cascade", "Redwood", "Bayside", "Vanguard", "Summit", "Crestline",
    "Northstar", "Heartland", "Silverline", "Bluewater", "Steelworks", "Oakridge",
    "Cinderblock", "Forgepoint", "Riverbend", "Clearview", "Stonebridge", "Copperhead",
    "Pinnacle", "Broadleaf", "Granite", "Highland", "Meridian", "Lakeshore",
    "Foundry", "Anvil", "Cobalt", "Titan", "Falcon", "Vector",
    "Stratos", "Beacon", "Monarch", "Delta", "Bridgeport", "Kestrel",
    "Brimstone", "Cedarbrook", "Fairway", "Millbrook", "Sandstone", "Westgate",
    "Eastport", "Southwind", "Northtech", "Crossroads", "Ridgeway", "Timberline",
    "Allied", "United", "Continental", "Pacific", "Atlantic", "Sterling",
]

NOUNS = [
    "Hydraulics", "Bearings", "Fasteners", "Valve Supply", "Pneumatics",
    "Seals & Gaskets", "Metalworks", "Automation", "Tooling", "Abrasives",
    "Couplings", "Pumps & Motors", "Logistics", "Packaging", "Safety Gear",
    "Filtration", "Sensors", "Controls", "Welding Supply", "Machining",
]

SUFFIXES = ["LLC", "Inc.", "Corp.", "Co.", "Industries LLC", "Supply Co."]
STREET_NAMES = [
    "Industrial Pkwy", "Commerce Blvd", "Manufacturing Dr", "Harbor Ave",
    "Foundry Way", "Steel Mill Rd", "Logistics Ln", "Freightway St",
    "Enterprise Blvd", "Railroad Ave", "Dockside Dr", "Millworks Rd",
]
SOURCES = ["erp_sap", "procurement_portal", "ap_invoices", "field_spreadsheets"]

# 14 explicit hard-negative lookalike pairs (28 distinct canonical entities in same city & zip)
LOOKALIKE_PAIRS = [
    ("Apex Hydraulics LLC", "Apex Hydraulic Seals Inc.", 0),
    ("Midwest Valve Supply Co.", "Midwest Valve & Pump Corp.", 0),
    ("Great Lakes Bearing Co.", "Great Lakes Bearing & Chain LLC", 2),
    ("Tri-State Fasteners Inc.", "Tri-State Fastener & Bolt LLC", 5),
    ("Keystone Pneumatics Corp.", "Keystone Pneumatic Tools Inc.", 4),
    ("Cascade Automation LLC", "Cascade Automation Controls Inc.", 9),
    ("Heartland Metalworks Co.", "Heartland Metal Finishing LLC", 6),
    ("Steelworks Filtration Inc.", "Steelworks Filter Supply Co.", 3),
    ("Bayside Safety Gear LLC", "Bayside Safety Equipment Inc.", 1),
    ("Summit Packaging Corp.", "Summit Packaging & Freight LLC", 11),
    ("Northstar Tooling Inc.", "Northstar Tool & Die Co.", 7),
    ("Meridian Sensors LLC", "Meridian Sensor Systems Inc.", 8),
    ("Vanguard Couplings Corp.", "Vanguard Coupling & Drive LLC", 10),
    ("Ironclad Abrasives Inc.", "Ironclad Abrasive Systems Co.", 1),
]


def make_acronym(name: str) -> str:
    words = [w for w in re.split(r"[\s&\-]+", name) if w and w.lower() not in {"llc", "inc", "inc.", "corp", "corp.", "co", "co.", "the"}]
    if len(words) >= 3:
        return "".join(w[0].upper() for w in words[:3]) + " " + words[-1]
    if len(words) == 2:
        return words[0][:3].upper() + "-" + words[1][:4] + " Ind."
    return name


def typo_word(word: str) -> str:
    if len(word) < 5:
        return word
    idx = rng.randint(1, len(word) - 3)
    mode = rng.choice(["swap", "drop", "double"])
    if mode == "swap":
        return word[:idx] + word[idx + 1] + word[idx] + word[idx + 2:]
    if mode == "drop":
        return word[:idx] + word[idx + 1:]
    return word[:idx] + word[idx] + word[idx:]


def corrupt_name(canonical: str, level: str) -> str:
    name = canonical
    if level == "clean":
        return name
    if level == "suffix":
        name = re.sub(r"\b(LLC|Inc\.|Corp\.|Co\.|Industries LLC|Supply Co\.)\b", "", name).strip(" ,.")
        alt = rng.choice(["", " Incorporated", " L.L.C.", " Corporation", " Company", " Co"])
        return (name + alt).strip()
    if level == "typo":
        parts = name.split()
        target = rng.randint(0, max(0, len(parts) - 2))
        parts[target] = typo_word(parts[target])
        return " ".join(parts)
    if level == "dba":
        short = re.sub(r"\b(LLC|Inc\.|Corp\.|Co\.)\b", "", name).strip(" ,.")
        style = rng.choice(["acronym", "dba_tag", "abbrev"])
        if style == "acronym":
            return make_acronym(short)
        if style == "dba_tag":
            toks = short.split()
            return f"{toks[0]} Ind. ({' '.join(toks[1:])})" if len(toks) > 1 else short
        return (
            short.replace("Supply", "Sply")
            .replace("Hydraulics", "Hydr.")
            .replace("Manufacturing", "Mfg")
            .replace("Automation", "Auto.")
            .replace("Fasteners", "Fast.")
            .replace("Bearings", "Brgs")
        )
    return name


def corrupt_address(street: str, hard: bool) -> str:
    s = street
    repl = [
        ("Pkwy", "Parkway"), ("Blvd", "Boulevard"), ("Dr", "Drive"),
        ("Ave", "Avenue"), ("Rd", "Road"), ("Ln", "Lane"), ("St", "Street"),
        ("Suite ", "#"), ("Ste ", "Unit "),
    ]
    for a, b in repl:
        if a in s and rng.random() < 0.65:
            s = s.replace(a, b)
    if hard and rng.random() < 0.50:
        m = re.match(r"^(\d{3,5})(.*)$", s)
        if m:
            num, rest = m.group(1), m.group(2)
            num = num[0] + num[2] + num[1] + num[3:] if len(num) >= 4 else num
            s = num + rest
    return s


def corrupt_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    return rng.choice([
        f"({digits[:3]}) {digits[3:6]}-{digits[6:]}",
        f"{digits[:3]}.{digits[3:6]}.{digits[6:]}",
        f"+1-{digits[:3]}-{digits[3:6]}-{digits[6:]}",
        digits,
    ])


def main():
    entities = []
    eid = 1

    # First 28 entities: 14 hard-negative lookalike pairs in the same city & zip (some even share an industrial park street)
    for pair_idx, (name_a, name_b, city_idx) in enumerate(LOOKALIKE_PAIRS):
        city, state, zip_pfx = CITIES[city_idx]
        shared_zip = f"{zip_pfx}{rng.randint(10, 49)}"
        shared_park = f"{rng.randint(1000, 4900)} {STREET_NAMES[pair_idx % len(STREET_NAMES)]}"
        for sub_idx, nm in enumerate((name_a, name_b)):
            if pair_idx < 6:
                # Share the same industrial park address with different suite numbers!
                street = f"{shared_park} Suite {100 + sub_idx * 250}"
            else:
                street = f"{rng.randint(100, 9850)} {rng.choice(STREET_NAMES)}"
            slug = re.sub(r"[^a-z0-9]+", "", nm.lower().split()[0] + nm.lower().split()[1])[:16]
            domain = f"{slug}{eid}.com"
            area = rng.choice(["312", "713", "216", "313", "412", "973", "614", "414", "704", "206", "602", "214"])
            phone = f"{area}-{rng.randint(200, 999)}-{rng.randint(1000, 9999)}"
            tax4 = f"{rng.randint(1000, 9999)}"
            entities.append({
                "true_entity_id": f"ENT-{eid:03d}",
                "canonical_name": nm,
                "street_address": street,
                "city": city,
                "state": state,
                "postal_code": shared_zip,
                "phone": phone,
                "email_domain": domain,
                "tax_id_last4": tax4,
                "is_lookalike": True,
            })
            eid += 1

    # Remaining 62 canonical entities (total = 90)
    used_names = {e["canonical_name"] for e in entities}
    while len(entities) < 90:
        nm = f"{rng.choice(PREFIXES)} {rng.choice(NOUNS)} {rng.choice(SUFFIXES)}"
        if nm in used_names:
            continue
        used_names.add(nm)
        city, state, zip_pfx = rng.choice(CITIES)
        postal = f"{zip_pfx}{rng.randint(10, 99)}"
        num = rng.randint(100, 9850)
        st_name = rng.choice(STREET_NAMES)
        suite = f" Ste {rng.randint(100, 490)}" if rng.random() < 0.45 else ""
        slug = re.sub(r"[^a-z0-9]+", "", nm.lower())[:14]
        domain = f"{slug}.com"
        area = rng.choice(["312", "713", "216", "313", "412", "973", "614", "414", "704", "206", "602", "214"])
        phone = f"{area}-{rng.randint(200, 999)}-{rng.randint(1000, 9999)}"
        tax4 = f"{rng.randint(1000, 9999)}"
        entities.append({
            "true_entity_id": f"ENT-{eid:03d}",
            "canonical_name": nm,
            "street_address": f"{num} {st_name}{suite}",
            "city": city,
            "state": state,
            "postal_code": postal,
            "phone": phone,
            "email_domain": domain,
            "tax_id_last4": tax4,
            "is_lookalike": False,
        })
        eid += 1

    # 60 entities get 3 records (180) + 30 entities get 2 records (60) => 240 records total
    counts = [3] * 60 + [2] * 30
    rng.shuffle(counts)

    records = []
    rec_num = 1
    for ent, cnt in zip(entities, counts):
        chosen_sources = rng.sample(SOURCES, k=cnt)
        # Put erp_sap first if selected
        if "erp_sap" in chosen_sources:
            chosen_sources.remove("erp_sap")
            chosen_sources.insert(0, "erp_sap")

        for idx, src in enumerate(chosen_sources):
            is_first = (idx == 0)
            if is_first:
                level = rng.choice(["clean", "clean", "suffix"])
                hard = False
            else:
                level = rng.choices(["suffix", "typo", "dba", "clean"], weights=[0.28, 0.30, 0.34, 0.08])[0]
                hard = level in ("typo", "dba")

            cname = corrupt_name(ent["canonical_name"], level)

            # Higher realistic missingness on AP invoices & field spreadsheets (creates genuine gray-zone ambiguity!)
            sparse = src in ("ap_invoices", "field_spreadsheets") and not is_first
            street = "" if (not is_first and rng.random() < (0.28 if sparse else 0.10)) else corrupt_address(ent["street_address"], hard)
            phone = "" if (not is_first and rng.random() < (0.55 if sparse else 0.25)) else corrupt_phone(ent["phone"])
            domain = "" if (not is_first and rng.random() < (0.58 if sparse else 0.22)) else ent["email_domain"]
            tax4 = "" if (not is_first and rng.random() < (0.62 if sparse else 0.20)) else ent["tax_id_last4"]
            postal = ent["postal_code"]
            if not is_first and rng.random() < 0.08:
                postal = postal[:-1] + str((int(postal[-1]) + 1) % 10)

            day = rng.randint(1, 28)
            month = rng.randint(1, 11) if src != "erp_sap" else rng.randint(9, 12)
            records.append({
                "record_id": f"REC-{rec_num:04d}",
                "source_system": src,
                "source_updated_at": f"2026-{month:02d}-{day:02d}",
                "company_name": cname,
                "street_address": street,
                "city": ent["city"],
                "state": ent["state"],
                "postal_code": postal,
                "phone": phone,
                "email_domain": domain,
                "tax_id_last4": tax4,
                "corruption_type": level,
                "true_entity_id": ent["true_entity_id"],
            })
            rec_num += 1

    rng.shuffle(records)

    with (DATA_DIR / "ground_truth_entities.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(entities[0].keys()))
        w.writeheader()
        w.writerows(entities)

    with (DATA_DIR / "dirty_suppliers.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        w.writeheader()
        w.writerows(records)

    ent_counts = Counter(r["true_entity_id"] for r in records)
    true_pairs = sum(c * (c - 1) // 2 for c in ent_counts.values())
    total_pairs = len(records) * (len(records) - 1) // 2

    summary = {
        "company": "HarborForge Industrial Supply",
        "total_records": len(records),
        "ground_truth_entities": len(entities),
        "lookalike_pairs": len(LOOKALIKE_PAIRS),
        "total_candidate_pairs_all": total_pairs,
        "true_positive_pairs": true_pairs,
        "null_rates": {
            col: round(sum(1 for r in records if not r[col]) / len(records) * 100, 1)
            for col in ["street_address", "phone", "email_domain", "tax_id_last4"]
        },
        "corruption_breakdown": dict(Counter(r["corruption_type"] for r in records)),
    }
    (DATA_DIR / "dataset_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
