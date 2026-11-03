import os
import sys
import datetime

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from app.database import SessionLocal, engine
from app.models import Contract, ContractSLA, Vehicle, User, NegotiationThread, NegotiationMessage

def safe_float(val):
    if val is None:
        return None
    s = str(val).strip()
    if s.lower() in ["none", "null", "nan", "n/a", ""]:
        return None
    try:
        clean = s.replace('$', '').replace('₹', '').replace('Rs.', '').replace(',', '').strip()
        return float(clean)
    except Exception:
        return None

def view_stored_data():
    show_all = "--all" in sys.argv
    today = datetime.date.today()

    print(f"\n========================================================")
    print(f"  ACTIVE DATABASE: {engine.dialect.name.upper()}")
    print(f"========================================================\n")
    
    db = SessionLocal()
    try:
        query = db.query(Contract).order_by(Contract.created_at.desc())
        all_contracts = query.all()
        
        if not all_contracts:
            print("No contracts found in the database yet.")
            return

        # Separate today's contracts vs older contracts
        today_contracts = []
        for c in all_contracts:
            if c.created_at:
                c_date = c.created_at.date() if hasattr(c.created_at, 'date') else None
                if c_date == today:
                    today_contracts.append(c)

        if show_all:
            contracts_to_show = all_contracts
            print(f"Displaying ALL {len(all_contracts)} historical contract(s):\n")
        elif today_contracts:
            contracts_to_show = today_contracts
            print(f"Found {len(today_contracts)} contract(s) saved TODAY ({today}):")
            print(f"(Tip: To view all {len(all_contracts)} historical records, run: python view_database.py --all)\n")
        else:
            # If none saved today, show the top 5 most recent
            contracts_to_show = all_contracts[:5]
            print(f"No contracts saved today ({today}). Showing the 5 most recent records:")
            print(f"(Tip: To view all {len(all_contracts)} historical records, run: python view_database.py --all)\n")

        for idx, c in enumerate(contracts_to_show, 1):
            sla = db.query(ContractSLA).filter(ContractSLA.contract_id == c.id).first()
            thread = db.query(NegotiationThread).filter(NegotiationThread.contract_id == c.id).first()
            
            mv_f = safe_float(c.market_value)
            
            print(f"--- [Contract #{idx}] ---")
            print(f"  • Contract ID    : {c.id}")
            print(f"  • Date Saved     : {c.created_at}")
            print(f"  • Vehicle        : {c.vehicle_year or ''} {c.vehicle_make or ''} {c.vehicle_model or ''}".strip() or "N/A")
            print(f"  • VIN            : {c.vin or 'N/A'}")
            print(f"  • Market Value   : ₹{mv_f:,.0f}" if mv_f is not None else "  • Market Value   : N/A")
            
            if sla:
                dp_f = safe_float(sla.dealer_price)
                bp_f = safe_float(sla.buyout_price)
                mp_f = safe_float(sla.monthly_payment)
                down_f = safe_float(sla.down_payment)
                rv_f = safe_float(sla.residual_value)
                apr_f = safe_float(sla.apr_percent)
                score = sla.fairness_score if sla.fairness_score is not None else "N/A"
                term = sla.term_months if sla.term_months is not None else "N/A"
                
                apr_disp = f"{apr_f}%" if (apr_f is not None and apr_f > 0) else "⚠️ Undisclosed (Hidden by Dealer)"

                print(f"  • Fairness Score : {score}/100" if score != "N/A" else "  • Fairness Score : N/A")
                print(f"  • Dealer Price   : ₹{dp_f:,.0f}" if dp_f is not None else "  • Dealer Price   : N/A")
                print(f"  • Buyout Price   : ₹{bp_f:,.0f}" if bp_f is not None else "  • Buyout Price   : N/A")
                print(f"  • Monthly Payment: ₹{mp_f:,.0f}" if mp_f is not None else "  • Monthly Payment: N/A")
                print(f"  • Down Payment   : ₹{down_f:,.0f}" if down_f is not None else "  • Down Payment   : N/A")
                print(f"  • Residual Value : ₹{rv_f:,.0f}" if rv_f is not None else "  • Residual Value : N/A")
                print(f"  • Lease Term     : {term} Months" if term != "N/A" else "  • Lease Term     : N/A")
                print(f"  • APR / Interest : {apr_disp}")
                if sla.mileage_allowance_yr:
                    try:
                        print(f"  • Mileage Limit  : {int(sla.mileage_allowance_yr):,} Miles/yr")
                    except Exception:
                        print(f"  • Mileage Limit  : {sla.mileage_allowance_yr}")

            if thread:
                msgs = db.query(NegotiationMessage).filter(NegotiationMessage.thread_id == thread.id).order_by(NegotiationMessage.sent_at.asc()).all()
                if msgs:
                    print(f"\n  💬 Chatbot Conversation ({len(msgs)} messages):")
                    for m in msgs:
                        role_label = "USER" if m.sender_role == "user" else "COACH"
                        body_str = str(m.body or "")
                        preview = (body_str[:90] + "...") if len(body_str) > 90 else body_str
                        print(f"    [{role_label}] {preview}")
            print()
    finally:
        db.close()

if __name__ == "__main__":
    view_stored_data()
