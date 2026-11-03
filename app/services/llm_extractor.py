import os
import re
import json
import uuid
import requests
import logging
from sqlalchemy.orm import Session
from langchain_core.prompts import ChatPromptTemplate

# Internal Imports
from app.schemas import ContractSLA
from app.models import Contract, ContractSLA as ContractSLAModel, Vehicle, Extraction
from app.services.negotiation_engine import generate_negotiation_plan
from app.services.llm_config import llm_extraction, chat_llm
from app.marketcheck_service import get_market_valuation
from app.utils.vin_validator import extract_vin_with_regex

logger = logging.getLogger(__name__)

# Currency rate
USD_INR_RATE = 87.50

# --- EXTRACTION PROMPT ---
SLA_PROMPT = """
You are a Lease Audit Expert. Extract the following lease details from the contract text provided.
If a value is not explicitly found, use your reasoning to find synonyms.

### FIELD MAPPING GUIDE:
1. Make & Model & Year: Identify the vehicle's year, manufacturer make, and model name.
2. APR: Look for 'Money Factor' (multiply by 2400 to get APR), 'Rent Charge', 'Interest Rate', or 'Lease Rate'.
3. Term: Look for 'Number of Months' or 'Lease Period' (e.g., 24, 36, 48).
4. Monthly Payment: Extract the 'Base Monthly Payment' or 'Monthly Lease Amount'.
5. Down Payment: Look for 'Capitalized Cost Reduction', 'Security Deposit', 'Deposit Amount', or 'Total Amount Due at Signing'.
6. Residual Value: Look for 'Purchase Option Price', 'Purchase Price', 'Buyout Price', or 'Residual Value'.
7. Annual Miles: Look for 'Mileage Allowance', 'Annual Mileage Limit', or 'Miles per Year'.
8. Termination: Look for 'Disposition Fee' or 'Early Termination' terms.
9. Maintenance: Look for 'Service Contract' or 'Lessee Responsibility'.
10. Warranty: Search for 'Manufacturer's Warranty' or 'Remaining Coverage'.
11. Late Fees: Look for 'Late Charge', 'Default Penalty', or 'Late Fee'. Extract the full sentence.

Contract Text:
{text}
"""

extraction_prompt = ChatPromptTemplate.from_template(SLA_PROMPT)

