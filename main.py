import uuid
import os
import shutil
import traceback
import logging
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Database & Models
from app.database import SessionLocal, engine
from app import models, schemas

# Services
from app.marketcheck_service import get_market_valuation, calculate_fairness_score
from app.services.ocr_engine import extract_text_from_pdf
from app.services.llm_extractor import extraction_chain, get_nhtsa_recalls
from app.services.vehicle_service import get_vehicle_details
from app.utils.vin_validator import extract_vin_with_regex

# Import the robust extraction and chat logic
from app.services.negotiation_engine import generate_negotiation_plan, extract_financials_robust, chat_with_negotiator
from app.services.llm_config import chat_llm, llm_extraction

from app.api.upload import router as upload_router
from app.api.analysis import router as analysis_router

load_dotenv()

# Initialize DB Tables
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="LeaseGuard Pro API", description="AI LLM-Based Car Lease Contract Review and Negotiation Assistant")

app.include_router(upload_router)
app.include_router(analysis_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def clean_currency(value):
    if value is None or str(value).strip().lower() in ["not specified", "none", "", "nan", "null"]:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).replace('$', '').replace('₹', '').replace('Rs.', '').replace('Rs', '').replace(',', '').strip()
    try:
        return float(cleaned)
    except ValueError:
        return 0.0

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- 0. HEALTH CHECK ---
@app.get("/")
@app.get("/health")
def health_check():
    return {
        "status": "online",
        "service": "LeaseGuard Pro API",
        "version": "1.0.0",
        "database": engine.dialect.name,
        "llm_active": llm_extraction.is_active
    }

