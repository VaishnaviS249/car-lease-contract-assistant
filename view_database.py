import os
import sys
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from app.database import SessionLocal, engine
from app.models import Contract, ContractSLA, Vehicle, User, NegotiationThread, NegotiationMessage

def view_stored_data():
    print(f"\n========================================================")
    print(f"  ACTIVE DATABASE: {engine.dialect.name.upper()}")
    print(f"========================================================\n")
    
    db = SessionLocal()
    try:
        contracts = db.query(Contract).order_by(Contract.created_at.desc()).all()
        if not contracts:
            print("No contracts found in the database yet.")
            return

        print(f"Found {len(contracts)} stored contract(s):\n")
        for idx, c in enumerate(contracts, 1):
            sla = db.query(ContractSLA).filter(ContractSLA.contract_id == c.id).first()
            thread = db.query(NegotiationThread).filter(NegotiationThread.contract_id == c.id).first()
            
            print(f"--- [Contract #{idx}] ---")
            print(f"  • Contract ID    : {c.id}")
            print(f"  • Date Saved     : {c.created_at}")
            print(f"  • Vehicle        : {c.vehicle_year or ''} {c.vehicle_make or ''} {c.vehicle_model or ''}")
            print(f"  • VIN            : {c.vin or 'N/A'}")
            print(f"  • Market Value   : ₹{c.market_value:,.0f}" if c.market_value else "  • Market Value   : N/A")
            
            if sla:
                apr_disp = f"{sla.apr_percent}%" if sla.apr_percent else "⚠️ Undisclosed"
                print(f"  • Fairness Score : {sla.fairness_score}/100")
                print(f"  • Dealer Price   : ₹{sla.dealer_price:,.0f}" if sla.dealer_price else "  • Dealer Price   : N/A")
                print(f"  • Buyout Price   : ₹{sla.buyout_price:,.0f}" if sla.buyout_price else "  • Buyout Price   : N/A")
                print(f"  • Monthly Payment: ₹{float(sla.monthly_payment):,.0f}" if sla.monthly_payment else "  • Monthly Payment: N/A")
                print(f"  • Lease Term     : {sla.term_months} Months" if sla.term_months else "  • Lease Term     : N/A")
                print(f"  • APR / Interest : {apr_disp}")
                print(f"  • Mileage Limit  : {sla.mileage_allowance_yr:,} Miles/yr" if sla.mileage_allowance_yr else "  • Mileage Limit  : N/A")

            if thread:
                msgs = db.query(NegotiationMessage).filter(NegotiationMessage.thread_id == thread.id).order_by(NegotiationMessage.sent_at.asc()).all()
                if msgs:
                    print(f"\n  💬 Chatbot Conversation ({len(msgs)} messages):")
                    for m in msgs:
                        role_label = "USER" if m.sender_role == "user" else "COACH"
                        preview = (m.body[:85] + "...") if len(m.body) > 85 else m.body
                        print(f"    [{role_label}] {preview}")
            print()
    finally:
        db.close()

if __name__ == "__main__":
    view_stored_data()