def extract_sla_rule_based(text: str) -> dict:
    """
    Intelligent fallback parser that extracts lease terms from raw contract text using regex and heuristics.
    Supports single-line disclosures, multiline table disclosures, and USD/INR currency standardization.
    """
    data = {}
    clean_text = text or ""
    
    # Currency context detection
    is_usd = "$" in clean_text and "₹" not in clean_text and "INR" not in clean_text
    usd_multiplier = USD_INR_RATE if is_usd else 1.0

    # 1. Year
    yr_lbl = re.search(r'YEAR:\s*[-:]*\s*([0-9]{4})', clean_text, re.IGNORECASE)
    if yr_lbl:
        data["year"] = int(yr_lbl.group(1))
    else:
        year_match = re.search(r'\b(20[12][0-9])\b', clean_text)
        data["year"] = int(year_match.group(1)) if year_match else 2024

    # 2. Make & Model
    mk_lbl = re.search(r'MAKE:\s*[-:]*\s*([A-Za-z]+)', clean_text, re.IGNORECASE)
    md_lbl = re.search(r'MODEL:\s*[-:]*\s*([A-Za-z0-9\s\-]+?)(?:\n|MILEAGE|COLOR|YEAR)', clean_text, re.IGNORECASE)
    if mk_lbl:
        data["make"] = mk_lbl.group(1).strip()
    if md_lbl:
        data["model"] = md_lbl.group(1).strip()

    if not data.get("make") or not data.get("model"):
        known_makes = [
            "Honda", "Toyota", "Ford", "Chevrolet", "BMW", "Mercedes-Benz", "Mercedes", "Audi",
            "Hyundai", "Kia", "Nissan", "Volkswagen", "Tesla", "Subaru", "Mazda", "Lexus",
            "Volvo", "Tata", "Mahindra", "Maruti Suzuki", "Maruti", "Jeep", "Porsche"
        ]
        for make in known_makes:
            pattern = rf'\b{re.escape(make)}\b(?:\s+([A-Za-z0-9\-]+))?'
            m = re.search(pattern, clean_text, re.IGNORECASE)
            if m:
                if not data.get("make"):
                    data["make"] = make
                model_match = re.search(r'(?:Vehicle Model|Model)[:\s]*([A-Za-z0-9\-]+)', clean_text, re.IGNORECASE)
                if not data.get("model"):
                    if model_match and model_match.group(1).lower() not in ["lease", "vehicle", "car", "year", "make", "toyota", "honda"]:
                        data["model"] = model_match.group(1).capitalize()
                    elif m.group(1) and m.group(1).lower() not in ["lease", "vehicle", "car", "agreement", "sedan", "suv", "model"]:
                        data["model"] = m.group(1).capitalize()
                    else:
                        data["model"] = "Model"
                break

    # 3. APR / Money Factor
    apr_match = re.search(r'(?:APR|Interest Rate|Lease Rate)[\s\S]{0,30}?([0-9]+(?:\.[0-9]+)?)\s*%', clean_text, re.IGNORECASE)
    if apr_match:
        data["apr_percent"] = float(apr_match.group(1))
    else:
        mf_match = re.search(r'(?:Money Factor|Rent Charge Factor)[\s\S]{0,30}?(0\.[0-9]{4,6})', clean_text, re.IGNORECASE)
        if mf_match:
            data["apr_percent"] = round(float(mf_match.group(1)) * 2400, 2)
        else:
            data["apr_percent"] = None  # Undisclosed / Hidden by dealer

    # 4. Term Months
    term_match = re.search(r'\b(24|36|39|42|48|60)\s*(?:months?|mos?)\b', clean_text, re.IGNORECASE)
    if term_match:
        data["term_months"] = int(term_match.group(1))
    else:
        # Check date range e.g. "01-01-2024 ... through 01-01-2028"
        date_m = re.search(r'(?:day|date)?\s*([0-9]{2}[-/][0-9]{2}[-/](20[0-9]{2}))[\s\S]{0,60}?through\s*([0-9]{2}[-/][0-9]{2}[-/](20[0-9]{2}))', clean_text, re.IGNORECASE)
        if date_m:
            diff_yrs = max(1, int(date_m.group(4)) - int(date_m.group(2)))
            data["term_months"] = diff_yrs * 12
        else:
            term_label = re.search(r'(?:Lease Term|Number of Months|Term)[\s\S]{0,30}?([0-9]{2})\b', clean_text, re.IGNORECASE)
            if term_label:
                data["term_months"] = int(term_label.group(1))
            else:
                data["term_months"] = 36

    # Helper function for extracting numeric amounts with k / lakh support
    def parse_token(token):
        if not token:
            return None
        s = str(token).lower().replace('$', '').replace('₹', '').replace(',', '').strip()
        mult = 1.0
        if s.endswith('k'):
            mult = 1000.0
            s = s[:-1].strip()
        elif s.endswith('lakh') or s.endswith('lac'):
            mult = 100000.0
            s = s.replace('lakh', '').replace('lac', '').strip()
        elif s.endswith('cr') or s.endswith('crore'):
            mult = 10000000.0
            s = s.replace('crore', '').replace('cr', '').strip()
        try:
            val = float(s) * mult
            if val > 0:
                return val
        except ValueError:
            return None
        return None

    def find_amount(patterns):
        for pat in patterns:
            m = re.search(pat, clean_text, re.IGNORECASE)
            if m:
                for g in m.groups():
                    val = parse_token(g)
                    if val is not None and val > 0:
                        return val
        return None

    # 5. Monthly Payment
    mp_raw = find_amount([
        r'([0-9]+(?:\.[0-9]+)?\s*k?)\s*(?:\/|\s*per\s*)\s*Month',
        r'(?:Monthly Lease Amount|Base Monthly Payment|Monthly Payment|Monthly Lease Payment|Payment of)[\s\S]{0,35}?(?:[\$₹]|USD|INR)?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?|[0-9]+(?:\.[0-9]+)?\s*k\b|[0-9]+(?:\.[0-9]{2})?)',
        r'Payment of[\s\S]{0,30}?(?:[\$₹]|USD|INR)?\s*([0-9,]+(?:\.[0-9]{2})?)\s*(?:per month|each month|\/month)'
    ])
    if mp_raw:
        data["raw_monthly_payment"] = mp_raw
        data["monthly_payment"] = round(mp_raw * usd_multiplier, 2)
    else:
        data["raw_monthly_payment"] = None
        data["monthly_payment"] = None

    # 6. Down Payment / Deposit
    dp_raw = find_amount([
        r'(?:security deposit|deposit|refundable deposit)[\s\S]{0,60}?(?:amount of\s*|of\s*)?([0-9]+(?:\.[0-9]+)?\s*k\b|[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{2})?|[0-9]{3,})',
        r'(?:Deposit Amount|Security Deposit|Down Payment|Capitalized Cost Reduction|Cap Cost Reduction|Due at Signing)[\s\S]{0,35}?(?:[\$₹]|USD|INR)?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?|[0-9]+(?:\.[0-9]+)?\s*k\b|[0-9]{2,}(?:\.[0-9]{2})?)',
        r'Total Due at Delivery[\s\S]{0,30}?(?:[\$₹]|USD|INR)?\s*([0-9,]+(?:\.[0-9]{2})?)'
    ])
    if dp_raw:
        data["raw_down_payment"] = dp_raw
        data["down_payment"] = round(dp_raw * usd_multiplier, 2)
    else:
        data["raw_down_payment"] = 0.0
        data["down_payment"] = 0.0

    # 7. Residual Value / Buyout / Purchase Price
    has_no_buyout = re.search(r'\b(?:will not have the option to purchase|no option to purchase|no buyout option|not have any option to purchase)\b', clean_text, re.IGNORECASE)
    if has_no_buyout:
        data["raw_residual_value"] = "No Purchase Option"
        data["residual_value"] = 0.0
        data["purchase_option_price"] = 0.0
        data["buyout_price"] = "No Purchase Option"
    else:
        rv_raw = find_amount([
            r'(?:Purchase Price|Purchase Option Price|Buyout Price|Buyout Option|Residual Value|Vehicle Residual|End of Term Value)[\s\S]{0,50}?(?:[\$₹]|USD|INR)?\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{2})?|[0-9]{4,}(?:\.[0-9]{2})?)'
        ])
        if rv_raw:
            data["raw_residual_value"] = rv_raw
            data["residual_value"] = round(rv_raw * usd_multiplier, 2)
            data["purchase_option_price"] = round(rv_raw * usd_multiplier, 2)
            data["buyout_price"] = round(rv_raw * usd_multiplier, 2)
        else:
            data["raw_residual_value"] = 0.0
            data["residual_value"] = 0.0
            data["purchase_option_price"] = 0.0
            data["buyout_price"] = 0.0

    # 8. Annual Mileage
    if re.search(r'\bunlimited\s*(?:miles|km|mileage)\b', clean_text, re.IGNORECASE):
        data["mileage_allowance_yr"] = "Unlimited"
    else:
        miles_match = re.search(r'(?:Annual Mileage Limit|Annual Mileage|Mileage Allowance|Annual Miles|Miles per Year)[\s\S]{0,35}?([0-9]{1,3}(?:,[0-9]{3})*|[0-9]{4,})', clean_text, re.IGNORECASE)
        if miles_match:
            data["mileage_allowance_yr"] = int(miles_match.group(1).replace(',', ''))
        else:
            data["mileage_allowance_yr"] = 12000

    # 9. Mileage Overage Fee
    overage_match = re.search(r'(?:Excess Mileage Charge|Overage Fee|per excess (?:mile|km))[\s\S]{0,35}?(?:[\$₹]|USD|INR)?\s*(0\.[0-9]{2}|[0-9]+(?:\.[0-9]{2})?)', clean_text, re.IGNORECASE)
    if overage_match:
        data["mileage_overage_fee"] = float(overage_match.group(1))
    else:
        data["mileage_overage_fee"] = 0.25 if is_usd else 12.0

    # 10. Late Fee Policy
    late_sentence = re.search(r'([^\n.]*late fee of\s*[\$₹]?[0-9,]+(?:\.[0-9]{2})?[^\n.]*(?:\.[^\n.]*)?)', clean_text, re.IGNORECASE)
    if late_sentence:
        data["late_fee_policy"] = late_sentence.group(1).strip()
    else:
        late_general = re.search(r'([^:\n.]*(?:late (?:fee|charge)|default penalty)[^.\n]*(?:\.[^\n.]*)?)', clean_text, re.IGNORECASE)
        if late_general and len(late_general.group(1).strip()) > 15:
            data["late_fee_policy"] = late_general.group(1).strip()
        else:
            data["late_fee_policy"] = "Standard 5-day grace period, late penalty applies if past due."

    # 11. Early Termination
    early_sentence = re.search(r'([^\n.]*early termination fee of\s*[\$₹]?[0-9,]+(?:\.[0-9]{2})?[^\n.]*(?:\.[^\n.]*)?)', clean_text, re.IGNORECASE)
    if early_sentence:
        data["early_termination_fee"] = early_sentence.group(1).strip()
    else:
        early_general = re.search(r'([^:\n.]*early termination[^.\n]*(?:\.[^\n.]*)?)', clean_text, re.IGNORECASE)
        if early_general and len(early_general.group(1).strip()) > 15:
            data["early_termination_fee"] = early_general.group(1).strip()
        else:
            data["early_termination_fee"] = "No cancellation period prior to end of term; early termination requires Lessor consent."

    # 12. Maintenance & Warranty
    maint_match = re.search(r'([^\n.]*responsible for[^\n.]*maintenance[^\n.]*)', clean_text, re.IGNORECASE)
    if maint_match:
        data["maintenance_resp"] = maint_match.group(1).strip()
    else:
        data["maintenance_resp"] = "Lessee agrees at its expense to maintain vehicle in good running order."

    if re.search(r'("as is" condition|as-is condition|as is|no warranty)', clean_text, re.IGNORECASE):
        data["warranty_summary"] = "Sold 'As-Is' (No Warranty Provided by Lessor)"
    else:
        warr_match = re.search(r'([^\n.]*warranty[^\n.]*)', clean_text, re.IGNORECASE)
        if warr_match and len(warr_match.group(1).strip()) > 15:
            data["warranty_summary"] = warr_match.group(1).strip()
        else:
            data["warranty_summary"] = "Standard Manufacturer Factory Warranty (3-Year / 36,000 Miles)."

    data["currency"] = "USD" if is_usd else "INR"
    return data