# --- 1. MAIN PROCESSING ENDPOINT ---
@app.post("/process-contract", response_model=schemas.ProcessContractResponse)
def process_contract(user_id: uuid.UUID, file: UploadFile = File(...), db: Session = Depends(get_db)):
    temp_filename = f"temp_{uuid.uuid4()}.pdf"
    
    try:
        # 0. User Safety Net
        user = db.query(models.User).filter(models.User.id == user_id).first()
        if not user:
            user = models.User(id=user_id, email=f"auto_{str(user_id)[:8]}@example.com", full_name="Auto-Generated User")
            db.add(user)
            db.commit()

        # 1. Save file
        with open(temp_filename, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # 2. OCR & VIN
        raw_text = extract_text_from_pdf(temp_filename)
        if not raw_text or not raw_text.strip():
            raise HTTPException(status_code=400, detail="OCR text extraction failed: no readable text found in document.")
        
        vin = extract_vin_with_regex(raw_text)
        
        # 3. Specs & Extraction
        vehicle_info = get_vehicle_details(vin) if vin else {}
        
        # Extract general terms via LLM / fallback engine
        sla_results = extraction_chain.invoke({"text": raw_text})
        sla_data = sla_results.model_dump() if hasattr(sla_results, 'model_dump') else sla_results
        
        # 4. Resolve Identity
        v_make = (vehicle_info.get('make') if vehicle_info else None) or sla_data.get('make') or "Honda"
        v_model = (vehicle_info.get('model') if vehicle_info else None) or sla_data.get('model') or "Civic"
        v_year = (vehicle_info.get('year') if vehicle_info else None) or sla_data.get('year') or 2024
        
        # Ensure Vehicle Exists in DB
        vehicle_id = None
        if vin:
            existing_vehicle = db.query(models.Vehicle).filter(models.Vehicle.vin == vin).first()
            if existing_vehicle:
                vehicle_id = existing_vehicle.id
            else:
                new_vehicle = models.Vehicle(
                    id=uuid.uuid4(),
                    vin=vin,
                    make=v_make,
                    model=v_model,
                    year=int(v_year) if str(v_year).isdigit() else None
                )
                db.add(new_vehicle)
                db.commit()
                db.refresh(new_vehicle)
                vehicle_id = new_vehicle.id

        # 5. Market Valuation (Standardized to INR)
        raw_miles = sla_data.get("mileage_allowance_yr") or sla_data.get("mileage_limit") or 12000
        clean_miles = int(''.join(filter(str.isdigit, str(raw_miles)))) if any(c.isdigit() for c in str(raw_miles)) else 12000
        
        market_info = get_market_valuation(vin=vin, make=v_make, model=v_model, year=v_year, miles=clean_miles)
        market_price = market_info.get("marketcheck_price", 0) if market_info else 0

        # 6. Scoring & Financial Extraction
        financials = extract_financials_robust(raw_text)
        dealer_price = financials.get("dealer_price", 0.0)
        buyout_price = financials.get("buyout_price", 0.0)
        raw_dealer_price = financials.get("raw_dealer_price", 0.0)
        raw_buyout_price = financials.get("raw_buyout_price", 0.0)
        currency = sla_data.get("currency") or financials.get("currency") or ("USD" if "$" in raw_text and "₹" not in raw_text else "INR")

        # Implied fallback if dealer price was omitted from text
        if dealer_price == 0:
            mp_val = clean_currency(sla_data.get("monthly_payment"))
            dp_val = clean_currency(sla_data.get("down_payment"))
            rv_val = clean_currency(sla_data.get("residual_value"))
            term_val_temp = int(float(clean_currency(sla_data.get("term_months")))) or 36
            if mp_val > 0 and (rv_val > 0 or buyout_price > 0):
                dealer_price = (mp_val * term_val_temp) + dp_val + (rv_val or buyout_price)
                if currency == "USD":
                    raw_dealer_price = round(dealer_price / 87.50, 2)
                else:
                    raw_dealer_price = dealer_price

        apr_raw = sla_data.get("apr_percent")
        apr_val = clean_currency(apr_raw) if (apr_raw is not None and str(apr_raw).lower() not in ["none", "nan", "null", ""]) else 0.0
        fees_val = clean_currency(sla_data.get("fees_total"))
        if fees_val == 0:
            fees_val = clean_currency(sla_data.get("early_termination_fee")) or clean_currency(sla_data.get("disposition_fee")) or (500.0 * (87.50 if currency == "USD" else 1.0))
        term_val = int(float(clean_currency(sla_data.get("term_months")))) or 36

        score_data = calculate_fairness_score(
            contract_data=sla_data,
            market_price=market_price,
            dealer_price=dealer_price,
            apr=apr_val,
            fees=fees_val,
            term=term_val
        )
        
        fairness_score = score_data.get("final", 50)
        price_score = score_data.get("price_score", 0)
        apr_score = score_data.get("apr_score", 0)
        fee_score = score_data.get("fee_score", 0)
        term_score = score_data.get("term_score", 0)
        score_reasoning = score_data.get("reasoning", "")

        # 7. Strategy & Recalls
        recalls = get_nhtsa_recalls(v_make, v_model, v_year) if v_make != "Unknown" else []
        
        intents_report, _ = generate_negotiation_plan(
            sla_data, 
            vehicle_info, 
            market_price=market_price
        )

        contract_profile = {
            "vin": vin,
            "make": v_make,
            "model": v_model,
            "year": v_year,
            "currency": currency,
            "market_value": market_price,
            "dealer_price": dealer_price,
            "buyout_price": buyout_price or clean_currency(sla_data.get("residual_value")),
            "raw_dealer_price": raw_dealer_price,
            "raw_buyout_price": raw_buyout_price,
            "recalls": recalls
        }

        # 8. Database Persistence
        contract_id = uuid.uuid4()
        new_contract = models.Contract(
            id=contract_id, 
            user_id=user_id, 
            doc_status="completed", 
            vin=vin, 
            vehicle_make=v_make, 
            vehicle_model=v_model, 
            vehicle_year=int(v_year) if str(v_year).isdigit() else None,
            market_value=market_price,
            vehicle_id=vehicle_id,
            raw_text=raw_text,
            dealer_offer_name=f"{v_year} {v_make} {v_model} Lease",
            contract_type="lease",
            locale="en_US" if currency == "USD" else "en_IN"
        )
        db.add(new_contract)
        db.flush() 

        new_sla = models.ContractSLA(
            id=uuid.uuid4(), 
            contract_id=contract_id, 
            fairness_score=fairness_score,
            negotiation_report=intents_report, 
            monthly_payment=str(sla_data.get("monthly_payment") or ""),
            residual_value=clean_currency(sla_data.get("residual_value")),
            down_payment=clean_currency(sla_data.get("down_payment")),
            apr_percent=apr_val if apr_val > 0 else None,
            term_months=term_val,
            llm_summary=score_reasoning,
            dealer_price=dealer_price,
            buyout_price=buyout_price or clean_currency(sla_data.get("residual_value")),
            mileage_allowance_yr=clean_miles,
            late_fee_policy=str(sla_data.get("late_fee_policy") or ""),
            maintenance_resp=str(sla_data.get("maintenance_resp") or ""),
            warranty_summary=str(sla_data.get("warranty_summary") or ""),
            contract_data=sla_data
        )
        db.add(new_sla)
        db.commit()

        # 9. Return to Frontend
        return {
            "status": "success",
            "contract_id": str(contract_id),
            "contract_profile": {
                **contract_profile,
                "score": fairness_score,
                "sla": sla_data,
                "breakdown": {
                    "price_score": price_score,
                    "apr_score": apr_score,
                    "fee_score": fee_score,
                    "term_score": term_score
                }
            }
        }
    except Exception as e:
        db.rollback()
        logging.error(f"FATAL ERROR: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if 'temp_filename' in locals() and os.path.exists(temp_filename):
            try:
                os.remove(temp_filename)
            except Exception:
                pass

# --- 2. INTERACTIVE CHAT ENDPOINT ---
@app.post("/contracts/{contract_id}/chat")
def chat_with_contract(contract_id: str, message_payload: dict, db: Session = Depends(get_db)):
    user_message = message_payload.get("message")
    if not user_message:
        raise HTTPException(status_code=400, detail="Message is required")
    
    # 1. Fetch existing chat history
    try:
        c_uuid = uuid.UUID(contract_id)
    except Exception:
        c_uuid = contract_id

    thread = db.query(models.NegotiationThread).filter(models.NegotiationThread.contract_id == c_uuid).first()
    history = []
    if thread:
        msgs = db.query(models.NegotiationMessage).filter(models.NegotiationMessage.thread_id == thread.id).order_by(models.NegotiationMessage.sent_at.asc()).all()
        history = [{"role": m.sender_role, "content": m.body} for m in msgs]

    # 2. Invoke negotiation reasoning engine
    ai_response_text = chat_with_negotiator(db, c_uuid, user_message, history)

    # 3. Save conversation to database
    contract_info = db.query(models.Contract).filter(models.Contract.id == c_uuid).first()
    if not thread and contract_info:
        thread = models.NegotiationThread(id=uuid.uuid4(), user_id=contract_info.user_id, contract_id=c_uuid, subject="Negotiation Session", channel="chat")
        db.add(thread)
        db.commit()
        db.refresh(thread)
    
    if thread:
        db.add(models.NegotiationMessage(id=uuid.uuid4(), thread_id=thread.id, sender_role="user", body=user_message))
        db.add(models.NegotiationMessage(id=uuid.uuid4(), thread_id=thread.id, sender_role="assistant", body=ai_response_text))
        db.commit()

    return {"response": ai_response_text}

# --- 3. CHAT HISTORY ENDPOINT ---
@app.get("/contracts/{contract_id}/chat/history")
def get_chat_history(contract_id: str, db: Session = Depends(get_db)):
    try:
        c_uuid = uuid.UUID(contract_id)
    except Exception:
        c_uuid = contract_id

    thread = db.query(models.NegotiationThread).filter(models.NegotiationThread.contract_id == c_uuid).first()
    if not thread:
        return {"contract_id": str(contract_id), "history": []}

    messages = db.query(models.NegotiationMessage).filter(models.NegotiationMessage.thread_id == thread.id).order_by(models.NegotiationMessage.sent_at.asc()).all()

    return {
        "contract_id": str(contract_id),
        "history": [{"sender": m.sender_role, "content": m.body, "timestamp": m.sent_at.isoformat()} for m in messages]
    }
