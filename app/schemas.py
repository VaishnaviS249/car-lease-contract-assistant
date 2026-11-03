from pydantic import BaseModel, Field
from uuid import UUID
from typing import Optional, List, Any, Dict

# 1. Extraction schema for the LLM
class ContractSLA(BaseModel):
    model_config = {"extra": "allow"}
    
    make: Optional[str] = Field(None, description="Vehicle Make (e.g. Honda, Toyota, BMW, Hyundai, Tata).")
    model: Optional[str] = Field(None, description="Vehicle Model (e.g. Civic, Camry, Creta, 330i, Nexon).")
    year: Optional[Any] = Field(None, description="Vehicle Model Year (e.g. 2024).")
    apr_percent: Optional[Any] = Field(None, description="The APR, Interest Rate, Money Factor, or Lease Rate.")
    term_months: Optional[Any] = Field(None, description="The duration of the lease in months.")
    monthly_payment: Optional[Any] = Field(None, description="The base monthly payment amount.")
    raw_monthly_payment: Optional[Any] = Field(None, description="Raw monthly payment before currency conversion.")
    down_payment: Optional[Any] = Field(None, description="Total amount due at signing or Capitalized Cost Reduction.")
    raw_down_payment: Optional[Any] = Field(None, description="Raw down payment before currency conversion.")
    residual_value: Optional[Any] = Field(None, description="The estimated value of the vehicle at the end of the lease.")
    raw_residual_value: Optional[Any] = Field(None, description="Raw residual value before currency conversion.")
    purchase_option_price: Optional[Any] = Field(None, description="The price to buy the vehicle at the end of the lease.")
    buyout_price: Optional[Any] = Field(None, description="The price to purchase the vehicle at end of lease.")
    raw_buyout_price: Optional[Any] = Field(None, description="Raw buyout price before currency conversion.")
    dealer_price: Optional[Any] = Field(None, description="Agreed value / Gross capitalized cost.")
    raw_dealer_price: Optional[Any] = Field(None, description="Raw dealer price before currency conversion.")
    currency: Optional[str] = Field("INR", description="Document currency (USD or INR).")
    mileage_allowance_yr: Optional[Any] = Field(None, description="The annual mileage limit.")
    mileage_overage_fee: Optional[Any] = Field(None, description="The cost per mile if the user goes over the mileage limit.")
    early_termination_fee: Optional[Any] = Field(None, description="Penalties or fees for ending the lease early.")
    maintenance_resp: Optional[Any] = Field(None, description="Who is responsible for maintenance (e.g., Lessee).")
    late_fee_policy: Optional[str] = Field(None, description="EXTRACT EXACTLY. Look for 'Late Fee', 'Default Penalty', 'Overdue Amount', or 'Past Due'. Extract the full sentence, e.g., 'INR 2,500 or 2% whichever is higher'.")
    warranty_summary: Optional[Any] = Field(None, description="Summary of the warranty coverage.")
    fees_total: Optional[Any] = Field(None, description="Total documentation, acquisition, or disposition fees.")

# 2. Public response schema
class ProcessContractResponse(BaseModel):
    status: str
    contract_id: UUID
    contract_profile: Dict[str, Any]

    class Config:
        from_attributes = True

# 3. Negotiation Logic
class NegotiationPoint(BaseModel):
    field: str
    value_found: Optional[str] = None
    severity: str  # "critical", "high", "medium", "low", "none"
    issue: str
    negotiation_intent: str
    generated_chat_message: str

class NegotiationStrategy(BaseModel):
    fairness_score: int
    llm_summary: Optional[str] = None
    risk_analysis: List[NegotiationPoint]