class ExtractionChainWrapper:
    def invoke(self, inputs: dict):
        raw_text = inputs.get("text", "")
        if llm_extraction.is_active:
            try:
                chain = extraction_prompt | llm_extraction.with_structured_output(ContractSLA)
                res = chain.invoke(inputs)
                if hasattr(res, "model_dump"):
                    return res
                if isinstance(res, dict) and any(res.values()):
                    return ContractSLA(**res)
            except Exception as e:
                logger.warning(f"Live Gemini extraction encountered: {e}. Falling back to rule-based engine.")

        # Fallback to enhanced rule-based parser
        parsed = extract_sla_rule_based(raw_text)
        return ContractSLA(**parsed)

extraction_chain = ExtractionChainWrapper()

# --- UTILITIES ---
def get_nhtsa_vehicle_data(vin: str):
    if not vin or len(str(vin)) != 17:
        return {}
    url = f"https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}?format=json"
    try:
        response = requests.get(url, timeout=(2, 2))
        data = response.json()
        if "Results" in data and len(data["Results"]) > 0:
            res = data["Results"][0]
            make = res.get("Make")
            model = res.get("Model")
            year = res.get("ModelYear")
            if make and model:
                return {
                    "make": make,
                    "model": model,
                    "year": year
                }
    except Exception:
        pass
    return {}

