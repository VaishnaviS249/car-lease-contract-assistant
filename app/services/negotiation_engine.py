import logging
import json
import re
import ast
from app import models
from app.services.llm_config import llm_extraction, chat_llm

# Setup logging
logger = logging.getLogger(__name__)

# --- HELPER FUNCTIONS ---
def to_float(value, default=0.0):
    """Safely converts currency strings to floats, including k (thousands) and lakh abbreviations."""
    try:
        if value is None:
            return default
        if isinstance(value, (int, float)):
            return float(value)
        s = str(value).lower().replace('$', '').replace('₹', '').replace(',', '').strip()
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
        return float(s) * mult
    except (ValueError, TypeError):
        return default

def clean_json_output(text):
    """
    Robust JSON extraction that handles Markdown, single quotes, and text wrapping.
    """
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        json_str = match.group(0)
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            try:
                return ast.literal_eval(json_str)
            except (ValueError, SyntaxError):
                pass
            try:
                fixed_str = json_str.replace("'", '"')
                return json.loads(fixed_str)
            except json.JSONDecodeError:
                pass
                
    logger.error(f"Failed to parse JSON content: {str(text)[:100]}...")
    return None

def extract_financials_rule_based(raw_text: str) -> dict:
    """
    Regex-based fallback extraction for dealer price and buyout price.
    Supports single-line disclosures, multiline table disclosures, and USD/INR currency standardization.
    """
    dealer_price = 0.0
    buyout_price = 0.0
    text = raw_text or ""
    
    # Currency Detection
    is_usd = "$" in text and "₹" not in text and "INR" not in text
    usd_multiplier = 87.50 if is_usd else 1.0

    num_pat = r'(?:[\$₹I]|INR|Rs\.?|USD)?\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{2})?|[0-9]{3,8}(?:\.[0-9]{2})?)'

    # Priority A & B: Direct terms for dealer / vehicle upfront price
    dealer_patterns = [
        r'(?:Gross Capitalized Cost|Agreed Value of Vehicle|Agreed Value|Selling Price|Total Purchase Price|Vehicle Cost|Asset Value|Ex-Showroom Price|MSRP)[\s\S]{0,45}?' + num_pat,
        r'(?:Vehicle Price|Total Vehicle Price)[\s\S]{0,35}?' + num_pat
    ]
    for pat in dealer_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            val = to_float(m.group(1))
            if val > 1000:
                dealer_price = val
                break

    # Buyout / Residual / Purchase Price terms
    buyout_patterns = [
        r'(?:Purchase Price|Purchase Option Price|Buyout Price|End of Term Purchase Option|Buyout Option)[\s\S]{0,50}?' + num_pat,
        r'(?:Residual Value|Vehicle Residual|End of Term Value)[\s\S]{0,50}?' + num_pat
    ]
    for pat in buyout_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            val = to_float(m.group(1))
            if val > 100:
                buyout_price = val
                break

    # Priority C: Mathematical Fallback (Implied Capitalized Cost)
    # Implied Cost = (Monthly Payment * Lease Term) + Down Payment + Residual Value
    if dealer_price == 0.0:
        mp_m = re.search(r'([0-9]+(?:\.[0-9]+)?\s*k?)\s*(?:\/|\s*per\s*)\s*Month', text, re.IGNORECASE)
        if not mp_m:
            mp_m = re.search(r'(?:Monthly Lease Amount|Base Monthly Payment|Monthly Payment|Monthly Lease Payment|Payment of)[\s\S]{0,35}?' + num_pat, text, re.IGNORECASE)
        
        term_m = re.search(r'\b(24|36|39|42|48|60)\s*(?:months?|mos?)\b', text, re.IGNORECASE)
        date_m = re.search(r'(?:day|date)?\s*([0-9]{2}[-/][0-9]{2}[-/](20[0-9]{2}))[\s\S]{0,60}?through\s*([0-9]{2}[-/][0-9]{2}[-/](20[0-9]{2}))', text, re.IGNORECASE)
        
        dp_m = re.search(r'(?:security deposit|deposit|refundable deposit)[\s\S]{0,60}?(?:amount of\s*|of\s*)?([0-9]+(?:\.[0-9]+)?\s*k\b|[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{2})?|[0-9]{3,})', text, re.IGNORECASE)
        if not dp_m:
            dp_m = re.search(r'(?:Deposit Amount|Security Deposit|Down Payment|Capitalized Cost Reduction|Cap Cost Reduction|Due at Signing)[\s\S]{0,35}?' + num_pat, text, re.IGNORECASE)
        
        mp = to_float(mp_m.group(1)) if mp_m else 0.0
        if term_m:
            term = float(term_m.group(1))
        elif date_m:
            term = float(max(1, int(date_m.group(4)) - int(date_m.group(2))) * 12)
        else:
            term = 36.0

        dp = to_float(dp_m.group(1)) if dp_m else 0.0
        
        if mp > 0 and (buyout_price > 0 or dp > 0 or term > 0):
            dealer_price = round((mp * term) + dp + (buyout_price or 0), 2)
            logger.info(f"Calculated implied dealer price: {dealer_price} (currency: {'USD' if is_usd else 'INR'})")

    # Standardize to INR
    dealer_price_inr = round(dealer_price * usd_multiplier, 2)
    buyout_price_inr = round(buyout_price * usd_multiplier, 2)

    return {
        "dealer_price": dealer_price_inr,
        "buyout_price": buyout_price_inr,
        "raw_dealer_price": dealer_price,
        "raw_buyout_price": buyout_price,
        "currency": "USD" if is_usd else "INR"
    }

