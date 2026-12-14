"""Generate the fictional Juniper Ridge Pet Supply support tickets (all synthetic).

Writes:
  tickets_pool.csv   600 logged tickets with the old helpdesk dropdown tag (legacy_tag); this is the training pool
  holdout_gold.csv   200 separate tickets with carefully checked gold labels; never used for training
  answer_key.csv     the true label of every pool ticket. It exists only because the data is synthetic:
                     we use it to score our cleaning and to stand in for a human reviewer.
"""
import csv, random, pathlib

LABELS = ["refund_request", "shipping_delay", "damaged_item", "subscription_change", "product_question"]
HERE = pathlib.Path(__file__).parent

PETS = ["dog", "puppy", "cat", "kitten", "rabbit", "parrot", "guinea pig", "senior dog", "two cats", "hamster"]
NAMES = ["Biscuit", "Miso", "Pepper", "Luna", "Otis", "Juniper", "Mochi", "Rocket", "Hazel", "Pickles", "Waffles", "Clover"]
FOOD = ["salmon kibble", "grain-free dog food", "wet food variety pack", "timothy hay", "bird seed mix", "training treats", "dental chews", "fish oil supplement"]
GEAR = ["chew toys", "cat tree", "orthopedic dog bed", "flea collar", "harness", "scratching post", "water fountain", "pet carrier"]
PRODUCTS = FOOD + GEAR + ["clumping cat litter"]

OPEN = ["Hi,", "Hello,", "Hey there,", "Good morning,", "Hi team,", "", "", "Hello Juniper Ridge,", "hi"]
CLOSE = ["Thanks!", "Thank you.", "Cheers", "Thanks in advance", "", "", "Please help.", "thx", "Appreciate it."]

T = {
 "refund_request": [
  "I changed my mind about the {p} and want my money back.",
  "I was charged twice for order {o}. Please refund the extra charge.",
  "Can I return the unopened {f}? My {pet} won't eat it and I'd like a refund.",
  "Please refund order {o}, I ordered the wrong size {p} by mistake.",
  "My card shows a charge for {o} that I already cancelled before it shipped. Refund please.",
  "{n} is allergic so we can't use the {f}. How do I get a refund?",
  "I returned the {p} two weeks ago and still have not seen the refund.",
  "the promo code didnt apply on {o}, i want the difference back",
  "Found the {p} cheaper and I'd like to cancel and get refunded for {o}.",
 ],
 "shipping_delay": [
  "Where is my order {o}? It was supposed to arrive {d}.",
  "Tracking for {o} hasn't moved in five days.",
  "My {f} still hasn't shown up and we're almost out. Any update on {o}?",
  "The courier says delivered but nothing is at my door. Order {o}.",
  "Order {o} says 'label created' since {d}. Is it actually shipped?",
  "When will the {p} ship? I ordered it {d}.",
  "Still waiting on {o}, {n} has run out of food",
  "is {o} lost? its been ages",
  "Expected delivery was {d} and still nothing. Please check {o}.",
 ],
 "damaged_item": [
  "The {f} arrived with the bag ripped open and spilled everywhere.",
  "Box for {o} was crushed and the {g} is broken.",
  "I received the wrong item, a {p2} instead of the {p}.",
  "The {g} arrived broken. A piece snapped right off.",
  "My {f} came split open and spilled all over the box. Order {o}.",
  "Half the cans in the wet food variety pack are dented and one was open.",
  "the {f} smells off and the seal was broken when it got here",
  "Got the {g} today but it is torn and coming apart.",
  "Order {o} came with a {p2}, not what I ordered.",
 ],
 "subscription_change": [
  "Please pause my autoship until next month.",
  "Can you change my {f} autoship from every 4 weeks to every 6 weeks?",
  "I want to skip the next autoship delivery of {f}.",
  "Please cancel my autoship subscription, we're moving.",
  "How do I swap the {p} in my autoship for the {p2}?",
  "Move my next autoship date to {d} please.",
  "We have too much {f} piling up, can you space out my deliveries",
  "Stop the repeat delivery for {n}'s {f}, we switched brands.",
  "add a {p2} to my recurring order going forward",
 ],
 "product_question": [
  "Is the {p} safe for a {pet}?",
  "Does the {f} contain chicken? {n} has a sensitive stomach.",
  "What size {g} would fit a 30 kilo dog?",
  "How many calories are in a cup of the {f}?",
  "Is the {p} made in Canada?",
  "Can a {pet} use the {p} or is it only for adults?",
  "how long does an opened bag of {f} stay fresh",
  "Is the {g} machine washable?",
  "What's the difference between the {p} and the {p2}?",
 ],
}