def get_nhtsa_recalls(make: str, model: str, year: str):
    if not all([make, model, year]):
        return []
    clean_make, clean_model, clean_year = str(make).upper(), str(model).upper(), str(year)
    url = f"https://api.nhtsa.gov/recalls/recallsByVehicle?make={clean_make}&model={clean_model}&modelYear={clean_year}&format=json"
    try:
        response = requests.get(url, timeout=(2, 2))
        data = response.json()
        results = data.get("results", [])
        return [{"component": r.get("Component"), "summary": (r.get("Summary") or "")[:200] + "..."} for r in results]
    except Exception:
        return []

# --- MAIN EXECUTOR ---
def extract_sla_data(db: Session, contract_id: str):
    contract = db.query(Contract).filter(Contract.id == contract_id).first()
    if not contract or not contract.raw_text:
        return {"error": "No OCR text found."}

    try:
        vin_found = extract_vin_with_regex(contract.raw_text)
        vehicle_details = get_nhtsa_vehicle_data(vin_found) if vin_found else {}

        market_info = get_market_valuation(
            vin=vin_found, 
            make=vehicle_details.get("make") if vehicle_details else None, 
            model=vehicle_details.get("model") if vehicle_details else None, 
            year=vehicle_details.get("year") if vehicle_details else None
        )
        market_price = market_info.get("marketcheck_price", 0)

        result = extraction_chain.invoke({"text": contract.raw_text})
        sla_dict = result.model_dump() if hasattr(result, 'model_dump') else result

        flags, score = generate_negotiation_plan(sla_dict, vehicle_details, market_price=market_price)

        recalls = get_nhtsa_recalls(
            vehicle_details.get("make") or sla_dict.get("make"), 
            vehicle_details.get("model") or sla_dict.get("model"), 
            vehicle_details.get("year") or sla_dict.get("year")
        )

        if vin_found:
            vehicle = db.query(Vehicle).filter(Vehicle.vin == vin_found).first()
            if not vehicle:
                vehicle = Vehicle(
                    id=uuid.uuid4(),
                    vin=vin_found,
                    make=vehicle_details.get("make") or sla_dict.get("make"),
                    model=vehicle_details.get("model") or sla_dict.get("model"),
                    year=int(vehicle_details.get("year")) if vehicle_details and str(vehicle_details.get("year")).isdigit() else None
                )
                db.add(vehicle)
                db.flush()
            contract.vehicle_id = vehicle.id
            contract.vin = vin_found

        sla_record = db.query(ContractSLAModel).filter(ContractSLAModel.contract_id == contract.id).first()
        if not sla_record:
            sla_record = ContractSLAModel(id=uuid.uuid4(), contract_id=contract.id)
            db.add(sla_record)

        for key, value in sla_dict.items():
            if hasattr(sla_record, key):
                setattr(sla_record, key, value)
        
        sla_record.fairness_score = score
        sla_record.negotiation_report = flags

        db.add(Extraction(id=uuid.uuid4(), contract_id=contract.id, status="completed", raw_output=sla_dict))
        db.commit()

        return {
            "status": "Success",
            "contract_id": str(contract.id),
            "contract_profile": {
                "vin": vin_found,
                "make": vehicle_details.get("make") or sla_dict.get("make"),
                "model": vehicle_details.get("model") or sla_dict.get("model"),
                "year": vehicle_details.get("year") or sla_dict.get("year"),
                "sla": sla_dict,
                "market_value": market_price,
                "score": score,
                "recalls": recalls
            }
        } 

    except Exception as e:
        db.rollback()
        logger.error(f"Extraction failed: {e}")
        return {"error": str(e)}
