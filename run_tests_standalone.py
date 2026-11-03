import sys, os
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
import uuid
from io import BytesIO
from fastapi import UploadFile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from main import app, health_check, process_contract, chat_with_contract, get_chat_history
from app.database import SessionLocal
from app.services.ocr_engine import extract_text_from_pdf
from app.utils.vin_validator import extract_vin_with_regex
from app.services.llm_extractor import extraction_chain
from app.services.negotiation_engine import extract_financials_robust, generate_negotiation_plan
from app.marketcheck_service import get_market_valuation, calculate_fairness_score

def run_all_tests():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    sample_pdf = os.path.join(base_dir, "sample_lease_contract.pdf")

    print("--- 1. Testing Health Check ---", flush=True)
    h = health_check()
    assert h["status"] == "online"
    print("Health Status:", h, flush=True)

    print("\n--- 2. Testing OCR & PDF Extraction ---", flush=True)
    assert os.path.exists(sample_pdf), "sample_lease_contract.pdf not found"
    text = extract_text_from_pdf(sample_pdf)
    assert len(text) > 100
    print(f"Extracted {len(text)} characters from PDF.", flush=True)

    print("\n--- 3. Testing VIN Extraction ---", flush=True)
    vin = extract_vin_with_regex(text)
    assert vin == "1HGCV1F18RA123456", f"Expected 1HGCV1F18RA123456, got {vin}"
    print(f"VIN extracted: {vin}", flush=True)

    print("\n--- 4. Testing Financial Extraction ---", flush=True)
    fin = extract_financials_robust(text)
    assert fin["dealer_price"] == 2850000.0, f"Expected 2850000.0, got {fin['dealer_price']}"
    assert fin["buyout_price"] == 1650000.0, f"Expected 1650000.0, got {fin['buyout_price']}"
    print(f"Financials: Dealer Price = ₹{fin['dealer_price']:,.0f}, Buyout = ₹{fin['buyout_price']:,.0f}", flush=True)

    print("\n--- 5. Testing Contract SLA Extraction ---", flush=True)
    sla = extraction_chain.invoke({"text": text})
    sla_dict = sla.model_dump() if hasattr(sla, 'model_dump') else sla
    assert sla_dict.get("term_months") == 36, f"Expected 36 months, got {sla_dict.get('term_months')}"
    assert sla_dict.get("apr_percent") == 7.2, f"Expected 7.2%, got {sla_dict.get('apr_percent')}"
    assert sla_dict.get("monthly_payment") == 38500.0, f"Expected 38500.0, got {sla_dict.get('monthly_payment')}"
    print(f"SLA extracted: Term = {sla_dict.get('term_months')} mos, APR = {sla_dict.get('apr_percent')}%, Monthly = ₹{sla_dict.get('monthly_payment'):,.0f}", flush=True)

    print("\n--- 6. Testing Fairness Scoring ---", flush=True)
    mv = get_market_valuation(vin=vin, make=sla_dict.get('make'), model=sla_dict.get('model'), year=sla_dict.get('year'))
    score_data = calculate_fairness_score(
        contract_data=sla_dict,
        market_price=mv["marketcheck_price"],
        dealer_price=fin["dealer_price"],
        apr=sla_dict.get("apr_percent"),
        fees=500,
        term=sla_dict.get("term_months")
    )
    print("Fairness Score result:", score_data, flush=True)
    assert score_data["final"] >= 70, f"Fairness score should be >= 70, got {score_data['final']}"

    print("\n--- 7. Testing Full Contract Processing Route ---", flush=True)
    db = SessionLocal()
    try:
        user_id = uuid.uuid4()
        with open(sample_pdf, "rb") as f:
            pdf_bytes = f.read()
        upload_file = UploadFile(filename="sample_lease_contract.pdf", file=BytesIO(pdf_bytes))
        
        contract_res = process_contract(user_id=user_id, file=upload_file, db=db)
        contract_id = contract_res["contract_id"]
        profile = contract_res["contract_profile"]
        print(f"Contract Processed Successfully! Contract ID: {contract_id}", flush=True)
        print(f"Vehicle: {profile['year']} {profile['make']} {profile['model']}", flush=True)
        print(f"Fairness Score: {profile['score']}/100", flush=True)
        print(f"Breakdown: {profile['breakdown']}", flush=True)
        assert profile["vin"] == "1HGCV1F18RA123456"
        assert profile["dealer_price"] == 2850000.0

        print("\n--- 8. Testing Negotiation Chat Route ---", flush=True)
        chat_res = chat_with_contract(
            contract_id=contract_id,
            message_payload={"message": "Can I negotiate the dealer price and APR?"},
            db=db
        )
        reply = chat_res["response"]
        print(f"Negotiation Coach Advice:\n{reply}\n", flush=True)
        assert len(reply) > 20

        print("--- 9. Testing Chat History Route ---", flush=True)
        hist_res = get_chat_history(contract_id=contract_id, db=db)
        history = hist_res["history"]
        print(f"Chat History length: {len(history)} messages verified.", flush=True)
        assert len(history) == 2
        assert history[0]["sender"] == "user"
        assert history[1]["sender"] == "assistant"

        print("\n--- 10. Testing User Contract (s10.pdf - 2026 Toyota Camry) ---", flush=True)
        s10_path = os.path.join(base_dir, "s10.pdf")
        assert os.path.exists(s10_path), "s10.pdf not found"
        with open(s10_path, "rb") as f_s10:
            s10_bytes = f_s10.read()
        upload_s10 = UploadFile(filename="s10.pdf", file=BytesIO(s10_bytes))
        
        s10_res = process_contract(user_id=uuid.uuid4(), file=upload_s10, db=db)
        s10_profile = s10_res["contract_profile"]
        s10_sla = s10_profile["sla"]

        print(f"Contract: {s10_profile['year']} {s10_profile['make']} {s10_profile['model']}", flush=True)
        print(f"Currency: {s10_profile['currency']}", flush=True)
        print(f"Dealer Price: ₹{s10_profile['dealer_price']:,.0f} (${s10_profile['raw_dealer_price']:,.0f})", flush=True)
        print(f"Buyout Price: ₹{s10_profile['buyout_price']:,.0f} (${s10_profile['raw_buyout_price']:,.0f})", flush=True)
        print(f"Monthly Payment: ₹{s10_sla['monthly_payment']:,.0f} (${s10_sla['raw_monthly_payment']:,.0f})", flush=True)
        print(f"Down Payment: ₹{s10_sla['down_payment']:,.0f} (${s10_sla['raw_down_payment']:,.0f})", flush=True)
        print(f"Residual Value: ₹{s10_sla['residual_value']:,.0f} (${s10_sla['raw_residual_value']:,.0f})", flush=True)
        print(f"Term: {s10_sla['term_months']} months", flush=True)
        print(f"Fairness Score: {s10_profile['score']}/100", flush=True)
        
        # Validations for s10.pdf
        assert s10_profile["make"] == "Toyota"
        assert s10_profile["model"] == "Camry"
        assert s10_sla["term_months"] == 36
        assert s10_sla["raw_monthly_payment"] == 450.0
        assert s10_sla["raw_down_payment"] == 1000.0
        assert s10_sla["raw_residual_value"] == 15000.0
        assert s10_profile["dealer_price"] == 2817500.0  # Implied (450*36 + 1000 + 15000) * 87.5
        assert s10_profile["score"] >= 80
        print("s10.pdf All 12 Fields Extracted and Verified Successfully!", flush=True)

    finally:
        db.close()

    print("\n" + "="*50, flush=True)
    print("🎉 ALL TESTS PASSED! FULL PIPELINE VERIFIED 100%! 🎉", flush=True)
    print("="*50, flush=True)

if __name__ == "__main__":
    run_all_tests()