def extract_financials_robust(raw_text):
    """
    Uses LLM to find Dealer Price. If hidden or LLM unavailable, uses deterministic extraction and implied cost.
    """
    if llm_extraction.is_active:
        try:
            prompt = f"""
            You are a strict financial contract extraction engine.
            Extract the vehicle's total upfront cost ('dealer_price') and the end-of-lease buyout price ('buyout_price').
            
            Rules:
            - Return ONLY valid JSON
            - No markdown formatting (do not use ```json wrappers)
            - Remove currency symbols ($, ₹) and commas
            
            Search Criteria for 'dealer_price':
            1. Priority A (Exact Terms): "Gross Capitalized Cost", "Agreed Value", "Selling Price", "Total Purchase Price", or "Vehicle Cost".
            2. Priority B (Proxy): "MSRP", "Ex-Showroom Price", or "Asset Value".
            3. Priority C (Mathematical Fallback): (Monthly Payment * Lease Term) + Down Payment + Residual Value.
            
            Format:
            {{
              "dealer_price": 2850000,
              "buyout_price": 1650000
            }}
            
            Contract text:
            \"\"\"{raw_text[:35000]}\"\"\"
            """
            response = llm_extraction.invoke(prompt)
            data = clean_json_output(response.content)
            if data:
                d_price = to_float(data.get("dealer_price"))
                b_price = to_float(data.get("buyout_price"))
                if d_price > 0 or b_price > 0:
                    is_usd = "$" in raw_text and "₹" not in raw_text and "INR" not in raw_text
                    usd_multiplier = 87.50 if is_usd and d_price < 200000 else 1.0
                    logger.info(f"💰 Extracted Financials via LLM: Dealer=₹{round(d_price * usd_multiplier, 2)}, Buyout=₹{round(b_price * usd_multiplier, 2)}")
                    return {
                        "dealer_price": round(d_price * usd_multiplier, 2),
                        "buyout_price": round(b_price * usd_multiplier, 2),
                        "raw_dealer_price": d_price,
                        "raw_buyout_price": b_price,
                        "currency": "USD" if is_usd else "INR"
                    }
        except Exception as e:
            logger.warning(f"Live LLM financial extraction failed: {e}. Falling back to rule-based engine.")

    # Fallback to deterministic extraction
    fallback_res = extract_financials_rule_based(raw_text)
    logger.info(f"💰 Extracted Financials via Rules: Dealer=₹{fallback_res['dealer_price']}, Buyout=₹{fallback_res['buyout_price']}")
    return fallback_res

