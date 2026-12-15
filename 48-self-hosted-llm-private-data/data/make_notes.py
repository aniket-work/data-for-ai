"""Makes synthetic physiotherapy intake notes for Brindlecove Physiotherapy (a fictional clinic).

Every person, phone, email, address and health number here is invented.
Phones use the 555-01xx range, emails use example.com / example.org.
Each note keeps its gold list of personal details, so we can score any redaction method.
"""
import json, random
from pathlib import Path

random.seed(48)
FIRST = ["Maya", "Tobias", "Ines", "Darnell", "Priya", "Ewan", "Lucia", "Kofi", "Hana", "Rowan",
         "Zara", "Mateo", "Elodie", "Farid", "Greta", "Jonah", "Amara", "Silas", "Noor", "Callum",
         "Ingrid", "Tariq", "Odette", "Bram"]
LAST = ["Okafor", "Lindqvist", "Marchetti", "Abernathy", "Ramaswamy", "Doyle", "Ferreira", "Mensah",
        "Takeda", "Whitlock", "Haddad", "Castellano", "Brouwer", "Nakamura", "Osei", "Fairbanks",
        "Kowalczyk", "Delacroix", "Moreau", "Vasquez", "Thornbury", "Achterberg"]
STREETS = ["Larkfield Rd", "Copperbeech Ave", "Millrace Lane", "Heronsgate St", "Quarry Hill Dr",
           "Tannery Row", "Bellwether Cres", "Orchard Vale Way"]
TOWNS = ["Brindlecove", "Ashmere", "Fennick Falls", "Westharrow"]
COMPLAINTS = ["lower back pain after lifting boxes", "right knee pain on stairs", "stiff left shoulder",
              "neck pain from desk work", "ankle sprain from a soccer game", "tennis elbow",
              "hip pain when running", "wrist pain after a fall"]
PLANS = ["3x12 bridges daily", "2x15 heel raises", "10 min walk twice a day", "3x10 wall slides",
         "band rows 3x12", "ice 15 min after exercise"]

def phone():
    return random.choice(["416", "905", "647"]) + "-555-01" + f"{random.randint(0, 99):02d}"

def dob():
    y, m, d = random.randint(1950, 2004), random.randint(1, 12), random.randint(1, 28)
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return random.choice([f"{y}-{m:02d}-{d:02d}", f"{d} {months[m-1]} {y}", f"{m:02d}/{d:02d}/{y}"])

def health_id():
    return f"{random.randint(1000, 9999)}-{random.randint(100, 999)}-{random.randint(100, 999)}-" + \
        random.choice("ABCDEFGHJK") + random.choice("LMNPRSTVWX")

def visit_date():
    return f"2026-{random.randint(10, 12):02d}-{random.randint(1, 28):02d}"

def make_note(i):
    fn, ln = random.choice(FIRST), random.choice(LAST)
    name = f"{fn} {ln}"
    ph, em = phone(), f"{fn.lower()}.{ln.lower()}{random.randint(1, 99)}@" + random.choice(["example.com", "example.org"])
    addr = f"{random.randint(2, 980)} {random.choice(STREETS)}, {random.choice(TOWNS)}"
    hid, d = health_id(), dob()
    ec_fn, ec_ln = random.choice([f for f in FIRST if f != fn]), random.choice([l for l in LAST if l != ln])
    ec_name, ec_phone = f"{ec_fn} {ec_ln}", phone()
    c, plan, vd = random.choice(COMPLAINTS), random.choice(PLANS), visit_date()
    inv, pain, room = f"INV-{random.randint(40000, 49999)}", random.randint(3, 9), random.randint(1, 6)
    gold = [("NAME", name), ("PHONE", ph), ("EMAIL", em), ("ADDRESS", addr), ("HEALTH_ID", hid), ("DOB", d)]
    style = i % 4
    if style == 0:
        text = (f"Intake {vd}, room {room}. {name} (DOB {d}) presents with {c}. Pain {pain}/10. "
                f"Lives at {addr}. Cell {ph}, email {em}. Health card {hid}. "
                f"Emergency contact: {ec_name} at {ec_phone}. Plan: {plan}. Billing {inv}.")
        gold += [("NAME", ec_name), ("PHONE", ec_phone)]
    elif style == 1:
        text = (f"pt {fn.lower()} {ln.lower()} called from {ph} about {c}. born {d}. "
                f"{fn} says it started two weeks ago. home addr {addr}. HC# {hid}. "
                f"send exercise sheet to {em}. next visit {vd}, pain {pain}/10, {plan}. {inv}")
        gold = [("NAME", f"{fn.lower()} {ln.lower()}"), ("NAME", fn)] + gold[1:]
    elif style == 2:
        text = (f"Referral note. Patient: {ln}, {fn}. Date of birth: {d}. Health number {hid}. "
                f"Address on file: {addr}. Contact {em} / {ph}. Complaint: {c}, pain {pain}/10. "
                f"Seen {vd} in room {room}. Home program: {plan}. Invoice {inv} paid.")
        gold = [("NAME", f"{ln}, {fn}")] + gold[1:]
    else:
        text = (f"Follow-up {vd}. {fn} reports {c} is better, pain down to {pain}/10. "
                f"{fn}'s partner {ec_name} drove them in. Updated phone {ph} and email {em}; "
                f"moved to {addr}. Card {hid}, DOB {d}. Continue {plan}. {inv}.")
        gold = [("NAME", fn), ("NAME", ec_name)] + gold[1:]
    traps = [vd, inv, f"{pain}/10", plan]
    return {"id": f"N{i+1:02d}", "text": text, "gold": [{"type": t, "text": s} for t, s in gold], "not_pii": traps}

if __name__ == "__main__":
    out = Path(__file__).parent / "intake_notes.jsonl"
    notes = [make_note(i) for i in range(40)]
    out.write_text("".join(json.dumps(n) + "\n" for n in notes))
    print(f"wrote {len(notes)} synthetic notes to {out.name}")
