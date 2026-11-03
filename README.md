# AI LLM-Based Car Lease Contract Review and Negotiation Assistant (LeaseGuard Pro)

[![Live App](https://img.shields.io/badge/Live%20Demo-Render-blue?style=for-the-badge&logo=render)](https://leaseguard-frontend.onrender.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi)](https://leaseguard-backend.onrender.com/docs)
[![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit)](https://leaseguard-frontend.onrender.com)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-yellow?style=for-the-badge&logo=python)](https://python.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-336791?style=for-the-badge&logo=postgresql)](https://www.postgresql.org)

🚀 **Live Web Application**: [https://leaseguard-frontend.onrender.com](https://leaseguard-frontend.onrender.com)  
📖 **Interactive API Documentation**: [https://leaseguard-backend.onrender.com/docs](https://leaseguard-backend.onrender.com/docs)  
🩺 **Backend Health Check**: [https://leaseguard-backend.onrender.com/health](https://leaseguard-backend.onrender.com/health)

---

## Overview

The **AI LLM-Based Car Lease Contract Review and Negotiation Assistant** is an intelligent full-stack application designed to help consumers analyze, understand, and negotiate auto lease agreements. 

The system leverages document processing, Optical Character Recognition (OCR), Large Language Models (LLMs via Google Gemini API), and market intelligence data to extract lease terms, detect predatory clauses, benchmark pricing against market averages, and provide tailored negotiation scripts.

---

## Features

### 📄 Contract Upload & Multimodal Extraction
* **Hybrid Document Parser**: Direct PDF text extraction for digital agreements and PyMuPDF + Tesseract OCR for scanned agreements.
* **Intelligent VIN Extraction**: Regex-based VIN identification with automatic OCR error-correction ($O \to 0, I \to 1, Q \to 0$).
* **Automated Terms Extraction**: Extracts 14 core lease terms including Gross Capitalized Cost (Dealer Price), Down Payment, Residual Value, APR / Money Factor, Monthly Payment, Lease Term, Mileage Allowance, Overage Fees, Late Fees, and Warranty Coverage.

### 🎯 Deterministic Fairness Scoring
* **Weighted Multi-Factor Scoring**:
  * **Price Fairness (40%)**: Compares Dealer Cap Cost against live or estimated market valuation.
  * **APR Health (25%)**: Benchmarks finance charge against competitive prime borrower tiers.
  * **Hidden Fees (15%)**: Audits disposition, documentation, and acquisition charges.
  * **Lease Term (20%)**: Evaluates duration risk against standard manufacturer warranty periods.

### 🚗 Vehicle & Market Intelligence
* **VIN Decoding & Recalls**: Integrated with NHTSA API for make/model/year decoding and safety recall alerts.
* **Live & Estimated Market Valuations**: Real-time MarketCheck API support with automatic fallback to smart vehicle valuation models.
* **Equity Position & Spread Analysis**: Calculates end-of-term buyout equity and flags whether the customer should pursue a **Buyout Strategy** or **Return Strategy**.

### 💬 Interactive AI Negotiation Coach
* **Context-Aware Coaching**: Chat interface backed by contract specifics and strict behavioral negotiation rules (e.g., null-intent when prices are already fair vs. firm scripts when overcharged).
* **Verbatim Negotiation Scripts**: Practical, read-aloud conversational scripts for negotiating vehicle capitalized cost, APR rate buy-downs, and dealer documentation fees.

---

## Tech Stack

* **Backend**: FastAPI, Pydantic v2, SQLAlchemy 2.0, SQLite (default) / PostgreSQL
* **AI & NLP**: Google Gemini API (`gemini-1.5-flash` / `gemini-2.0-flash`), LangChain
* **Document Processing & OCR**: PyMuPDF (`fitz`), PyPDF, PyTesseract, ReportLab
* **Frontend Dashboard**: Streamlit, Plotly Interactive Visualizations
* **Data & APIs**: NHTSA VPIC Vehicle API, MarketCheck API

---

## Project Structure

```text
.
├── app/
│   ├── api/
│   │   ├── analysis.py            # Analysis API endpoints
│   │   └── upload.py              # File upload endpoints
│   ├── services/
│   │   ├── llm_config.py          # Gemini LLM configuration with safe fallback proxy
│   │   ├── llm_extractor.py       # AI contract SLA extraction & rule-based parser
│   │   ├── negotiation_engine.py  # Negotiation strategy, financials & chat coach
│   │   ├── ocr_engine.py          # Hybrid direct PDF & Tesseract OCR engine
│   │   └── vehicle_service.py     # NHTSA VIN decoder & vehicle intelligence
│   ├── utils/
│   │   └── vin_validator.py       # 17-character VIN extraction & OCR cleaning
│   ├── database.py                # Database session (SQLite fallback / PostgreSQL)
│   ├── models.py                  # SQLAlchemy models (User, Contract, SLA, Chat)
│   └── schemas.py                 # Pydantic schemas
├── main.py                        # FastAPI application entry point
├── streamlit_app.py               # Streamlit interactive dashboard
├── create_sample_contract.py      # Generates standard test lease contract PDF
├── sample_lease_contract.pdf      # Sample 2024 Honda Civic lease agreement
├── run_tests_standalone.py        # End-to-end automated verification test suite
├── requirements.txt               # Project dependencies
├── .env.example                   # Environment configuration template
└── README.md
```

---

## Getting Started

### 1. Environment Setup

```bash
# Clone or navigate to the project directory
cd C:\Users\svais\.gemini\antigravity\scratch\car_lease_assistant

# Create virtual environment (optional if using global python)
python -m venv venv
venv\Scripts\activate       # Windows
# source venv/bin/activate  # Linux/macOS

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Create a `.env` file in the project root (see `.env.example`):

```env
# Google Gemini API Key (optional for basic rule-based demo, required for live LLM)
GEMINI_API_KEY=your_gemini_api_key_here

# Database URL (optional: if omitted, automatically uses local SQLite leaseguard.db)
# DATABASE_URL=postgresql://user:password@localhost:5432/leaseguard

# MarketCheck API Key (optional: for live US dealer price comparisons)
# MARKETCHECK_API_KEY=your_key_here
```

> **Note**: LeaseGuard Pro works **out-of-the-box with zero configuration**! If no database or API keys are specified, it automatically creates a local SQLite database and uses the built-in rule-based intelligence engine.

---

## Running the Application

### Step 1: Start the FastAPI Backend

```bash
uvicorn main:app --reload --port 8000
```
* **API Documentation (Swagger UI)**: [http://localhost:8000/docs](http://localhost:8000/docs)
* **Health Check**: [http://localhost:8000/health](http://localhost:8000/health)

### Step 2: Launch the Streamlit Frontend

In a separate terminal:

```bash
streamlit run streamlit_app.py
```
* **Frontend Dashboard**: [http://localhost:8501](http://localhost:8501)

---

## Verifying with Sample Contract

A sample closed-end lease contract for a **2024 Honda Civic Sport** is included (`sample_lease_contract.pdf`):
1. Open the Streamlit dashboard at `http://localhost:8501`.
2. Navigate to **Contract Scanner** in the sidebar.
3. Click **"📄 Try Sample Contract"** to immediately analyze the agreement.
4. View the **Fairness Score Gauge**, **Weighted Factor Breakdown**, **VIN Intelligence Spread**, and chat with the **Negotiation Coach**!

---

## Running Automated Tests

Run the full end-to-end test suite verifying health check, OCR, VIN extraction, SLA extraction, scoring, database persistence, and chat endpoints:

```bash
python run_tests_standalone.py
```

---

## Contributors

* **Vaishnavi S**

## License

This project is developed for educational and research purposes.
