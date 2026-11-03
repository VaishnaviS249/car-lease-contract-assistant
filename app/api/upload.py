import os
import uuid
import shutil
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Contract, User
from app.services.ocr_engine import extract_text_from_pdf

router = APIRouter(prefix="/contracts", tags=["Contracts"])

@router.post("/upload")
async def upload_contract(file: UploadFile = File(...), user_id: str = None, db: Session = Depends(get_db)):
    os.makedirs("uploads", exist_ok=True)
    file_location = os.path.join("uploads", file.filename)
    with open(file_location, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    text_content = extract_text_from_pdf(file_location)
    if not text_content:
        raise HTTPException(status_code=400, detail="Failed to extract text from document.")

    u_id = uuid.UUID(user_id) if user_id else uuid.uuid4()
    user = db.query(User).filter(User.id == u_id).first()
    if not user:
        user = User(id=u_id, email=f"user_{str(u_id)[:8]}@example.com", full_name="Lease User")
        db.add(user)
        db.commit()

    contract_id = uuid.uuid4()
    new_contract = Contract(
        id=contract_id,
        user_id=u_id,
        doc_status="uploaded",
        raw_text=text_content
    )
    db.add(new_contract)
    db.commit()
    db.refresh(new_contract)

    return {"id": str(new_contract.id), "status": "uploaded", "message": "OCR Extraction Complete"}
