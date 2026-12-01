"""Generate the synthetic demo WooCommerce store (database/seed/woocommerce_demo/*.json).

Deterministic (fixed random seed). All people are fictional:
  - e-mail domains are the IANA-reserved example.com / example.org / example.net
  - phone numbers use fictional ranges (US 555-01xx, UK 020 7946 0xxx)
Records follow the WooCommerce REST API v3 response shapes.

Run:  backend\\.venv\\Scripts\\python.exe database\\seed\\generate_demo_data.py
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

ANCHOR = datetime(2026, 12, 1, 12, 0, 0)
OUT = Path(__file__).resolve().parent / "woocommerce_demo"
rng = random.Random(20261201)  # noqa: S311 - synthetic data

PRODUCTS = [
    {"id": 11, "name": "Trail Backpack 30L", "sku": "BAG-TRAIL-30", "price": "89.00"},
    {"id": 12, "name": "Insulated Bottle 750ml", "sku": "BTL-INS-750", "price": "24.50"},
    {"id": 13, "name": "Merino Wool Socks (2-pack)", "sku": "SCK-MER-2", "price": "19.90"},
    {"id": 14, "name": "Camping Lantern", "sku": "LNT-CAMP", "price": "34.00"},
    {"id": 15, "name": "Packable Rain Jacket", "sku": "JKT-RAIN", "price": "119.00"},
    {"id": 16, "name": "Trekking Poles (pair)", "sku": "POL-TREK", "price": "59.00"},
    {"id": 17, "name": "Compact Stove", "sku": "STV-CMP", "price": "45.00"},
    {"id": 18, "name": "Sleeping Bag 3-Season", "sku": "SLP-3S", "price": "139.00"},
    {"id": 19, "name": "Headlamp 400lm", "sku": "HLP-400", "price": "29.00"},
    {"id": 20, "name": "First Aid Kit", "sku": "FAK-STD", "price": "22.00"},
    {"id": 21, "name": "Quick-dry Towel", "sku": "TWL-QD", "price": "17.50"},
    {"id": 22, "name": "Hiking Boots", "sku": "BOT-HIKE", "price": "149.00"},
]

PLACES = [
    ("Portland", "US", "+1 503 555 01{:02d}"), ("Austin", "US", "+1 512 555 01{:02d}"),
    ("London", "GB", "+44 20 7946 0{:03d}"), ("Manchester", "GB", "+44 161 496 0{:03d}"),
    ("Berlin", "DE", "+49 30 5550 1{:03d}"), ("Oslo", "NO", "+47 555 01 {:03d}"),
    ("Pune", "IN", "+91 20 5550 1{:03d}"), ("Toronto", "CA", "+1 416 555 01{:02d}"),
    ("Lyon", "FR", "+33 4 55 50 1{:03d}"), ("Melbourne", "AU", "+61 3 5550 1{:03d}"),
]

FIRST = ["Emma", "Liam", "Olivia", "Noah", "Ava", "Ethan", "Sophia", "Mason", "Isabella", "Lucas", "Mia",
         "Aarav", "Ananya", "Lars", "Ingrid", "Chloe", "Hugo", "Léa", "Mateo", "Zoe", "Kenji", "Amara",
         "Felix", "Nora", "Omar", "Freya", "Ravi", "Elena", "Theo", "Maya", "Jonathan", "Priya", "Sven",
         "Grace", "Diego", "Hannah", "Arjun", "Clara", "Marcus", "Isla"]
LAST = ["Walker", "Bennett", "Hughes", "Fischer", "Okafor", "Lindqvist", "Moreau", "Sato", "Patel",
        "Eriksen", "Novak", "Costa", "Reyes", "Hansen", "Kumar", "Dubois", "Schmidt", "Murphy", "Rossi",
        "Kowalski", "Nakamura", "Mensah", "Larsen", "Iyer", "Brennan", "Weber", "Silva", "Andersen",
        "Clarke", "Varga", "Harper", "Nair", "Berg", "Turner", "Alvarez", "Klein", "Menon", "Fontaine",
        "Doyle", "Ward"]
DOMAINS = ["example.com", "example.org", "example.net"]

# (stage, count): drives order history so every lifecycle segment is represented.
PLAN = [("lead", 5), ("new", 6), ("active", 8), ("loyal", 8), ("at_risk", 7), ("lapsed", 6)]


def fmt(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def ascii_local(first: str, last: str) -> str:
    return f"{first}.{last}".lower().replace("é", "e")


def address(first: str, last: str, email: str, place: tuple[str, str, str], idx: int) -> dict:
    city, country, phone_fmt = place
    return {"first_name": first, "last_name": last, "company": "", "address_1": f"{10 + idx} Demo Street",
            "address_2": "", "city": city, "state": "", "postcode": f"{10000 + idx}", "country": country,
            "email": email, "phone": phone_fmt.format(idx)}


def order_dates(stage: str) -> list[datetime]:
    def days_ago(lo: int, hi: int) -> datetime:
        return ANCHOR - timedelta(days=rng.randint(lo, hi), hours=rng.randint(0, 20), minutes=rng.randint(0, 59))

    if stage == "lead":
        return []
    if stage == "new":
        return sorted(days_ago(1, 28) for _ in range(rng.randint(1, 2)))
    if stage == "active":
        first = days_ago(45, 160)
        return sorted([first, days_ago(5, 80)])[: rng.randint(1, 2)] if rng.random() < 0.5 else [days_ago(35, 85)]
    if stage == "loyal":
        n = rng.randint(3, 7)
        return sorted([days_ago(1, 60)] + [days_ago(30, 360) for _ in range(n - 1)])
    if stage == "at_risk":
        n = rng.randint(1, 3)
        return sorted([days_ago(95, 175)] + [days_ago(180, 330) for _ in range(n - 1)])
    n = rng.randint(1, 2)  # lapsed
    return sorted([days_ago(200, 420)] + [days_ago(300, 500) for _ in range(n - 1)])


def make_order(order_id: int, created: datetime, customer_id: int, billing: dict, recent: bool) -> dict:
    items, subtotal = [], 0.0
    for li in range(rng.randint(1, 3)):
        p = rng.choice(PRODUCTS)
        qty = rng.choice([1, 1, 1, 2])
        total = float(p["price"]) * qty
        subtotal += total
        items.append({"id": order_id * 10 + li, "name": p["name"], "product_id": p["id"], "variation_id": 0,
                      "quantity": qty, "total": f"{total:.2f}", "sku": p["sku"], "price": float(p["price"])})
    discount = round(subtotal * 0.1, 2) if rng.random() < 0.15 else 0.0
    shipping = 0.0 if subtotal >= 75 else 5.99
    grand = round(subtotal - discount + shipping, 2)

    if recent:
        status = rng.choice(["processing", "processing", "completed", "on-hold", "pending"])
    else:
        status = rng.choices(["completed", "cancelled", "refunded", "failed"], weights=[86, 6, 5, 3])[0]
    paid = created + timedelta(minutes=3) if status not in ("pending", "failed", "cancelled") else None
    completed = created + timedelta(days=rng.randint(2, 6)) if status in ("completed", "refunded") else None
    modified = completed or paid or created
    if modified > ANCHOR:
        modified = ANCHOR
    return {
        "id": order_id, "number": str(order_id), "status": status, "currency": "USD",
        "date_created_gmt": fmt(created), "date_modified_gmt": fmt(modified),
        "date_paid_gmt": fmt(paid) if paid else None, "date_completed_gmt": fmt(completed) if completed else None,
        "total": f"{grand:.2f}", "total_tax": "0.00", "discount_total": f"{discount:.2f}",
        "shipping_total": f"{shipping:.2f}", "customer_id": customer_id, "customer_note": "",
        "billing": billing, "shipping": {k: billing[k] for k in ("first_name", "last_name", "city", "country")},
        "payment_method_title": rng.choice(["Credit card", "PayPal", "Bank transfer"]),
        "line_items": items,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    customers, orders = [], []
    order_id, cust_id, idx = 1001, 2, 1
    names = list(zip(FIRST, LAST, strict=True))
    name_iter = iter(names)
    registered: list[dict] = []

    for stage, count in PLAN:
        for _ in range(count):
            first, last = next(name_iter)
            email = f"{ascii_local(first, last)}@{rng.choice(DOMAINS)}"
            place = PLACES[idx % len(PLACES)]
            billing = address(first, last, email, place, idx)
            dates = order_dates(stage)
            joined = (dates[0] if dates else ANCHOR - timedelta(days=rng.randint(3, 200))) - timedelta(
                days=rng.randint(0, 40))
            customers.append({
                "id": cust_id, "date_created_gmt": fmt(joined), "date_modified_gmt": fmt(joined),
                "email": email, "first_name": first, "last_name": last,
                "role": "customer", "username": ascii_local(first, last), "billing": billing,
                "shipping": {k: billing[k] for k in ("first_name", "last_name", "city", "country")},
                "is_paying_customer": bool(dates), "avatar_url": "",
            })
            registered.append({"id": cust_id, "billing": billing})
            for d in dates:
                orders.append(make_order(order_id, d, cust_id, billing, recent=(ANCHOR - d).days <= 10))
                order_id += 1
            cust_id += 1
            idx += 1

    # Guest checkouts (customer_id = 0). Some reuse a registered e-mail -> CRM links them by e-mail.
    def guest(first: str, last: str, email: str, place_idx: int, phone_idx: int, days: int) -> None:
        nonlocal order_id
        billing = address(first, last, email, PLACES[place_idx], phone_idx)
        created = ANCHOR - timedelta(days=days, hours=rng.randint(0, 20))
        orders.append(make_order(order_id, created, 0, billing, recent=days <= 10))
        order_id += 1

    for first, last, place_idx, days_list in [("Sam", "Rivera", 1, [12, 70]), ("Aisha", "Bello", 6, [5]),
                                              ("Tom", "Lindgren", 5, [140]), ("Yuki", "Tanaka", 9, [33, 260]),
                                              ("Ben", "Ortiz", 0, [2]), ("Nina", "Petrova", 4, [210])]:
        email = f"{first.lower()}.{last.lower()}@example.net"
        for d in days_list:
            guest(first, last, email, place_idx, 80 + place_idx, d)

    # Guest order placed with an existing registered customer's exact e-mail -> linked, not duplicated.
    reg = registered[12]
    guest(reg["billing"]["first_name"], reg["billing"]["last_name"], reg["billing"]["email"],
          PLACES.index(next(p for p in PLACES if p[0] == reg["billing"]["city"])), 300, 20)

    # Planted near-duplicates for the duplicate detector:
    by_name = {f"{c['first_name']} {c['last_name']}": c for c in customers}
    jon = by_name["Jonathan Harper"]["billing"]  # same phone, shortened first name
    guest("Jon", "Harper", "jon.harper@example.org", PLACES.index(next(p for p in PLACES if p[0] == jon["city"])),
          int(jon["phone"][-2:]), 18)
    orders[-1]["billing"]["phone"] = jon["phone"].replace("+1 ", "").replace(" ", "-")
    priya = by_name["Priya Nair"]["billing"]  # same mailbox with a +tag
    local, domain = priya["email"].split("@")
    guest("Priya", "Nair", f"{local}+orders@{domain}", PLACES.index(next(p for p in PLACES if p[0] == priya["city"])),
          301, 9)

    manifest = {
        "description": "Synthetic demo WooCommerce store for StoreLink CRM. All people and data are fictional.",
        "anchor_date": ANCHOR.date().isoformat(),
        "generated_by": "database/seed/generate_demo_data.py",
        "products": PRODUCTS,
        "counts": {"customers": len(customers), "orders": len(orders)},
    }
    (OUT / "customers.json").write_text(json.dumps(customers, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "orders.json").write_text(json.dumps(orders, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"customers={len(customers)} orders={len(orders)} -> {OUT}")


if __name__ == "__main__":
    main()
