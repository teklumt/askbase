"""Generates the synthetic Trailhead Supply catalog, orders and one PDF.

Output is deterministic: the same seed always gives the same files, so the golden set in
evals/ can rely on exact prices and order numbers. Everything here is invented.

    make data
"""

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent
TODAY = date(2026, 12, 15)
PRODUCTS = 500
ORDERS = 200

BRANDS = {
    "Trailhead": "TH",
    "Northbank": "NB",
    "Cinder Peak": "CP",
    "Larkspur": "LK",
    "Quill & Stone": "QS",
}
SERIES = (
    "Basecamp Ridgeline Hollow Juniper Meridian Switchback Talus Cirrus Drift Sawtooth Alder "
    "Lantern Fathom Outpost Kestrel Marmot Granite Willow Summit Borah"
).split()
COLORS = ["Pine", "Slate", "Rust", "Ochre", "Dusk Blue", "Charcoal", "Moss", "Clay"]

# category: (SKU code, noun, price range, spec builder)
CATEGORIES = {
    "tents": (
        "TNT",
        "Tent",
        (129, 649),
        lambda r: {
            "capacity_people": r.choice([1, 2, 3, 4, 6]),
            "seasons": r.choice([3, 3, 3, 4]),
            "weight_lb": round(r.uniform(2.4, 11.5), 1),
        },
    ),
    "backpacks": (
        "PCK",
        "Pack",
        (59, 389),
        lambda r: {
            "volume_l": r.choice([18, 24, 30, 38, 45, 55, 65, 75]),
            "torso": r.choice(["S", "M", "L"]),
            "weight_lb": round(r.uniform(1.1, 5.4), 1),
        },
    ),
    "sleeping bags": (
        "BAG",
        "Sleeping Bag",
        (79, 549),
        lambda r: {
            "comfort_f": r.choice([0, 10, 15, 20, 30, 40, 50]),
            "fill": r.choice(["650 down", "800 down", "synthetic"]),
            "length": r.choice(["regular", "long"]),
        },
    ),
    "footwear": (
        "FTW",
        "Hiking Boot",
        (89, 319),
        lambda r: {
            "size_us": r.choice([7, 8, 8.5, 9, 9.5, 10, 10.5, 11, 12]),
            "width": r.choice(["regular", "regular", "wide"]),
            "waterproof": r.random() < 0.65,
        },
    ),
    "jackets": (
        "JKT",
        "Rain Jacket",
        (79, 429),
        lambda r: {
            "size": r.choice(["XS", "S", "M", "L", "XL", "XXL"]),
            "waterproof_mm": r.choice([10000, 20000, 28000]),
            "weight_oz": round(r.uniform(6.5, 19), 1),
        },
    ),
    "base layers": (
        "BSL",
        "Merino Top",
        (39, 129),
        lambda r: {
            "size": r.choice(["XS", "S", "M", "L", "XL"]),
            "weight_gsm": r.choice([150, 200, 250]),
        },
    ),
    "stoves": (
        "STV",
        "Camp Stove",
        (35, 229),
        lambda r: {
            "fuel": r.choice(["isobutane", "liquid fuel", "propane"]),
            "burners": r.choice([1, 1, 2]),
            "weight_oz": round(r.uniform(2.6, 40), 1),
        },
    ),
    "water treatment": (
        "WTR",
        "Water Filter",
        (19, 149),
        lambda r: {
            "type": r.choice(["squeeze filter", "pump filter", "purifier"]),
            "weight_oz": round(r.uniform(2, 16), 1),
        },
    ),
    "lighting": (
        "LGT",
        "Headlamp",
        (18, 119),
        lambda r: {
            "lumens": r.choice([200, 300, 400, 600, 900]),
            "rechargeable": r.random() < 0.6,
        },
    ),
    "climbing": (
        "CLM",
        "Climbing Rope",
        (99, 289),
        lambda r: {
            "length_m": r.choice([40, 60, 70, 80]),
            "diameter_mm": r.choice([8.9, 9.2, 9.5, 9.8, 10.2]),
            "dry_treated": r.random() < 0.5,
        },
    ),
}

FIRST = "Ana Ben Chloe Dario Elif Femi Grace Hugo Iris Jonas Kira Liam Mina Noor Omar Priya".split()
LAST = (
    "Abbott Bauer Costa Dunn Ekberg Flores Grant Haddad Ito Jensen Kovac Lund Mbeki Novak".split()
)


