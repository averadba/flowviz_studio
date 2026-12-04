"""Built-in synthetic sample datasets (deterministic). At least two per chart type, across industries."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Sample:
    id: str
    chart: str
    title: str
    industry: str
    description: str
    build: Callable[[], pd.DataFrame]
    mapping: dict | None = None  # explicit mapping when auto-suggest is not enough
    options: dict | None = None


def rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


# ------------------------------------------------------------------ flow
def energy_flow():
    rows = [("Coal", "Electricity", 180), ("Natural gas", "Electricity", 140), ("Natural gas", "Heating", 95), ("Natural gas", "Industry", 70), ("Nuclear", "Electricity", 110),
            ("Hydro", "Electricity", 60), ("Wind", "Electricity", 75), ("Solar", "Electricity", 48), ("Oil", "Transport", 230), ("Oil", "Industry", 55), ("Biomass", "Heating", 30), ("Biomass", "Electricity", 18),
            ("Electricity", "Residential", 190), ("Electricity", "Commercial", 160), ("Electricity", "Industry", 120), ("Electricity", "Losses", 161),
            ("Heating", "Residential", 85), ("Heating", "Commercial", 40), ("Transport", "Road", 170), ("Transport", "Aviation", 38), ("Transport", "Rail", 12), ("Transport", "Losses", 10),
            ("Industry", "Manufacturing", 160), ("Industry", "Losses", 85)]
    return pd.DataFrame(rows, columns=["source", "target", "energy_twh"])


def customer_journey():
    r = rng(2)
    steps = [("Ad click", "Landing page", 52000), ("Organic search", "Landing page", 38000), ("Email", "Landing page", 14000), ("Social", "Landing page", 21000),
             ("Landing page", "Product page", 71000), ("Landing page", "Exit", 54000), ("Product page", "Cart", 30500), ("Product page", "Exit", 40500),
             ("Cart", "Checkout", 18400), ("Cart", "Exit", 12100), ("Checkout", "Purchase", 13900), ("Checkout", "Exit", 4500)]
    return pd.DataFrame([(a, b, int(v * r.uniform(0.95, 1.05))) for a, b, v in steps], columns=["from_step", "to_step", "visitors"])


def employee_mobility():
    r = rng(3)
    depts = ["Engineering", "Product", "Sales", "Marketing", "Support", "Finance", "HR", "Operations"]
    rows = []
    for a in depts:
        for b in depts:
            if a != b and r.random() < 0.55:
                rows.append((f"{a} (2024)", f"{b} (2025)", int(r.gamma(2, 6)) + 1))
        rows.append((f"{a} (2024)", f"{a} (2025)", int(r.integers(40, 160))))
    return pd.DataFrame(rows, columns=["from_department", "to_department", "employees"])


def trade_regions():
    regions = ["North America", "Europe", "East Asia", "South Asia", "Latin America", "Middle East", "Africa", "Oceania"]
    r = rng(4)
    base = np.array([9, 10, 12, 4, 3, 3, 2, 1.5])
    rows = [(a, b, round(float(base[i] * base[j] * r.uniform(0.4, 1.6)), 1)) for i, a in enumerate(regions) for j, b in enumerate(regions) if i != j]
    return pd.DataFrame(rows, columns=["exporter", "importer", "trade_usd_bn"])


def dept_collaboration():
    depts = ["Engineering", "Design", "Product", "Data", "Sales", "Marketing", "Legal", "Finance"]
    r = rng(5)
    rows = [(a, b, int(r.poisson(14 if {a, b} & {"Engineering", "Product"} else 5))) for i, a in enumerate(depts) for b in depts[i + 1:]]
    return pd.DataFrame([x for x in rows if x[2] > 0], columns=["department_a", "department_b", "shared_projects"])


def performance_transitions():
    r = rng(6)
    levels = ["Exceeds", "Meets", "Partially meets", "Below"]
    p = [0.18, 0.55, 0.2, 0.07]
    n = 1200
    y1 = r.choice(levels, n, p=p)
    def step(prev):
        i = levels.index(prev)
        probs = np.full(4, 0.06)
        probs[i] = 0.62
        if i > 0:
            probs[i - 1] += 0.16
        if i < 3:
            probs[i + 1] += 0.1
        return r.choice(levels, p=probs / probs.sum())
    y2 = [step(x) for x in y1]
    y3 = [step(x) for x in y2]
    df = pd.DataFrame({"employee_id": [f"E{i:04d}" for i in range(n)], "rating_2023": y1, "rating_2024": y2, "rating_2025": y3})
    df["department"] = r.choice(["Engineering", "Sales", "Operations", "Support"], n)
    return df


def segment_migration():
    r = rng(7)
    segs = ["Champions", "Loyal", "Potential", "At risk", "Dormant"]
    rows = []
    for a in segs:
        for b in segs:
            for c in segs:
                v = r.gamma(1.3, 120) * (3 if a == b else 1) * (2.5 if b == c else 1)
                if v > 60:
                    rows.append((a, b, c, int(v)))
    return pd.DataFrame(rows, columns=["segment_q1", "segment_q2", "segment_q3", "customers"])


def patient_outcomes():
    r = rng(8)
    n = 2500
    age = r.choice(["0-17", "18-44", "45-64", "65+"], n, p=[0.1, 0.3, 0.33, 0.27])
    adm = r.choice(["Emergency", "Elective", "Transfer"], n, p=[0.55, 0.35, 0.1])
    treat = np.where(r.random(n) < 0.45, "Surgical", "Medical")
    risk = (age == "65+") * 0.15 + (adm == "Emergency") * 0.08
    outcome = np.where(r.random(n) < 0.08 + risk, "Readmitted", np.where(r.random(n) < 0.04, "Transferred", "Discharged home"))
    df = pd.DataFrame({"age_group": age, "admission_type": adm, "treatment": treat, "outcome": outcome})
    return df.value_counts().rename("patients").reset_index()


def student_pathways():
    r = rng(9)
    rows = []
    for prog in ["STEM", "Business", "Arts", "Health sciences"]:
        for mode in ["Full-time", "Part-time", "Online"]:
            for aid in ["Scholarship", "Loan", "Self-funded"]:
                for out in ["Graduated", "Transferred", "Withdrew"]:
                    w = {"Graduated": 6, "Transferred": 1.4, "Withdrew": 1.2}[out] * (1.6 if mode == "Full-time" else 1) * (1.3 if aid == "Scholarship" and out == "Graduated" else 1)
                    rows.append((prog, mode, aid, out, int(r.gamma(2, 12) * w)))
    return pd.DataFrame(rows, columns=["program", "enrollment", "financial_aid", "outcome", "students"])


def web_navigation():
    pages = ["Home", "Search", "Category", "Product", "Reviews", "Cart", "Account", "Help"]
    r = rng(10)
    rows = []
    for a in pages:
        for b in pages:
            if a == b:
                continue
            base = 1
            if (a, b) in {("Home", "Search"), ("Search", "Product"), ("Category", "Product"), ("Product", "Cart"), ("Product", "Reviews"), ("Reviews", "Product"), ("Cart", "Product"), ("Home", "Category")}:
                base = 8
            v = int(r.gamma(1.5, 350) * base)
            if v > 250:
                rows.append((a, b, v))
    return pd.DataFrame(rows, columns=["from_page", "to_page", "sessions"])


def recycling_loop():
    rows = [("Raw materials", "Manufacturing", 900), ("Manufacturing", "Retail", 820), ("Retail", "Consumers", 800), ("Consumers", "Collection", 520), ("Consumers", "Landfill", 280),
            ("Collection", "Sorting", 500), ("Sorting", "Recycling", 410), ("Sorting", "Landfill", 90), ("Recycling", "Manufacturing", 360), ("Recycling", "Energy recovery", 50),
            ("Manufacturing", "Recycling", 60), ("Retail", "Collection", 20)]
    return pd.DataFrame(rows, columns=["from_stage", "to_stage", "kilotons"])


def country_trade():
    r = rng(11)
    countries = ["United States of America", "China", "Germany", "Japan", "United Kingdom", "France", "India", "Brazil", "Canada", "Mexico", "Australia", "South Korea", "South Africa", "Saudi Arabia", "Netherlands"]
    rows = []
    for a in countries:
        for b in r.choice([c for c in countries if c != a], 4, replace=False):
            rows.append((a, b, round(float(r.gamma(2, 40)), 1)))
    return pd.DataFrame(rows, columns=["exporter", "importer", "exports_usd_bn"])


def shipping_routes():
    ports = {"Shanghai": (31.23, 121.47), "Singapore": (1.29, 103.85), "Rotterdam": (51.92, 4.48), "Los Angeles": (33.74, -118.27), "Dubai": (25.27, 55.30), "Santos": (-23.96, -46.33),
             "Hamburg": (53.55, 9.99), "Busan": (35.10, 129.04), "New York": (40.68, -74.04), "Durban": (-29.87, 31.03), "Sydney": (-33.86, 151.21), "Mumbai": (18.95, 72.84)}
    lanes = [("Shanghai", "Los Angeles", 1200), ("Shanghai", "Rotterdam", 980), ("Singapore", "Rotterdam", 760), ("Busan", "Los Angeles", 640), ("Shanghai", "Dubai", 410), ("Dubai", "Hamburg", 300),
             ("Santos", "Rotterdam", 280), ("New York", "Hamburg", 350), ("Singapore", "Sydney", 260), ("Mumbai", "Dubai", 330), ("Durban", "Singapore", 190), ("Rotterdam", "New York", 420), ("Shanghai", "Sydney", 240), ("Santos", "Shanghai", 310)]
    return pd.DataFrame([(a, b, *ports[a], *ports[b], v) for a, b, v in lanes], columns=["origin_port", "destination_port", "origin_lat", "origin_lon", "dest_lat", "dest_lon", "teu_thousands"])


# ------------------------------------------------------------------ network
def research_collaboration():
    r = rng(12)
    inst = {"MIT": 9, "ETH Zurich": 8, "Tsinghua": 9, "Oxford": 7, "U Toronto": 6}
    authors = [(f"{name.split()[0][:3]}-{i:02d}", name) for name, k in inst.items() for i in range(k)]
    rows = []
    for i, (a, ia) in enumerate(authors):
        for b, ib in authors[i + 1:]:
            p = 0.35 if ia == ib else 0.03
            if r.random() < p:
                rows.append((a, b, int(r.integers(1, 9)), ia))
    return pd.DataFrame(rows, columns=["author", "coauthor", "joint_papers", "institution"])


def supply_network():
    r = rng(13)
    tiers = {"Raw": [f"Mine {i}" for i in range(1, 5)], "Tier 2": [f"Smelter {i}" for i in range(1, 6)], "Tier 1": [f"Component {i}" for i in range(1, 7)], "OEM": ["Assembly East", "Assembly West", "Assembly South"], "Distribution": ["DC North", "DC Central", "DC Coastal", "DC Inland"]}
    order = list(tiers)
    rows = []
    for k in range(len(order) - 1):
        for a in tiers[order[k]]:
            for b in r.choice(tiers[order[k + 1]], min(2 + int(r.integers(0, 2)), len(tiers[order[k + 1]])), replace=False):
                rows.append((a, b, int(r.integers(20, 400)), order[k]))
    return pd.DataFrame(rows, columns=["supplier", "customer", "shipments", "tier"])


def dept_communication():
    r = rng(14)
    depts = {"Engineering": 8, "Product": 4, "Sales": 6, "Marketing": 4, "Finance": 3, "People": 3}
    people = [(f"{d[:3]}.{i}", d) for d, k in depts.items() for i in range(1, k + 1)]
    rows = []
    for a, da in people:
        for b, db in people:
            if a < b and r.random() < (0.45 if da == db else 0.07):
                rows.append((a, b, int(r.integers(1, 30)), da, db))
    return pd.DataFrame(rows, columns=["sender", "recipient", "messages", "source_group", "target_group"])


def skill_relationships():
    domains = {"Data": ["SQL", "Python", "Statistics", "Visualization", "ML"], "Cloud": ["AWS", "Kubernetes", "Terraform", "Networking"], "Business": ["Negotiation", "Finance", "Strategy", "Storytelling"], "Design": ["UX research", "Prototyping", "Accessibility"]}
    flat = [(s, d) for d, ss in domains.items() for s in ss]
    r = rng(15)
    rows = []
    for i, (a, da) in enumerate(flat):
        for b, db in flat[i + 1:]:
            if r.random() < (0.5 if da == db else 0.14):
                rows.append((a, b, int(r.integers(3, 60)), da, db))
    return pd.DataFrame(rows, columns=["skill", "related_skill", "co_occurrence", "source_group", "target_group"])


def character_cooccurrence():
    chars = {"Ava": "Crew", "Ben": "Crew", "Chen": "Crew", "Dara": "Crew", "Eli": "Council", "Faye": "Council", "Gus": "Council", "Hana": "Rebels", "Ivo": "Rebels", "Jun": "Rebels", "Kai": "Rebels", "Lio": "Traders"}
    r = rng(16)
    names = list(chars)
    rows = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            p = 0.7 if chars[a] == chars[b] else 0.22
            if r.random() < p:
                rows.append((a, b, int(r.integers(1, 25)), chars[a]))
    return pd.DataFrame(rows, columns=["character", "appears_with", "scenes", "faction"])


def process_dependencies():
    steps = ["Intake", "Triage", "Assessment", "Approval", "Procurement", "Build", "QA", "Deploy", "Training", "Handover", "Review"]
    deps = [(0, 1), (1, 2), (2, 3), (3, 4), (3, 5), (4, 5), (5, 6), (6, 5), (6, 7), (7, 8), (7, 9), (8, 9), (9, 10), (10, 2), (2, 6), (1, 3)]
    r = rng(17)
    phase = {0: "Plan", 1: "Plan", 2: "Plan", 3: "Plan", 4: "Execute", 5: "Execute", 6: "Execute", 7: "Deliver", 8: "Deliver", 9: "Deliver", 10: "Deliver"}
    return pd.DataFrame([(steps[a], steps[b], int(r.integers(5, 80)), phase[a]) for a, b in deps], columns=["from_step", "to_step", "tickets", "phase"])


def employee_skills():
    r = rng(18)
    emps = ["Alex", "Bianca", "Chidi", "Dmitri", "Elena", "Farah", "Gabe", "Hiro", "Isla", "Jonas", "Kemi", "Luis"]
    skills = ["SQL", "Python", "Tableau", "Negotiation", "Project mgmt", "Cloud", "Statistics", "Design"]
    rows = [(e, s, int(r.integers(1, 6))) for e in emps for s in r.choice(skills, int(r.integers(2, 5)), replace=False)]
    return pd.DataFrame(rows, columns=["employee", "skill", "proficiency"])


def customer_products():
    r = rng(19)
    segs = ["Students", "Young pros", "Families", "Retirees", "Small business", "Enterprise"]
    prods = ["Checking", "Savings", "Credit card", "Mortgage", "Auto loan", "Investments", "Insurance"]
    rows = [(s, p, int(r.gamma(2, 400))) for s in segs for p in prods if r.random() < 0.7]
    return pd.DataFrame(rows, columns=["customer_segment", "product", "accounts"])


def email_matrix():
    r = rng(20)
    depts = ["Exec", "Engineering", "Product", "Sales", "Marketing", "Support", "Finance", "HR", "Legal", "IT"]
    rows = []
    for a in depts:
        for b in depts:
            v = int(r.gamma(1.5, 120) * (4 if a == b else 1))
            rows.append((a, b, v))
    return pd.DataFrame(rows, columns=["sender_dept", "recipient_dept", "emails"])


def copurchase_matrix():
    r = rng(21)
    cats = ["Coffee", "Tea", "Pastries", "Sandwiches", "Salads", "Juice", "Snacks", "Merch"]
    rows = []
    for i, a in enumerate(cats):
        for b in cats[i + 1:]:
            rows.append((a, b, int(r.gamma(2, 80) * (3 if {a, b} in ({"Coffee", "Pastries"}, {"Tea", "Pastries"}, {"Sandwiches", "Juice"}) else 1))))
    return pd.DataFrame(rows, columns=["product_a", "product_b", "baskets"])


# ------------------------------------------------------------------ hierarchy
def budget_hierarchy():
    r = rng(22)
    tree = {"Technology": {"Platform": ["Infra", "Security", "Data"], "Apps": ["Web", "Mobile", "Integrations"]}, "Commercial": {"Sales": ["Enterprise", "Mid-market", "SMB"], "Marketing": ["Brand", "Demand gen"]},
            "Operations": {"Supply chain": ["Procurement", "Logistics"], "Facilities": ["Offices", "Data centers"]}, "Corporate": {"Finance": ["FP&A", "Accounting"], "People": ["Recruiting", "L&D"], "Legal": ["Contracts"]}}
    rows = [(d, dep, t, round(float(r.gamma(2, 1.2)), 2)) for d, deps in tree.items() for dep, teams in deps.items() for t in teams]
    return pd.DataFrame(rows, columns=["division", "department", "team", "budget_musd"])


def product_hierarchy():
    r = rng(23)
    tree = {"Electronics": {"Phones": ["Flagship", "Mid-range", "Accessories"], "Computers": ["Laptops", "Desktops", "Monitors"], "Audio": ["Headphones", "Speakers"]},
            "Home": {"Kitchen": ["Cookware", "Appliances"], "Furniture": ["Living room", "Office", "Outdoor"]}, "Apparel": {"Women": ["Tops", "Dresses", "Shoes"], "Men": ["Shirts", "Pants", "Shoes"], "Kids": ["Clothing", "Toys"]},
            "Grocery": {"Fresh": ["Produce", "Bakery"], "Pantry": ["Snacks", "Beverages"]}}
    rows = [(a, b, c, int(r.gamma(2, 50000))) for a, bs in tree.items() for b, cs in bs.items() for c in cs]
    return pd.DataFrame(rows, columns=["category", "subcategory", "product_line", "revenue_usd"])


def org_headcount():
    r = rng(24)
    tree = {"Engineering": ["Backend", "Frontend", "Mobile", "SRE", "QA"], "Data": ["Analytics", "Data eng", "ML"], "Go-to-market": ["AEs", "SDRs", "Solutions", "Customer success"], "G&A": ["Finance", "People", "Legal", "IT"], "Product": ["PM", "Design", "Research"]}
    rows = []
    for div, teams in tree.items():
        for t in teams:
            for region in ["Americas", "EMEA", "APAC"]:
                if r.random() < 0.8:
                    rows.append((div, t, region, int(r.integers(3, 45))))
    return pd.DataFrame(rows, columns=["division", "team", "region", "headcount"])


def portfolio_holdings():
    r = rng(25)
    tree = {"Equities": {"Technology": ["MegaSoft", "ChipCo", "CloudNet", "AppWorks"], "Healthcare": ["BioGen+", "MedDevices", "PharmaOne"], "Financials": ["BankCorp", "InsureIt"], "Energy": ["SolarMax", "OilCo"]},
            "Fixed income": {"Government": ["UST 10Y", "UST 2Y", "Bund 10Y"], "Corporate": ["IG Credit", "HY Credit"]}, "Alternatives": {"Real estate": ["REIT Index", "Logistics REIT"], "Commodities": ["Gold", "Broad commodities"]}, "Cash": {"Money market": ["MMF"]}}
    rows = [(a, s, h, round(float(r.gamma(2, 2.5)), 2)) for a, ss in tree.items() for s, hs in ss.items() for h in hs]
    return pd.DataFrame(rows, columns=["asset_class", "sector", "holding", "value_musd"])


def employee_metrics():
    r = rng(26)
    n = 300
    dept = r.choice(["Engineering", "Sales", "Support", "Operations"], n)
    tenure = np.round(r.gamma(2, 2, n), 1)
    perf = np.clip(np.round(r.normal(3.4, 0.7, n) + (dept == "Engineering") * 0.1, 1), 1, 5)
    engage = np.clip(np.round(r.normal(72, 12, n) + perf * 2, 0), 20, 100)
    training = np.clip(np.round(r.gamma(2, 10, n)), 0, 120)
    salary = np.round(48000 + tenure * 3500 + perf * 6000 + r.normal(0, 8000, n) + (dept == "Engineering") * 25000, -2)
    absent = np.clip(np.round(r.gamma(1.4, 3, n) - perf * 0.6), 0, 40)
    return pd.DataFrame({"employee_id": [f"E{i:03d}" for i in range(n)], "department": dept, "tenure_years": tenure, "performance_score": perf, "engagement_index": engage, "training_hours": training, "salary_usd": salary, "absence_days": absent})


def laptop_specs():
    r = rng(27)
    n = 120
    seg = r.choice(["Ultrabook", "Gaming", "Workstation", "Budget"], n, p=[0.3, 0.25, 0.15, 0.3])
    f = {"Ultrabook": (1.2, 16, 1400), "Gaming": (2.4, 32, 1900), "Workstation": (2.1, 64, 2600), "Budget": (1.8, 8, 600)}
    w = np.array([f[s][0] for s in seg]) + r.normal(0, 0.2, n)
    ram = np.array([f[s][1] for s in seg]) * r.choice([0.5, 1, 1, 2], n)
    price = np.array([f[s][2] for s in seg]) * r.uniform(0.7, 1.4, n)
    battery = np.clip(14 - w * 3 + r.normal(0, 1.5, n), 2, 20)
    bench = np.clip(price / 30 + ram * 4 + r.normal(0, 15, n), 20, 250)
    return pd.DataFrame({"model": [f"Model {i:03d}" for i in range(n)], "segment": seg, "weight_kg": w.round(2), "ram_gb": ram.round(0), "price_usd": price.round(-1), "battery_hours": battery.round(1), "benchmark_score": bench.round(0)})


def product_ownership():
    r = rng(28)
    n = 4000
    base = r.random(n)
    df = pd.DataFrame({"customer_id": [f"C{i:05d}" for i in range(n)]})
    df["has_checking"] = (r.random(n) < 0.85).astype(int)
    df["has_savings"] = (r.random(n) < 0.35 + 0.3 * df["has_checking"]).astype(int)
    df["has_credit_card"] = (r.random(n) < 0.5).astype(int)
    df["has_mortgage"] = (r.random(n) < 0.12 + 0.15 * (base > 0.6)).astype(int)
    df["has_investments"] = (r.random(n) < 0.08 + 0.25 * df["has_savings"] * (base > 0.5)).astype(int)
    df["has_insurance"] = (r.random(n) < 0.2 + 0.2 * df["has_mortgage"]).astype(int)
    return df


def comorbidities():
    r = rng(29)
    n = 3000
    age = r.integers(25, 90, n)
    risk = (age - 25) / 65
    df = pd.DataFrame({"patient_id": [f"P{i:05d}" for i in range(n)], "age": age})
    df["hypertension"] = np.where(r.random(n) < 0.15 + 0.45 * risk, "yes", "no")
    df["diabetes"] = np.where(r.random(n) < 0.06 + 0.2 * risk + 0.1 * (df["hypertension"] == "yes"), "yes", "no")
    df["obesity"] = np.where(r.random(n) < 0.25, "yes", "no")
    df["ckd"] = np.where(r.random(n) < 0.02 + 0.12 * risk * (df["diabetes"] == "yes") + 0.03 * risk, "yes", "no")
    df["copd"] = np.where(r.random(n) < 0.03 + 0.1 * risk, "yes", "no")
    df["depression"] = np.where(r.random(n) < 0.12, "yes", "no")
    return df


# ------------------------------------------------------------------ temporal
def genre_streams():
    r = rng(30)
    months = pd.date_range("2021-01-01", periods=48, freq="MS")
    genres = {"Pop": (900, 0.0), "Hip-hop": (700, 0.01), "Rock": (500, -0.008), "Electronic": (300, 0.006), "Latin": (200, 0.025), "K-pop": (80, 0.04), "Country": (250, 0.002), "Jazz": (90, -0.003), "Classical": (70, 0.0)}
    rows = []
    for gi, (g, (b, trend)) in enumerate(genres.items()):
        for i, m in enumerate(months):
            seas = 1 + 0.08 * np.sin(2 * np.pi * (i % 12) / 12 + gi)
            rows.append((m.date().isoformat(), g, round(float(b * (1 + trend) ** i * seas * r.uniform(0.92, 1.08)), 1)))
    return pd.DataFrame(rows, columns=["month", "genre", "streams_millions"])


def channel_sales():
    r = rng(31)
    weeks = pd.date_range("2024-01-01", periods=78, freq="W-MON")
    ch = {"Stores": (520, -0.003), "Website": (260, 0.008), "Mobile app": (110, 0.018), "Marketplaces": (140, 0.006), "Wholesale": (180, -0.001), "Social commerce": (20, 0.035)}
    rows = []
    for c, (b, t) in ch.items():
        for i, w in enumerate(weeks):
            holiday = 1.6 if w.month == 12 else (1.15 if w.month == 11 else 1)
            rows.append((w.date().isoformat(), c, round(float(b * (1 + t) ** i * holiday * r.uniform(0.9, 1.1)), 1)))
    return pd.DataFrame(rows, columns=["week", "channel", "sales_kusd"])


def market_share():
    r = rng(32)
    brands = ["Nova", "Pulse", "Orbit", "Zenith", "Apex", "Lumen", "Vertex", "Echo", "Quanta", "Helix"]
    q = [f"{y} Q{k}" for y in (2022, 2023, 2024, 2025) for k in (1, 2, 3, 4)]
    share = r.dirichlet(np.ones(len(brands)) * 2) * 100
    drift = r.normal(0, 0.6, len(brands))
    rows = []
    for qi, period in enumerate(q):
        s = np.clip(share + drift * qi + r.normal(0, 0.9, len(brands)), 0.2, None)
        s = s / s.sum() * 100
        rows += [(period, b, round(float(v), 2)) for b, v in zip(brands, s)]
    return pd.DataFrame(rows, columns=["quarter", "brand", "market_share_pct"])


def league_standings():
    r = rng(33)
    teams = ["Rovers", "United", "City", "Athletic", "Wanderers", "Rangers", "Albion", "Town"]
    strength = dict(zip(teams, r.uniform(0.8, 1.4, len(teams))))
    pts = dict.fromkeys(teams, 0)
    rows = []
    for md in range(1, 15):
        order = list(r.permutation(teams))
        for a, b in zip(order[::2], order[1::2]):
            pa = strength[a] / (strength[a] + strength[b])
            x = r.random()
            if x < pa * 0.8:
                pts[a] += 3
            elif x > 1 - (1 - pa) * 0.8:
                pts[b] += 3
            else:
                pts[a] += 1
                pts[b] += 1
        rows += [(md, t, pts[t]) for t in teams]
    return pd.DataFrame(rows, columns=["matchday", "team", "points"])


def university_rankings():
    r = rng(34)
    unis = ["Northbridge", "Eastfield", "Westmoor", "Southgate", "Lakeside", "Hillcrest", "Riverview", "Kingsport", "Oakridge", "Pinehurst", "Clearwater", "Stonebrook"]
    score = r.uniform(60, 90, len(unis))
    rows = []
    for year in range(2016, 2026):
        score = score + r.normal(0.3, 1.8, len(unis))
        rows += [(year, u, round(float(s), 1)) for u, s in zip(unis, score)]
    return pd.DataFrame(rows, columns=["year", "university", "overall_score"])


SAMPLES: list[Sample] = [
    Sample("energy_flow", "sankey", "National energy flows", "Energy", "Primary energy sources through conversion to end-use sectors (TWh).", energy_flow),
    Sample("customer_journey", "sankey", "E-commerce customer journey", "Marketing", "Visitor paths from acquisition channel to purchase or exit.", customer_journey),
    Sample("employee_mobility", "sankey", "Employee mobility between departments", "Human resources", "Internal transfers between departments from 2024 to 2025.", employee_mobility),
    Sample("trade_regions", "chord", "Inter-regional trade", "Finance & trade", "Bilateral trade value between world regions (USD bn).", trade_regions),
    Sample("dept_collaboration", "chord", "Cross-department collaboration", "Human resources", "Shared projects between departments (undirected).", dept_collaboration, options={"directed": False}),
    Sample("performance_transitions", "alluvial", "Employee performance transitions", "Human resources", "How 1,200 employees' ratings moved across three review cycles.", performance_transitions, mapping={"stages": ["rating_2023", "rating_2024", "rating_2025"], "value": None}),
    Sample("segment_migration", "alluvial", "Customer segment migration", "Marketing", "RFM segment movement across three quarters.", segment_migration, mapping={"stages": ["segment_q1", "segment_q2", "segment_q3"], "value": "customers"}),
    Sample("patient_outcomes", "parallel_sets", "Hospital admissions and outcomes", "Healthcare", "Patients by age group, admission type, treatment and discharge outcome.", patient_outcomes, mapping={"stages": ["age_group", "admission_type", "treatment", "outcome"], "value": "patients"}),
    Sample("student_pathways", "parallel_sets", "Student pathways", "Education", "Program, enrollment mode, financial aid and outcome.", student_pathways, mapping={"stages": ["program", "enrollment", "financial_aid", "outcome"], "value": "students"}),
    Sample("web_navigation", "circular_sankey", "Website navigation loops", "Digital analytics", "Page-to-page transitions including back-and-forth loops.", web_navigation),
    Sample("recycling_loop", "circular_sankey", "Circular materials economy", "Logistics & sustainability", "Material flows with recycling loops back into manufacturing (kt).", recycling_loop),
    Sample("country_trade", "geo_flow", "Country export flows", "Finance & trade", "Exports between 15 economies; locations resolved from country names.", country_trade),
    Sample("shipping_routes", "geo_flow", "Container shipping lanes", "Logistics", "Major port-to-port container lanes with coordinates (thousand TEU).", shipping_routes, options={"curvature": 0.15}),
    Sample("research_collaboration", "force_network", "Research co-authorship network", "Research", "Co-authored papers among researchers at five institutions.", research_collaboration, mapping={"source": "author", "target": "coauthor", "value": "joint_papers", "group": "institution"}),
    Sample("supply_network", "force_network", "Multi-tier supply network", "Supply chain", "Shipments from mines through smelters and components to assembly and distribution.", supply_network, mapping={"source": "supplier", "target": "customer", "value": "shipments", "group": "tier"}, options={"directed": True, "color_by": "group"}),
    Sample("dept_communication", "edge_bundling", "Internal communication", "Human resources", "Messages between employees grouped by department.", dept_communication),
    Sample("skill_relationships", "edge_bundling", "Skills and competency relationships", "Human resources", "How often skills co-occur in job profiles, grouped by domain.", skill_relationships),
    Sample("character_cooccurrence", "arc_diagram", "Story character co-occurrence", "Media & research", "Scenes shared by characters, grouped by faction.", character_cooccurrence, mapping={"source": "character", "target": "appears_with", "value": "scenes", "group": "faction"}),
    Sample("process_dependencies", "arc_diagram", "Service process handoffs", "Operations", "Ticket handoffs between process steps including rework loops.", process_dependencies, mapping={"source": "from_step", "target": "to_step", "value": "tickets", "group": "phase"}, options={"order": "data order"}),
    Sample("employee_skills", "bipartite", "Employees and skills", "Human resources", "Skill proficiency (1–5) per employee.", employee_skills, options={"left_label": "Employees", "right_label": "Skills"}),
    Sample("customer_products", "bipartite", "Customer segments and products", "Banking", "Accounts held per customer segment and product.", customer_products, options={"left_label": "Segments", "right_label": "Products"}),
    Sample("email_matrix", "adjacency_matrix", "Email traffic between departments", "Human resources", "Directed email counts between departments (asymmetric).", email_matrix),
    Sample("copurchase_matrix", "adjacency_matrix", "Product co-purchase affinity", "Retail", "Baskets containing both products.", copurchase_matrix, options={"mirror": True, "annotate": True}),
    Sample("budget_hierarchy", "sunburst", "Corporate budget allocation", "Finance", "Budget (USD m) by division, department and team.", budget_hierarchy, mapping={"levels": ["division", "department", "team"], "value": "budget_musd"}),
    Sample("product_hierarchy", "sunburst", "Retail revenue by category", "Retail", "Revenue by category, subcategory and product line.", product_hierarchy, mapping={"levels": ["category", "subcategory", "product_line"], "value": "revenue_usd"}),
    Sample("org_headcount", "circle_packing", "Organization headcount", "Human resources", "Headcount by division, team and region.", org_headcount, mapping={"levels": ["division", "team", "region"], "value": "headcount"}),
    Sample("portfolio_holdings", "circle_packing", "Investment portfolio", "Finance", "Holdings (USD m) by asset class and sector.", portfolio_holdings, mapping={"levels": ["asset_class", "sector", "holding"], "value": "value_musd"}),
    Sample("employee_metrics", "parallel_coordinates", "Employee performance metrics", "Human resources", "Tenure, performance, engagement, training, salary and absence for 300 employees.", employee_metrics, mapping={"dimensions": ["tenure_years", "performance_score", "engagement_index", "training_hours", "salary_usd", "absence_days"], "color": "department", "label": "employee_id"}),
    Sample("laptop_specs", "parallel_coordinates", "Laptop product specifications", "Retail & product", "Weight, memory, price, battery and benchmark across segments.", laptop_specs, mapping={"dimensions": ["weight_kg", "ram_gb", "price_usd", "battery_hours", "benchmark_score"], "color": "segment", "label": "model"}),
    Sample("product_ownership", "upset", "Overlapping product ownership", "Banking", "Which combinations of products 4,000 customers hold.", product_ownership, mapping={"sets": ["has_checking", "has_savings", "has_credit_card", "has_mortgage", "has_investments", "has_insurance"], "element": None, "set_name": None}),
    Sample("comorbidities", "upset", "Patient comorbidities", "Healthcare", "Co-occurring chronic conditions in 3,000 patients.", comorbidities, mapping={"sets": ["hypertension", "diabetes", "obesity", "ckd", "copd", "depression"], "element": None, "set_name": None}),
    Sample("genre_streams", "streamgraph", "Music streaming by genre", "Media", "Monthly streams (millions) by genre, 2021–2024.", genre_streams),
    Sample("channel_sales", "streamgraph", "Historical sales composition", "Retail", "Weekly sales by channel with holiday peaks.", channel_sales),
    Sample("market_share", "bump_chart", "Smartphone brand rankings", "Business analytics", "Quarterly market-share ranking of ten brands.", market_share),
    Sample("league_standings", "bump_chart", "League standings by matchday", "Sports", "Cumulative points ranking of eight teams.", league_standings, mapping={"time": "matchday", "category": "team", "value": "points", "rank": None}),
    Sample("university_rankings", "bump_chart", "University rankings", "Education", "Annual overall score ranking of twelve universities.", university_rankings, mapping={"time": "year", "category": "university", "value": "overall_score", "rank": None}),
]
SAMPLES_BY_ID = {s.id: s for s in SAMPLES}


def for_chart(chart_id: str) -> list[Sample]:
    return [s for s in SAMPLES if s.chart == chart_id]


@lru_cache(maxsize=64)
def _load(sample_id: str) -> pd.DataFrame:
    return SAMPLES_BY_ID[sample_id].build()


def load(sample_id: str) -> pd.DataFrame:
    return _load(sample_id).copy()


def template(chart_id: str) -> pd.DataFrame:
    """Small blank-ish template showing the expected columns for a chart (first sample, 5 rows)."""
    return load(for_chart(chart_id)[0].id).head(5)