# second sentences that make a ticket harder (they mention another intent, but the label stays the root problem)
AMBIG = {
 "damaged_item": ["I'd like a refund for it.", "Can I get my money back?", "Please send a replacement or refund me."],
 "shipping_delay": ["If it doesn't come by Friday I want a refund.", "Should I just cancel?"],
 "subscription_change": ["Also, will I get refunded for the last box?", "I don't need the next delivery."],
 "product_question": ["If not, I'll return it.", "Thinking of adding it to my autoship."],
 "refund_request": ["The box arrived fine, I just don't need it.", "Nothing wrong with it."],
}
TYPO = [("receive", "recieve"), ("the ", "teh "), ("delivery", "delivry"), ("please", "pls"), ("order", "ordr")]

def ticket(rng, label, styles):
    p, p2 = rng.sample(PRODUCTS, 2)
    s = rng.choice(styles[label]).format(p=p, p2=p2, f=rng.choice(FOOD), g=rng.choice(GEAR), pet=rng.choice(PETS), n=rng.choice(NAMES),
                                       o=f"JR-{rng.randint(10000, 99999)}", d=rng.choice(["on Monday", "last Tuesday", "May 12", "two weeks ago", "yesterday", "the 3rd"]))
    if rng.random() < 0.35 and label in AMBIG:
        s += " " + rng.choice(AMBIG[label])
    if rng.random() < 0.25:
        s = f"{rng.choice(NAMES)} the {rng.choice(PETS)} says hi. " + s if rng.random() < 0.3 else s
    if rng.random() < 0.2:
        a, b = rng.choice(TYPO); s = s.replace(a, b, 1)
    if rng.random() < 0.15:
        s = s.lower()
    return " ".join(x for x in [rng.choice(OPEN), s, rng.choice(CLOSE)] if x).strip()

def legacy(rng, text, label):
    """The old helpdesk dropdown, picked by busy agents: systematic confusions plus random slips."""
    t = text.lower()
    if label == "damaged_item" and ("refund" in t or "money back" in t) and rng.random() < 0.6: return "refund_request"
    if label == "subscription_change" and ("cancel" in t or "refund" in t) and rng.random() < 0.5: return "refund_request"
    if label == "shipping_delay" and "refund" in t and rng.random() < 0.4: return "refund_request"
    if rng.random() < 0.10: return rng.choice([l for l in LABELS if l != label])
    return label

def main():
    rng = random.Random(46)
    # pool: realistic imbalance, subscription_change is rare
    weights = {"refund_request": .27, "shipping_delay": .27, "damaged_item": .22, "subscription_change": .06, "product_question": .18}
    # templates are split: holdout uses all templates, but we hold back one template per class from the pool
    pool_styles = {k: v[:-1] for k, v in T.items()}
    pool, key = [], []
    for i in range(600):
        lab = rng.choices(list(weights), weights=list(weights.values()))[0]
        txt = ticket(rng, lab, pool_styles)
        pool.append(dict(ticket_id=f"T{i+1:04d}", customer_id=f"C{rng.randint(1, 420):04d}", text=txt, legacy_tag=legacy(rng, txt, lab)))
        key.append(dict(ticket_id=f"T{i+1:04d}", true_label=lab))
    # customers who sent the same message twice (exact duplicates)
    for j in rng.sample(range(600), 24):
        d = dict(pool[j]); d["ticket_id"] = f"T{len(pool)+1:04d}"; pool.append(d); key.append(dict(ticket_id=d["ticket_id"], true_label=key[j]["true_label"]))
    hrng = random.Random(4646)
    hold = []
    for lab in LABELS:
        for k in range(40):
            hold.append(dict(ticket_id=f"H{len(hold)+1:04d}", text=ticket(hrng, lab, T), gold_label=lab))
    hrng.shuffle(hold)
    # contamination: a few holdout tickets were forwarded into the pool by a support lead
    for h in hrng.sample(hold, 8):
        pool.append(dict(ticket_id=f"T{len(pool)+1:04d}", customer_id=f"C{hrng.randint(1, 420):04d}", text=h["text"], legacy_tag=h["gold_label"]))
        key.append(dict(ticket_id=pool[-1]["ticket_id"], true_label=h["gold_label"]))
    for name, rows in [("tickets_pool.csv", pool), ("holdout_gold.csv", hold), ("answer_key.csv", key)]:
        with open(HERE / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(f"pool {len(pool)} tickets, holdout {len(hold)} gold tickets")

if __name__ == "__main__":
    main()
