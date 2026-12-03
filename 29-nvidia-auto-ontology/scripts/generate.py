#!/usr/bin/env python3
"""Generate the fictional Copperkettle Coffee Co. database (deterministic). Writes data/schema.sql and data/seed.sql."""
import random, datetime as dt, os
random.seed(2910)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"); os.makedirs(OUT, exist_ok=True)
products = [("CK-ETH-250","Ethiopia Yirgacheffe 250g","Single Origin","Light",16.0),("CK-COL-250","Colombia Huila 250g","Single Origin","Medium",14.5),
 ("CK-SUM-250","Sumatra Mandheling 250g","Single Origin","Dark",15.0),("CK-HSE-1KG","House Blend 1kg","Blend","Medium",38.0),
 ("CK-ESP-500","Espresso Roast 500g","Blend","Dark",22.0),("CK-DEC-250","Decaf Swiss Water 250g","Single Origin","Medium",17.0),
 ("CK-GRD-001","Burr Grinder Compact","Gear","",89.0),("CK-KET-001","Gooseneck Kettle","Gear","",64.0)]
regions = ["Ontario","Quebec","British Columbia","Alberta","Nova Scotia"]
tax = {"Ontario":.13,"Quebec":.14975,"British Columbia":.12,"Alberta":.05,"Nova Scotia":.15}
first = "Ava Noah Mia Liam Zoe Eli Ivy Leo Ada Max Uma Kai Eve Sam Amy Ben Ana Raj Mei Tom".split()
last = "Singh Tremblay Chen Martin Roy Wilson Patel Brown Lee Gagnon Walker Young Clark Scott King Wong Hall Adams".split()
today = dt.date(2026,11,25)
customers=[]; subs=[]; orders=[]; lines=[]; refunds=[]
oid=lid=sid=rid=0
for cid in range(1,701):
    signup = dt.date(2025,6,1)+dt.timedelta(days=random.randint(0,520))
    if signup>dt.date(2026,11,10): signup=dt.date(2026,11,10)
    region=random.choice(regions)
    # legacy flag: set to true at signup by the old CRM and never cleared (the semantic trap)
    customers.append((cid,f"{random.choice(first)} {random.choice(last)}",region,signup,True))
    is_sub = random.random()<0.55
    sub_active=False
    if is_sub:
        sid+=1; r=random.random()
        st = "active" if r<.52 else ("paused" if r<.68 else "cancelled")
        paused = signup+dt.timedelta(days=random.randint(30,200)) if st=="paused" else None
        canc = signup+dt.timedelta(days=random.randint(30,300)) if st=="cancelled" else None
        for d_ in (paused,canc):
            if d_ and d_>today: 
                st="active"; paused=None; canc=None
        subs.append((sid,cid,random.choice(["Monthly Beans","Biweekly Beans","Espresso Club"]),st,signup,paused,canc))
        sub_active = st=="active"
    # orders
    d = signup
    freq = random.choice([14,30,30,45,60,90]) if is_sub else random.choice([60,90,120,200])
    while d<=today:
        d += dt.timedelta(days=max(5,int(random.gauss(freq,freq*.25))))
        if d>today: break
        if is_sub and subs[-1][3]=="cancelled" and subs[-1][6] and d>subs[-1][6]: break
        if is_sub and subs[-1][3]=="paused" and subs[-1][5] and d>subs[-1][5]: break
        oid+=1
        nl=random.choice([1,1,2,2,3])
        ls=[]; 
        for p in random.sample(products,nl):
            pid=products.index(p)+1; q=random.choice([1,1,2,3]) if p[2]!="Gear" else 1
            ls.append((pid,q,p[4]))
        subtotal=round(sum(q*u for _,q,u in ls),2)
        disc=round(subtotal*random.choice([0,0,0,.05,.10,.15]),2)
        ship=0.0 if subtotal-disc>=60 else 9.95
        tx=round((subtotal-disc)*tax[region],2)
        total=round(subtotal-disc+tx+ship,2)
        r=random.random()
        status="cancelled" if r<.04 else ("returned" if r<.07 else "delivered")
        shipped = None if status=="cancelled" else d+dt.timedelta(days=random.choice([1,2,2,3,4]))
        if shipped and shipped>today: shipped=None; status="placed"
        orders.append((oid,cid,d,shipped,status,random.choice(["web","web","app","wholesale-portal"]),subtotal,disc,tx,ship,total))
        for pid,q,u in ls:
            lid+=1; lines.append((lid,oid,pid,q,u,round(q*u,2)))
        if status=="returned" or (status=="delivered" and random.random()<.03):
            rid+=1; ref_date=(shipped or d)+dt.timedelta(days=random.randint(3,25))
            if ref_date>today: ref_date=today
            refunds.append((rid,oid,round((subtotal-disc)*(1 if status=="returned" else .5),2),ref_date,random.choice(["damaged","wrong item","changed mind","late"])))
def q(v):
    if v is None: return "NULL"
    if isinstance(v,bool): return "TRUE" if v else "FALSE"
    if isinstance(v,(int,float)): return repr(v)
    return "'"+str(v).replace("'","''")+"'"
schema = """
CREATE SCHEMA IF NOT EXISTS catalog; CREATE SCHEMA IF NOT EXISTS sales; CREATE SCHEMA IF NOT EXISTS billing;
CREATE TABLE catalog.products(product_id int PRIMARY KEY, sku text NOT NULL, product_name text NOT NULL, category text, roast_level text, list_price numeric(10,2));
CREATE TABLE sales.customers(customer_id int PRIMARY KEY, full_name text NOT NULL, region text, signup_date date, is_active boolean);
CREATE TABLE sales.orders(order_id int PRIMARY KEY, customer_id int REFERENCES sales.customers, order_date date, shipped_date date, order_status text, channel text,
  subtotal numeric(10,2), discount_amount numeric(10,2), tax_amount numeric(10,2), shipping_amount numeric(10,2), total numeric(10,2));
CREATE TABLE sales.order_lines(order_line_id int PRIMARY KEY, order_id int REFERENCES sales.orders, product_id int REFERENCES catalog.products, quantity int, unit_price numeric(10,2), line_total numeric(10,2));
CREATE TABLE billing.subscriptions(subscription_id int PRIMARY KEY, customer_id int REFERENCES sales.customers, plan_name text, subscription_status text, started_on date, paused_on date, cancelled_on date);
CREATE TABLE billing.refunds(refund_id int PRIMARY KEY, order_id int REFERENCES sales.orders, refund_amount numeric(10,2), refunded_on date, reason text);
"""
open(f"{OUT}/schema.sql","w").write(schema.strip()+"\n")
with open(f"{OUT}/seed.sql","w") as f:
    f.write("BEGIN;\n")
    def ins(t,rows):
        for r in rows: f.write(f"INSERT INTO {t} VALUES ({','.join(q(x) for x in r)});\n")
    ins("catalog.products",[(i+1,p[0],p[1],p[2],p[3] or None,p[4]) for i,p in enumerate(products)])
    ins("sales.customers",customers); ins("sales.orders",orders); ins("sales.order_lines",lines)
    ins("billing.subscriptions",subs); ins("billing.refunds",refunds); f.write("COMMIT;\n")
print(len(customers),len(orders),len(lines),len(subs),len(refunds))