# --- MAIN ANALYSIS LOGIC ---
def generate_negotiation_plan(sla_raw_data, vehicle_details=None, market_price=0):
    """
    Analyzes contract terms to generate Red Flags (report).
    Returns: (report: list, score: int) - Score is 0 here as main.py handles it.
    """
    report = []

    def get_val(attr):
        return sla_raw_data.get(attr)

    # Detect currency context for rule thresholds
    raw_late_fee = str(get_val('late_fee_policy') or "").upper()
    raw_payment = str(get_val('monthly_payment') or "").upper()
    is_inr = any(curr in (raw_late_fee + raw_payment) for curr in ["INR", "RUPEE", "RS"]) or market_price > 200000

    def add_flag(field, severity, issue, reason, intent):
        if not intent: return
        report.append({
            "field": field, 
            "severity": severity, 
            "issue": issue,
            "reason": reason, 
            "negotiation_intent": intent
        })

    # 1. APR Analysis
    apr = to_float(get_val('apr_percent'))
    if apr is None or apr == 0:
        add_flag("apr", "critical", "APR / Money Factor Undisclosed", "The finance rate is not explicitly stated.", "Ask: 'What is the exact Money Factor or APR used to calculate this payment?'")
    elif apr < 5.0:
        add_flag("apr", "none", "Excellent Interest Rate", "This rate is below the current market average.", None)
    elif 5.0 <= apr <= 8.5:
        add_flag("apr", "low", "Standard Market Rate", "Reflects average APR for prime borrowers.", "Ask if there are any loyalty incentives to lower the rate further.")
    else:
        add_flag("apr", "high", "High Interest Rate", "The rate is significantly higher than market average.", "Negotiate the rate down based on credit score.")

    # 2. Lease Term
    term = to_float(get_val('term_months'))
    if term == 0:
        add_flag("lease_term_months", "medium", "Lease term not specified", "Duration is unclear.", "Request strict clarification of the lease term.")
    elif term < 24:
        add_flag("lease_term_months", "medium", "Short Lease Term", "Higher monthly payments.", "Compare against a 36-month term.")
    elif 24 <= term <= 39:
        add_flag("lease_term_months", "none", "Standard Lease Term", "Warranty sweet spot.", None)
    else:
        add_flag("lease_term_months", "high", "Term Exceeds Warranty", "Risk paying repairs on a car you do not own.", "Strongly recommend reducing the term to 36 months.")

    # 3. Monthly Payment
    if not get_val('monthly_payment'):
        add_flag("monthly_payment", "critical", "Monthly Payment Unclear", "Final obligation not stated.", "Confirm final monthly payment including all taxes.")

    # 4. Down Payment
    dp = to_float(get_val('down_payment'))
    dp_high_limit = 150000 if is_inr else 2000 
    if dp == 0:
        add_flag("down_payment", "none", "Zero Down Payment", "Ideal structure.", None)
    elif 1 <= dp <= (dp_high_limit - 1):
        add_flag("down_payment", "low", "Standard Down Payment", "Common, but zero down is safer.", "Ask to roll this amount into the monthly payments.")
    elif dp >= dp_high_limit:
        add_flag("down_payment", "high", "High Cap Cost Reduction", "Risky if car is totaled.", "Negotiate a lower down payment or $0 down structure.")

    # 5. Residual Value
    rv = to_float(get_val('residual_value'))
    if rv == 0:
        add_flag("residual_value", "critical", "Residual Value Missing", "Cannot calculate deal fairness.", "Request the Residual Value amount.")
    
    # 6. Mileage Allowance
    ma = to_float(get_val('mileage_allowance_yr'))
    if ma == 0:
        add_flag("mileage_allowance", "critical", "Mileage Limit Missing", "Creates liability.", "Define the annual mileage limit.")
    elif ma < 10000:
        add_flag("mileage_allowance", "high", "Restrictive Mileage Limit", "High overage risk.", "Request increase to 12,000 miles/year.")

    # 7. Overage Charges
    oc = to_float(get_val('mileage_overage_fee'))
    oc_high_limit = 12 if is_inr else 0.25
    if oc == 0:
        add_flag("overage_charges", "high", "Overage Fee Hidden", "Surprise bills.", "Clarify specific cost per excess mile.")
    elif oc > oc_high_limit:
        add_flag("overage_charges", "medium", "High Overage Penalty", "Above industry standard.", "Negotiate overage fee down.")

    # 8. Early Termination
    et = str(get_val('early_termination_fee') or "").lower()
    if not et or et == "none":
        add_flag("early_termination_clause", "medium", "Termination Policy Unclear", "Exit conditions unknown.", "Clarify early termination penalties.")

    # 9. Purchase Option
    po = str(get_val('purchase_option_price') or "").lower()
    if not po or po == "none":
        add_flag("purchase_option", "medium", "Buyout Price Unclear", "Price at end unknown.", "Confirm Residual Value acts as Buyout Price.")
    elif any(k in po for k in ['fee', 'option']):
        add_flag("purchase_option", "low", "Purchase Option Fee Included", "Extra fee to buy the car.", "Ask if Purchase Option Fee can be waived.")

    # 10. Maintenance
    maint = str(get_val('maintenance_resp') or "").lower()
    if any(k in maint for k in ['customer', 'lessee']):
        add_flag("maintenance_responsibilities", "low", "Customer Pays Maintenance", "Competitors offer free service.", "Ask for complimentary scheduled maintenance.")

    # 11. Warranty
    warr = str(get_val('warranty_summary') or "").lower()
    if not warr or warr == "none":
        add_flag("warranty_coverage", "critical", "Warranty Coverage Unclear", "High risk.", "Verify factory warranty covers lease term.")

    return report, 0 

