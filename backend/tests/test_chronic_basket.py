"""The chronic-disease basket is additive: acute seed rows stay as they were."""

import json
from collections import Counter
from pathlib import Path

from app.logistics.catalog import medicines

SEED = Path(__file__).resolve().parents[1] / "data" / "seed_districts.json"
CHRONIC = {"Amlodipine 5 mg", "Telmisartan 40 mg", "Metformin 500 mg", "Glimepiride 1 mg", "Atorvastatin 10 mg"}


def _seed() -> dict:
    return json.loads(SEED.read_text(encoding="utf-8"))


def test_catalog_has_twelve_medicines_five_chronic():
    cat = medicines()
    assert len(cat) == 12
    assert {name for name, m in cat.items() if m.get("chronic")} == CHRONIC


def test_every_facility_has_exactly_five_chronic_rows():
    seed = _seed()
    rows = [r for r in seed["medicine_stock"] if r["medicine_name"] in CHRONIC]
    per_facility = Counter(r["facility_id"] for r in rows)
    assert set(per_facility) == {f["id"] for f in seed["facilities"]}
    assert set(per_facility.values()) == {5}
    assert len({(r["facility_id"], r["medicine_name"]) for r in rows}) == len(rows)


def test_chronic_rows_have_at_least_fourteen_and_a_half_days_of_cover():
    for r in _seed()["medicine_stock"]:
        if r["medicine_name"] in CHRONIC:
            assert r["units_remaining"] / r["avg_daily_consumption"] >= 14.5, r


def test_kota_arv_row_and_acute_row_count_unchanged():
    stock = _seed()["medicine_stock"]
    arv = [r for r in stock
           if r["facility_id"] == "kota_phc_4" and r["medicine_name"] == "Anti-Rabies Vaccine (ARV)"]
    assert [(r["units_remaining"], r["avg_daily_consumption"]) for r in arv] == [(7, 6)]
    assert sum(1 for r in stock if r["medicine_name"] not in CHRONIC) == 79
