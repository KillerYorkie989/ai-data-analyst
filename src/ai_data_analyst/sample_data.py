"""Deterministic, synthetic sales dataset. All customers and products are fictional."""

import random
from datetime import date, timedelta

import pandas as pd

SAMPLE_ROWS = 1000
SAMPLE_SEED = 42

CUSTOMERS = [
    "Aster Field Supply", "Bluebird Outfitters", "Cedar Point Retail", "Driftwood Goods",
    "Evergreen Market Co", "Foxglove Trading", "Granite Peak Stores", "Harbor Lane Ltd",
    "Ironwood Hardware", "Juniper & Vale", "Keystone Works", "Lumen Street Shop",
    "Meadowlark Mercantile", "Northstar Depot", "Orchid Bay Imports", "Pinecrest Supply",
    "Quarry Hill Traders", "Riverbend Provisions", "Silverleaf Outfitters", "Thistle Commons",
]  # fmt: skip

REGIONS = ["North", "South", "East", "West", "Central"]

# (category, product, unit_price, cost_ratio)  cost_ratio = unit cost / unit price
PRODUCTS = [
    ("Electronics", "Nova Tablet 10", 329.00, 0.62),
    ("Electronics", "Pulse Wireless Headset", 89.50, 0.48),
    ("Electronics", "Orbit Smart Plug", 24.99, 0.41),
    ("Furniture", "Harbor Standing Desk", 549.00, 0.58),
    ("Furniture", "Lumen Task Chair", 219.00, 0.55),
    ("Furniture", "Cedar Bookshelf", 139.00, 0.52),
    ("Office Supplies", "Quill Notebook Pack", 12.75, 0.44),
    ("Office Supplies", "Summit Gel Pens", 8.40, 0.39),
    ("Office Supplies", "Ironclad Binder Set", 16.20, 0.46),
    ("Apparel", "Trailhead Rain Jacket", 118.00, 0.50),
    ("Apparel", "Meadow Canvas Tote", 34.00, 0.47),
]  # fmt: skip

START_DATE = date(2024, 1, 1)
DATE_SPAN_DAYS = 730  # two calendar years


def generate_sales_frame(rows: int = SAMPLE_ROWS, seed: int = SAMPLE_SEED) -> pd.DataFrame:
    rng = random.Random(seed)  # noqa: S311 - reproducible synthetic data, not security
    records = []
    for position in range(rows):
        category, product, unit_price, cost_ratio = rng.choice(PRODUCTS)
        quantity = rng.randint(1, 20)
        revenue = round(quantity * unit_price, 2)
        cost = round(revenue * cost_ratio, 2)
        records.append(
            {
                "Order ID": f"ORD-{position + 1:05d}",
                "Order date": START_DATE + timedelta(days=rng.randrange(DATE_SPAN_DAYS)),
                "Customer": rng.choice(CUSTOMERS),
                "Region": rng.choice(REGIONS),
                "Product category": category,
                "Product": product,
                "Quantity": quantity,
                "Unit price": unit_price,
                "Revenue": revenue,
                "Cost": cost,
                "Profit": round(revenue - cost, 2),
            }
        )
    frame = pd.DataFrame.from_records(records).sort_values("Order date", kind="stable")
    frame = frame.reset_index(drop=True)
    frame["Order ID"] = [f"ORD-{position:05d}" for position in range(1, rows + 1)]
    return frame
