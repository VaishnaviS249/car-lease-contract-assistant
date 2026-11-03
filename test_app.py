import os
import sys
import uuid
import pytest
from fastapi.testclient import TestClient

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from main import app
from app.services.ocr_engine import extract_text_from_pdf
from app.utils.vin_validator import extract_vin_with_regex
from app.services.llm_extractor import extraction_chain
from app.services.negotiation_engine import extract_financials_robust, generate_negotiation_plan
from app.marketcheck_service import get_market_valuation, calculate_fairness_score

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert "database" in data

def test_ocr_and_pdf_extraction():
    sample_pdf = "sample_lease_contract.pdf"
    assert os.path.exists(sample_pdf), "sample_lease_contract.pdf must exist"
    text = extract_text_from_pdf(sample_pdf)
    assert len(text) > 100, "Text must be extracted from PDF"
    assert "LEASE" in text.upper()
    assert "HONDA" in text.upper()

def test_vin_extraction():
    text = "MOTOR VEHICLE LEASE AGREEMENT. Vehicle VIN: 1HGCV1F18RA123456. Make: Honda."
    vin = extract_vin_with_regex(text)
    assert vin == "1HGCV1F18RA123456"

def test_financial_extraction():
    text = """
    Gross Capitalized Cost (Dealer Price): ₹2,850,000
    Capitalized Cost Reduction: ₹250,000
    Base Monthly Payment: ₹38,500
    Residual Value: ₹1,650,000
    Lease Term: 36 Months
    """
    fin = extract_financials_robust(text)
    assert fin["dealer_price"] == 2850000.0
    assert fin["buyout_price"] == 1650000.0

def test_fairness_scoring():
    score_data = calculate_fairness_score(
        contract_data={},
        market_price=2850000,
        dealer_price=2850000,
        apr=7.2,
        fees=500,
        term=36
    )
    assert "final" in score_data
    assert score_data["final"] >= 80
    assert score_data["price_score"] == 100

def test_process_contract_endpoint():
    sample_pdf = "sample_lease_contract.pdf"
    user_id = str(uuid.uuid4())
    with open(sample_pdf, "rb") as f:
        response = client.post(
            f"/process-contract?user_id={user_id}",
            files={"file": ("sample_lease_contract.pdf", f, "application/pdf")}
        )
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["status"] == "success"
    assert "contract_id" in res_data
    profile = res_data["contract_profile"]
    assert profile["vin"] == "1HGCV1F18RA123456"
    assert profile["dealer_price"] > 0
    assert profile["score"] > 0

    contract_id = res_data["contract_id"]

    # Test Chat Endpoint
    chat_resp = client.post(
        f"/contracts/{contract_id}/chat",
        json={"message": "How do I negotiate the dealer price and APR?"}
    )
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert "response" in chat_data
    assert len(chat_data["response"]) > 20

    # Test Chat History Endpoint
    hist_resp = client.get(f"/contracts/{contract_id}/chat/history")
    assert hist_resp.status_code == 200
    hist_data = hist_resp.json()
    assert len(hist_data["history"]) >= 2

if __name__ == "__main__":
    pytest.main(["-v", __file__])