# --- CHAT LOGIC ---
def chat_with_negotiator(db, contract_id: str, user_message: str, history: list):
    """
    Handles the conversation by summarizing intent, score, and flags into a coaching narrative.
    """
    sla = db.query(models.ContractSLA).filter(models.ContractSLA.contract_id == contract_id).first()
    contract = db.query(models.Contract).filter(models.Contract.id == contract_id).first()
    
    if not sla:
        return "I can't find the contract details. Please scan a document first."

    fairness_score = sla.fairness_score or 50
    market_val = contract.market_value if (contract and contract.market_value) else 0
    dealer_price = sla.dealer_price if sla.dealer_price else 0
    residual_val = sla.residual_value if sla.residual_value else 0
    equity = float(market_val) - float(residual_val)
    strategy = "BUYOUT STRATEGY" if equity > 0 else "RETURN STRATEGY"

    # Price Intent Rule
    price_ratio = (dealer_price / market_val) if market_val > 0 else 1.0
    if price_ratio <= 1.05:
        price_rule = "NULL INTENT: The price is competitive and fair. Advise the user to focus on fees or interest rather than vehicle price."
    elif price_ratio <= 1.15:
        price_rule = "REDUCE SLIGHTLY: Price is moderately above market average. Suggest asking for a 3% to 5% discount or added perks."
    else:
        price_rule = "NEGOTIATE FULLY: Significant dealer markup detected. Provide a firm script challenging the capitalized cost."

    # APR Intent Rule
    try:
        apr_num = float(sla.apr_percent)
    except Exception:
        apr_num = 0.0
    
    if 0 < apr_num <= 6.0:
        apr_rule = "NULL INTENT: APR is favorable. Tell the user the interest rate is already strong."
    elif apr_num <= 9.0:
        apr_rule = "REDUCE SLIGHTLY: APR is average. Suggest asking for Tier-1 financing rate buy-downs."
    else:
        apr_rule = "NEGOTIATE FULLY: APR is high. Provide a script requesting outside credit union financing matching."

    # Vehicle Name
    v_title = f"{contract.vehicle_year or ''} {contract.vehicle_make or ''} {contract.vehicle_model or ''}".strip()
    if not v_title:
        v_title = "Vehicle"

    system_context = f"""
    You are LeaseGuard, a professional Auto Lease Negotiation Coach.
    
    CURRENT CONTRACT CONTEXT:
    - Vehicle: {v_title}
    - Fairness Score: {fairness_score}/100
    - Market Value: ₹{market_val:,.2f}
    - Dealer Price: ₹{dealer_price:,.2f}
    - Buyout Price: ₹{residual_val:,.2f}
    - Equity Position: ₹{equity:,.2f} ({strategy})
    
    STRICT BEHAVIOR RULES (DO NOT DEVIATE):
    - Price Rule: {price_rule}
    - APR Rule: {apr_rule}
    
    YOUR GOAL:
    1. Answer the user's specific question using EXACT SCRIPTS they can read out loud.
    2. You MUST obey the Price Rule and APR Rule.
    3. Be concise, strategic, and practical.
    """

    if chat_llm.is_active:
        try:
            full_prompt = f"SYSTEM: {system_context}\n"
            for msg in history:
                role = "ASSISTANT" if msg.get('role') in ["assistant", "ai"] else "USER"
                content = str(msg.get('content', '')).replace('{', '{{').replace('}', '}}')
                full_prompt += f"{role}: {content}\n"
            full_prompt += f"USER: {user_message}\nASSISTANT:"
            
            response = chat_llm.invoke(full_prompt)
            return response.content.strip()
        except Exception as e:
            logger.warning(f"Live chat LLM encountered: {e}. Falling back to rule-based coach.")

    # Rule-Based Coach Fallback
    u_lower = user_message.lower()
    scripts = []

    if any(k in u_lower for k in ["price", "discount", "cost", "dealer"]):
        if price_ratio <= 1.05:
            scripts.append(f"• **Vehicle Price**: The dealer's price (₹{dealer_price:,.0f}) is very close to current market value (₹{market_val:,.0f}). I recommend not pushing hard on the base price; instead, target the documentation fees and maintenance package.")
        else:
            diff = dealer_price - market_val
            scripts.append(f"• **Price Script**: Say to the dealer: *'I reviewed the market valuation for this {v_title}, which averages ₹{market_val:,.0f}. Your agreed price is ₹{dealer_price:,.0f} (a ₹{diff:,.0f} premium). If you can adjust the capitalized cost to match the market rate, I'm prepared to finalize today.'*")

    if any(k in u_lower for k in ["apr", "interest", "rate", "money factor", "finance"]):
        if 0 < apr_num <= 6.0:
            scripts.append(f"• **Interest Rate**: Your APR is {apr_num}%, which is competitive in today's market. Keep this rate as is.")
        else:
            scripts.append(f"• **APR Script**: Say to the finance manager: *'My credit profile qualifies for top-tier captive financing. Can you confirm the base buy rate from the manufacturer rather than a dealer-marked-up rate? Let's bring this {apr_num}% APR down by at least 1.5%.'*")

    if any(k in u_lower for k in ["fee", "charge", "penalty", "disposition", "termination", "down"]):
        scripts.append(f"• **Fee Script**: Say: *'I noticed the disposition and administrative charges on the contract. Can we either waive the dealer prep/doc fees or roll the down payment into equal monthly disbursements?'*")

    if not scripts:
        scripts.append(
            f"Here is your tactical negotiation plan for the **{v_title}** (Fairness Score: **{fairness_score}/100**):\n\n"
            f"1. **Vehicle Price**: Dealer Price ₹{dealer_price:,.0f} vs Market Value ₹{market_val:,.0f}. {price_rule}\n"
            f"2. **Interest / APR**: Stated at {apr_num}%. {apr_rule}\n"
            f"3. **End-of-Lease Equity**: Expected buyout is ₹{residual_val:,.0f}. Recommended posture: **{strategy}**.\n\n"
            f"**Exact script to use right now:**\n"
            f"*'I've reviewed the contract terms against current market averages. If you can eliminate the excess dealer accessories and match the market capitalized cost of ₹{market_val:,.0f}, we have a deal.'*"
        )

    return "\n\n".join(scripts)