def catalog(rng: random.Random) -> list[dict]:
    rows, names = [], set()
    categories = list(CATEGORIES)
    while len(rows) < PRODUCTS:
        category = categories[len(rows) % len(categories)]
        code, noun, (low, high), specs = CATEGORIES[category]
        brand = rng.choice(list(BRANDS))
        name = f"{brand} {rng.choice(SERIES)} {noun}, {rng.choice(COLORS)}"
        if name in names:
            continue
        names.add(name)
        price = rng.randrange(low, high, 5) + 0.95
        rows.append(
            {
                "sku": f"{BRANDS[brand]}-{code}-{1001 + len(rows)}",
                "name": name,
                "category": category,
                "brand": brand,
                "description": f"{noun} from the {brand} {name.split(brand + ' ')[1].split()[0]} "
                "series.",
                "specs": json.dumps(specs(rng)),
                "price": f"{price:.2f}",
                "stock": 0 if rng.random() < 0.12 else rng.randint(1, 80),
            }
        )
    return rows


def orders(rng: random.Random, products: list[dict]) -> tuple[list[dict], list[dict]]:
    heads, lines = [], []
    for n in range(ORDERS):
        order_id = f"TH-{10001 + n}"
        placed = TODAY - timedelta(days=(ORDERS - n) // 2)
        method = rng.choice(["standard", "standard", "standard", "expedited", "overnight"])
        transit = {"standard": rng.randint(4, 7), "expedited": 3, "overnight": 1}[method]
        shipped = placed + timedelta(days=rng.randint(0, 2))
        delivered = shipped + timedelta(days=transit)
        roll = rng.random()
        if roll < 0.05:
            status, shipped_on, delivered_on = "cancelled", None, None
        elif roll < 0.10:
            status, shipped_on, delivered_on = "backordered", None, None
        elif shipped > TODAY - timedelta(days=1):
            status, shipped_on, delivered_on = "processing", None, None
        elif delivered > TODAY:
            status, shipped_on, delivered_on = "shipped", shipped, None
        else:
            status, shipped_on, delivered_on = "delivered", shipped, delivered
        subtotal = 0.0
        for line, product in enumerate(rng.sample(products, rng.choice([1, 1, 2, 3])), start=1):
            quantity = rng.choice([1, 1, 1, 2])
            subtotal += quantity * float(product["price"])
            lines.append(
                {
                    "order_id": order_id,
                    "line": line,
                    "sku": product["sku"],
                    "name": product["name"],
                    "quantity": quantity,
                    "unit_price": product["price"],
                }
            )
        shipping = {"standard": 0 if subtotal >= 75 else 6.95, "expedited": 14.95}.get(
            method, 29.95
        )
        first, last = rng.choice(FIRST), rng.choice(LAST)
        heads.append(
            {
                "order_id": order_id,
                "customer_name": f"{first} {last}",
                "customer_email": f"{first}.{last}{n}@example.com".lower(),
                "status": status,
                "shipping_method": method,
                "tracking_number": f"1ZTH{rng.randrange(10**9, 10**10)}" if shipped_on else "",
                "placed_on": placed.isoformat(),
                "shipped_on": shipped_on.isoformat() if shipped_on else "",
                "delivered_on": delivered_on.isoformat() if delivered_on else "",
                "total": f"{subtotal + shipping:.2f}",
            }
        )
    return heads, lines


PDF_TITLE = "Group and Corporate Orders"
PDF_SECTIONS = [
    (
        "Who can order as a group",
        "Schools, scout troops, clubs and companies can place group orders. The minimum is 10 "
        "items or $1,000, whichever comes first.",
    ),
    (
        "Discounts",
        "Orders of $1,000 to $4,999 get 8 percent off. Orders of $5,000 to $14,999 get 12 percent "
        "off. Orders of $15,000 or more get 18 percent off. Group discounts cannot be combined "
        "with Trail Club credit or a price match.",
    ),
    (
        "Custom logos",
        "We can print or embroider a logo on jackets, tops and packs when you order at least 24 "
        "pieces. Setup costs $75 per design. Allow 15 business days after you approve the sample. "
        "Items with a custom logo cannot be returned.",
    ),
    (
        "Payment terms",
        "Schools and government offices can pay by invoice within 30 days. All other groups pay a "
        "50 percent deposit when ordering and the rest before the order ships.",
    ),
]


def write_pdf(path: Path) -> None:
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()
    story = [Paragraph(PDF_TITLE, styles["Title"]), Spacer(1, 12)]
    for heading, body in PDF_SECTIONS:
        story += [Paragraph(heading, styles["Heading2"]), Paragraph(body, styles["BodyText"])]
    # invariant=1 leaves the creation date out, so regenerating gives identical bytes.
    SimpleDocTemplate(str(path), title=PDF_TITLE, invariant=1).build(story)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    rng = random.Random(7)  # noqa: S311 - synthetic data, not security
    products = catalog(rng)
    heads, lines = orders(rng, products)
    write_csv(HERE / "catalog.csv", products)
    write_csv(HERE / "orders.csv", heads)
    write_csv(HERE / "order_items.csv", lines)
    write_pdf(HERE / "docs" / "group-orders.pdf")
    print(f"{len(products)} products, {len(heads)} orders, {len(lines)} order lines")


if __name__ == "__main__":
    main()
