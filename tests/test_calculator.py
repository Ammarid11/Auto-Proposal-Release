from engine.calculator import calculate_proposal


def test_standard_web_application_pricing():
    lead = {
        "id": "12345678-abcd-efgh",
        "client_name": "PT Nusantara Logistik",
        "project_title": "Sistem Manajemen Gudang",
        "project_type": "Custom Web Application",
        "urgency": "standard",
        "addons": [],
        "extra_pages": 0,
    }
    result = calculate_proposal(lead)

    assert result["total_price"] > 0
    assert result["dp_amount"] + result["final_payment"] == result["total_price"]
    assert result["estimated_days"] >= 1
    assert len(result["line_items"]) >= 1


def test_express_urgency_increases_total_price():
    base_lead = {
        "id": "abcdef12-3456-7890",
        "client_name": "Klinik Sehat",
        "project_title": "Portal Reservasi",
        "project_type": "Custom Web Application",
        "urgency": "standard",
        "addons": ["Sistem Login & Multi-Role"],
        "extra_pages": 2,
    }
    express_lead = {**base_lead, "urgency": "express"}

    standard_res = calculate_proposal(base_lead)
    express_res = calculate_proposal(express_lead)

    assert express_res["total_price"] > standard_res["total_price"]