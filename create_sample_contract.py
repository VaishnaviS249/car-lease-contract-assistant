import os
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

def generate_sample_pdf(output_path=None):
    if output_path is None:
        output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_lease_contract.pdf")
    doc = SimpleDocTemplate(
        output_path,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()
    
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#0f172a"),
        alignment=1,
        spaceAfter=10
    )
    
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#475569"),
        alignment=1,
        spaceAfter=15
    )
    
    section_style = ParagraphStyle(
        'SectionHeader',
        parent=styles['Heading2'],
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#0284c7"),
        spaceBefore=10,
        spaceAfter=6
    )

    body_style = ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1e293b")
    )
    
    bold_style = ParagraphStyle(
        'BodyBold',
        parent=styles['Normal'],
        fontSize=9,
        leading=13,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#0f172a")
    )

    story = []

    # Header
    story.append(Paragraph("MOTOR VEHICLE LEASE AGREEMENT", title_style))
    story.append(Paragraph("STANDARD CLOSED-END CONSUMER AUTO LEASE &bull; APEX AUTOMOTIVE LEASING SERVICES", subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0284c7"), spaceAfter=12))

    # Parties & Vehicle Details Table
    vehicle_data = [
        [Paragraph("<b>Lessor / Dealer:</b> Apex Motors Premier Leasing Ltd.", body_style), Paragraph("<b>Lessee:</b> Auto-Generated Client Account", body_style)],
        [Paragraph("<b>Vehicle Make:</b> Honda", body_style), Paragraph("<b>Model:</b> Civic Sedan Sport", body_style)],
        [Paragraph("<b>Model Year:</b> 2024", body_style), Paragraph("<b>Body Style:</b> 4-Door Sedan", body_style)],
        [Paragraph("<b>VIN:</b> 1HGCV1F18RA123456", bold_style), Paragraph("<b>Odometer at Delivery:</b> 25 Miles", body_style)]
    ]
    t1 = Table(vehicle_data, colWidths=[260, 260])
    t1.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f8fafc")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#cbd5e1")),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#e2e8f0")),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t1)
    story.append(Spacer(1, 10))

    # Financial Disclosures Table
    story.append(Paragraph("1. FINANCIAL SCHEDULE & LEASE DISCLOSURES", section_style))
    fin_data = [
        [Paragraph("<b>Financial Item</b>", bold_style), Paragraph("<b>Agreed Contract Terms (INR)</b>", bold_style), Paragraph("<b>Terms Explanation</b>", bold_style)],
        [Paragraph("Gross Capitalized Cost (Dealer Price)", body_style), Paragraph("₹2,850,000", bold_style), Paragraph("Agreed total selling price of vehicle", body_style)],
        [Paragraph("Capitalized Cost Reduction (Down Payment)", body_style), Paragraph("₹250,000", body_style), Paragraph("Initial cash credit paid at signing", body_style)],
        [Paragraph("Adjusted Capitalized Cost", body_style), Paragraph("₹2,600,000", body_style), Paragraph("Net finance balance subjected to lease", body_style)],
        [Paragraph("Residual Value (End of Term Buyout)", body_style), Paragraph("₹1,650,000", bold_style), Paragraph("Guaranteed vehicle purchase option value", body_style)],
        [Paragraph("Lease Term", body_style), Paragraph("36 Months", bold_style), Paragraph("3-year full amortization schedule", body_style)],
        [Paragraph("Annual Percentage Rate (APR)", body_style), Paragraph("7.20% APR", bold_style), Paragraph("Rent charge factor (Money Factor 0.00300)", body_style)],
        [Paragraph("Base Monthly Payment", body_style), Paragraph("₹38,500", bold_style), Paragraph("Fixed recurring payment due on 1st of month", body_style)],
        [Paragraph("Total of Monthly Payments", body_style), Paragraph("₹1,386,000", body_style), Paragraph("Total scheduled rental payments", body_style)],
        [Paragraph("Total Acquisition & Documentation Fees", body_style), Paragraph("₹24,500", body_style), Paragraph("Mandatory dealer conveyance and title fee", body_style)]
    ]
    t2 = Table(fin_data, colWidths=[180, 140, 200])
    t2.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#e2e8f0")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#cbd5e1")),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#f1f5f9")),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(t2)
    story.append(Spacer(1, 10))

    # Terms & Policies Table
    story.append(Paragraph("2. USAGE LIMITS, PENALTIES & STIPULATIONS", section_style))
    terms_data = [
        [Paragraph("<b>Mileage Allowance</b>", bold_style), Paragraph("12,000 miles per year (36,000 cumulative miles allowed over term).", body_style)],
        [Paragraph("<b>Mileage Overage Fee</b>", bold_style), Paragraph("Excess mileage charge of INR 15.00 per excess mile driven over limit.", body_style)],
        [Paragraph("<b>Purchase Option Price</b>", bold_style), Paragraph("Buyout Price is ₹1,650,000 plus applicable sales tax and transfer fee at maturity.", body_style)],
        [Paragraph("<b>Late Fee Policy</b>", bold_style), Paragraph("Late fee policy: Late fee of INR 2,500 or 5% of monthly payment, whichever is higher, applied after 10 days past due.", body_style)],
        [Paragraph("<b>Early Termination Clause</b>", bold_style), Paragraph("Early termination fee of INR 35,000 plus realized negative difference between market value and adjusted lease balance.", body_style)],
        [Paragraph("<b>Maintenance Responsibility</b>", bold_style), Paragraph("Lessee is strictly responsible for all vehicle maintenance, service intervals, and insurance coverage.", body_style)],
        [Paragraph("<b>Warranty Coverage</b>", bold_style), Paragraph("Covered under Honda Factory Limited Warranty for 3 Years or 36,000 miles standard coverage.", body_style)]
    ]
    t3 = Table(terms_data, colWidths=[160, 360])
    t3.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (0,-1), colors.HexColor("#f8fafc")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#cbd5e1")),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#f1f5f9")),
        ('PADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(t3)
    story.append(Spacer(1, 15))

    # Signatures
    story.append(Paragraph("IN WITNESS WHEREOF, the Authorized Dealer and Lessee have executed this Agreement on the date shown below.", subtitle_style))
    sig_data = [
        [Paragraph("Authorized Dealer Representative: <i>Apex Automotive</i>", body_style), Paragraph("Authorized Lessee Signature: <i>Auto-Generated Client</i>", body_style)],
        [Paragraph("Date: <i>November 3, 2026</i>", body_style), Paragraph("Date: <i>November 3, 2026</i>", body_style)]
    ]
    t4 = Table(sig_data, colWidths=[260, 260])
    t4.setStyle(TableStyle([
        ('LINEABOVE', (0,0), (-1,0), 0.5, colors.HexColor("#94a3b8")),
        ('PADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(t4)

    doc.build(story)
    print(f"Sample PDF generated successfully at: {output_path}")

if __name__ == "__main__":
    generate_sample_pdf()
