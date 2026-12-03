import json
import math
from pathlib import Path

RULES_PATH = Path(__file__).resolve().parent.parent / "config" / "pricing_rules.json"


def load_rules() -> dict:
    with open(RULES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def calculate_proposal(lead_input: dict) -> dict:
    rules = load_rules()

    pkg_key = lead_input.get("package_type")
    if pkg_key not in rules["base_packages"]:
        raise ValueError(f"Invalid package type: {pkg_key}")

    base = rules["base_packages"][pkg_key]
    line_items = [
        {"item": base["name"], "qty": 1, "subtotal": base["price"], "days": base["days"]}
    ]

    total_price = base["price"]
    total_days = base["days"]

    # PENGAMAN: Gunakan 'or []' agar jika kolom database bernilai NULL (None), loop tetap aman
    addons = lead_input.get("addons") or []
    for addon_key in addons:
        if addon_key in rules["addons"]:
            addon = rules["addons"][addon_key]
            line_items.append({
                "item": addon["name"],
                "qty": 1,
                "subtotal": addon["price"],
                "days": addon["days"]
            })
            total_price += addon["price"]
            total_days += addon["days"]

    # PENGAMAN: Gunakan 'or 0' dan max(0, ...) untuk mencegah NULL atau angka negatif
    extra_pages = max(0, int(lead_input.get("extra_pages") or 0))
    if extra_pages > 0:
        ep_rule = rules["addons"]["extra_page"]
        ep_cost = ep_rule["price"] * extra_pages
        ep_days = ep_rule["days"] * extra_pages
        line_items.append({
            "item": ep_rule["name"],
            "qty": extra_pages,
            "subtotal": ep_cost,
            "days": ep_days
        })
        total_price += ep_cost
        total_days += ep_days

    # PENGAMAN: Gunakan 'or "normal"' jika urgency bernilai NULL
    urgency_key = lead_input.get("urgency") or "normal"
    urgency = rules["urgency_multipliers"].get(urgency_key, rules["urgency_multipliers"]["normal"])

    final_price = math.ceil((total_price * urgency["price_factor"]) / 50000) * 50000
    final_days = max(1, math.ceil(total_days * urgency["time_factor"]))
    dp_amount = int(final_price * 0.5)

    return {
        "client_name": lead_input.get("client_name") or "Klien",
        "project_title": lead_input.get("project_title") or "Pengembangan Sistem",
        "urgency_label": urgency["label"],
        "line_items": line_items,
        "total_price": final_price,
        "dp_amount": dp_amount,
        "final_payment": final_price - dp_amount,
        "estimated_days": final_days
    }