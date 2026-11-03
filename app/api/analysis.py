import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.services.llm_extractor import extract_sla_data

router = APIRouter(prefix="/analyze", tags=["Analysis"])

@router.post("/{contract_id}")
async def start_analysis(contract_id: str, db: Session = Depends(get_db)):
    """
    Executes the backend analysis workflow:
    1. Regex VIN Extraction
    2. LLM / Heuristic SLA Analysis
    3. Vehicle Lookup & Recalls
    4. Market Valuation & Scoring
    """
    try:
        c_uuid = uuid.UUID(contract_id)
    except Exception:
        c_uuid = contract_id

    result = extract_sla_data(db, c_uuid)
    
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    
    return result
