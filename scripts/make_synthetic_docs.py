"""Generates the SYNTHETIC demo document sets (all companies, suppliers and figures are fictional).

The content below was authored for this assignment from the specification in
demos/*/SYNTHETIC_DATA.md. It is deliberately INCOMPLETE relative to each brief, so the
groundability guard has something real to catch:
  * HR: no payroll / salary / travel-reimbursement policy exists in the documents.
  * Procurement: no supplier performance history and no onboard inventory data exist.

Run:  python scripts/make_synthetic_docs.py
"""
from __future__ import annotations

import csv
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
styles = getSampleStyleSheet()


def pdf(path: Path, title: str, sections: list[tuple[str, list[str]]], table: list[list[str]] | None = None,
        page_break_after: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    story = [Paragraph(title, styles["Title"]), Spacer(1, 4 * mm)]
    for i, (heading, paras) in enumerate(sections):
        story.append(Paragraph(heading, styles["Heading2"]))
        for p in paras:
            story.append(Paragraph(p, styles["BodyText"]))
            story.append(Spacer(1, 2 * mm))
        if page_break_after is not None and i == page_break_after:
            story.append(PageBreak())
    if table:
        t = Table(table, repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, "#888888"),
                               ("BACKGROUND", (0, 0), (-1, 0), "#DDDDDD"),
                               ("FONTSIZE", (0, 0), (-1, -1), 8)]))
        story += [Spacer(1, 4 * mm), t]
    SimpleDocTemplate(str(path), pagesize=A4, title=title, author="Synthetic data – AetherAI demo").build(story)


# ------------------------------------------------------------------------------------- HR
def hr() -> None:
    d = ROOT / "demos" / "hr_policy" / "docs"
    pdf(d / "leave_policy.pdf", "Meridian Analytics Pvt Ltd - Leave Policy (v4.2, effective 1 April 2026)", [
        ("1. Purpose and Eligibility", [
            "This policy applies to all full-time employees of Meridian Analytics Pvt Ltd in India. "
            "Interns and contract staff are governed by their individual contracts and are not covered by this policy.",
            "The leave year runs from 1 April to 31 March."]),
        ("2. Earned Leave", [
            "Full-time employees accrue 18 days of earned leave per leave year, credited at 1.5 days per month.",
            "Employees on probation accrue earned leave from their joining date but may use it only after "
            "completing 3 months of service.",
            "A maximum of 9 unused earned leave days can be carried forward to the next leave year. "
            "Any balance above 9 days lapses on 31 March and is not encashed.",
            "Earned leave of more than 3 consecutive working days must be applied for at least 7 calendar days "
            "in advance through the HRMS portal."]),
        ("3. Sick Leave", [
            "Employees receive 10 days of paid sick leave per leave year. Sick leave cannot be carried forward.",
            "A medical certificate from a registered medical practitioner is required for sick leave of more "
            "than 2 consecutive days."]),
        ("4. Parental Leave", [
            "Female employees are entitled to 26 weeks of paid maternity leave for the first two children, "
            "and 12 weeks for the third child onwards, in line with the Maternity Benefit Act.",
            "Employees are entitled to 10 working days of paid paternity leave, to be taken within 3 months "
            "of the child's birth or adoption.",
            "Adoptive mothers adopting a child below 3 months of age are entitled to 12 weeks of adoption leave."]),
        ("5. Other Leave", [
            "Bereavement leave of 3 paid days is granted on the death of an immediate family member "
            "(spouse, child, parent, sibling or parent-in-law).",
            "The company observes 12 public holidays per year; the list is published on the HRMS portal each March.",
            "Leave without pay may be approved by the department head for up to 30 days in a leave year "
            "after all earned leave has been exhausted."]),
    ], page_break_after=2)
    pdf(d / "attendance_and_remote_work_policy.pdf", "Meridian Analytics - Attendance and Remote Work Policy (v2.0)", [
        ("1. Working Hours", [
            "The standard work week is Monday to Friday, 40 hours per week.",
            "Core collaboration hours are 10:00 to 16:00 IST; employees must be available during core hours "
            "on working days.",
            "Employees must record their attendance in the HRMS portal by swiping in at the office or "
            "marking remote attendance before 10:15 IST."]),
        ("2. Late Arrival", [
            "A grace period of 15 minutes is allowed after the start of core hours.",
            "Three late marks within a calendar month are recorded as half a day of earned leave."]),
        ("3. Remote Work", [
            "Employees who have completed probation may work remotely for up to 2 days per week with "
            "prior approval from their reporting manager.",
            "Fully remote arrangements require written approval from the department head and the HR business partner.",
            "Employees working remotely must be reachable on the company chat tool during core hours."]),
        ("4. Timesheets and Absence", [
            "Project timesheets must be submitted in the HRMS portal by 18:00 IST every Friday.",
            "Unplanned absence must be reported to the reporting manager before 11:00 IST on the day of absence.",
            "Absence for 3 consecutive working days without information is treated as unauthorised absence "
            "and may lead to disciplinary action."]),
    ])
    pdf(d / "employee_benefits_handbook.pdf", "Meridian Analytics - Employee Benefits Handbook 2026", [
        ("1. Health Insurance", [
            "All full-time employees are covered by a group health insurance family floater of INR 5,00,000 "
            "per year, covering the employee, spouse and up to two children.",
            "Dependent parents can be added to the policy at the employee's cost through the annual enrolment "
            "window in April.",
            "Group term life insurance cover equal to 3 times the annual fixed CTC is provided to every full-time employee."]),
        ("2. Learning and Development", [
            "Each full-time employee has a learning allowance of INR 25,000 per financial year for approved "
            "courses and certifications.",
            "Courses costing more than INR 10,000 require pre-approval from the reporting manager.",
            "Unused learning allowance does not carry over to the next financial year."]),
        ("3. Wellbeing", [
            "The Employee Assistance Programme (EAP) offers 6 free confidential counselling sessions per "
            "employee per year, available 24x7 through the EAP helpline.",
            "Employees can claim up to INR 1,500 per month as a fitness benefit for gym or sports memberships."]),
        ("4. Retirement Benefits", [
            "The company contributes to the Employees' Provident Fund as required by law.",
            "Gratuity is payable on separation after completion of 5 years of continuous service, in accordance "
            "with the Payment of Gratuity Act."]),
    ])
    pdf(d / "code_of_conduct.pdf", "Meridian Analytics - Code of Conduct", [
        ("1. Gifts and Hospitality", [
            "Employees may accept gifts from business partners only if the value does not exceed INR 2,000; "
            "any gift above this value must be declared to the Compliance team within 5 working days.",
            "Cash or cash-equivalent gifts must never be accepted, regardless of value."]),
        ("2. Conflicts of Interest", [
            "Employees must disclose any outside employment, directorship or financial interest in a supplier "
            "or competitor to HR using the conflict-of-interest declaration form.",
            "Declarations must be renewed every year in January."]),
        ("3. Prevention of Sexual Harassment", [
            "Complaints of sexual harassment can be submitted to the Internal Committee (IC) at ic@meridian.example "
            "within 3 months of the incident.",
            "The Internal Committee completes its inquiry within 90 days of receiving a complaint.",
            "Retaliation against anyone who raises a complaint in good faith is a disciplinary offence."]),
        ("4. Reporting Concerns", [
            "Concerns about unethical behaviour can be raised anonymously through the whistle-blower hotline "
            "or by writing to ethics@meridian.example."]),
    ])


# ------------------------------------------------------------------------------ Procurement
CATALOGUE = [
    # part_number, part_name, category, compatible_engine, supplier, unit_price, currency, lead_time_days, stock_qty, min_order_qty, certification
    ("MP-4410", "Fuel injector nozzle", "Fuel system", "MAN B&W 6S50MC-C", "NordMarine Spares", "1840", "USD", "21", "14", "2", "DNV"),
    ("MP-4411", "Fuel injection pump plunger", "Fuel system", "MAN B&W 6S50MC-C", "NordMarine Spares", "3260", "USD", "35", "4", "1", "DNV"),
    ("MP-4410", "Fuel injector nozzle", "Fuel system", "MAN B&W 6S50MC-C", "Arabian Sea Marine Supply", "1695", "USD", "28", "30", "4", "BV"),
    ("WT-2201", "Cylinder liner O-ring set", "Cylinder unit", "Wartsila 6L32", "HarbourTech GmbH", "212", "EUR", "10", "120", "10", "ABS"),
    ("WT-2205", "Piston ring set", "Cylinder unit", "Wartsila 6L32", "HarbourTech GmbH", "1475", "EUR", "18", "16", "2", "ABS"),
    ("WT-2205", "Piston ring set", "Cylinder unit", "Wartsila 6L32", "NordMarine Spares", "1610", "USD", "25", "6", "1", "DNV"),
    ("CP-1180", "Centrifugal pump mechanical seal", "Pumps", "Alfa Laval / generic", "Arabian Sea Marine Supply", "385", "USD", "7", "48", "2", "BV"),
    ("CP-1181", "Centrifugal pump impeller 250mm", "Pumps", "Alfa Laval / generic", "Arabian Sea Marine Supply", "920", "USD", "14", "9", "1", "BV"),
    ("CP-1180", "Centrifugal pump mechanical seal", "Pumps", "Alfa Laval / generic", "HarbourTech GmbH", "349", "EUR", "12", "22", "2", "ABS"),
    ("TC-7702", "Turbocharger cartridge assembly", "Turbocharger", "ABB A165-L", "HarbourTech GmbH", "18900", "EUR", "45", "1", "1", "ABS"),
    ("TC-7705", "Turbocharger nozzle ring", "Turbocharger", "ABB A165-L", "HarbourTech GmbH", "6450", "EUR", "30", "3", "1", "ABS"),
    ("TC-7702", "Turbocharger cartridge assembly", "Turbocharger", "ABB A165-L", "NordMarine Spares", "21400", "USD", "38", "2", "1", "DNV"),
    ("PU-3307", "Purifier bowl disc stack", "Separators", "Alfa Laval S-type", "Arabian Sea Marine Supply", "2750", "USD", "21", "5", "1", "BV"),
    ("PU-3310", "Purifier gravity disc kit", "Separators", "Alfa Laval S-type", "Arabian Sea Marine Supply", "168", "USD", "7", "60", "5", "BV"),
    ("AC-5520", "Air compressor valve plate kit", "Compressed air", "Sperre HV2/200", "NordMarine Spares", "640", "USD", "14", "18", "2", "DNV"),
    ("AC-5521", "Air compressor piston ring set", "Compressed air", "Sperre HV2/200", "NordMarine Spares", "455", "USD", "14", "11", "2", "DNV"),
    ("EL-9001", "Generator AVR module", "Electrical", "Stamford HC5", "HarbourTech GmbH", "1290", "EUR", "20", "7", "1", "ABS"),
    ("EL-9004", "Main switchboard ACB trip unit", "Electrical", "Generic 3200A ACB", "HarbourTech GmbH", "3380", "EUR", "40", "2", "1", "ABS"),
    ("HX-6100", "Plate heat exchanger gasket set", "Cooling", "Alfa Laval M10", "Arabian Sea Marine Supply", "510", "USD", "10", "25", "2", "BV"),
    ("HX-6102", "Plate heat exchanger plate (titanium)", "Cooling", "Alfa Laval M10", "Arabian Sea Marine Supply", "295", "USD", "10", "80", "10", "BV"),
    ("ST-8803", "Steering gear hydraulic seal kit", "Steering", "Rolls-Royce SR642", "NordMarine Spares", "1120", "USD", "21", "6", "1", "DNV"),
    ("ST-8805", "Steering gear pump cartridge", "Steering", "Rolls-Royce SR642", "NordMarine Spares", "4870", "USD", "42", "1", "1", "DNV"),
    ("LO-4040", "Lube oil filter element", "Lubrication", "Boll & Kirch 6.48", "Arabian Sea Marine Supply", "74", "USD", "5", "300", "20", "BV"),
    ("LO-4040", "Lube oil filter element", "Lubrication", "Boll & Kirch 6.48", "HarbourTech GmbH", "69", "EUR", "9", "150", "24", "ABS"),
    ("SF-1201", "Fire pump suction valve", "Safety", "Generic DN150", "Arabian Sea Marine Supply", "860", "USD", "18", "4", "1", "BV"),
    ("SF-1206", "CO2 system pilot cylinder valve", "Safety", "Generic CO2", "NordMarine Spares", "540", "USD", "12", "10", "1", "DNV"),
]


def procurement() -> None:
    d = ROOT / "demos" / "procurement" / "docs"
    d.mkdir(parents=True, exist_ok=True)
    with (d / "supplier_catalogue.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["part_number", "part_name", "category", "compatible_engine", "supplier", "unit_price",
                    "currency", "lead_time_days", "stock_qty", "min_order_qty", "class_certification"])
        w.writerows(CATALOGUE)
    pdf(d / "quotation_NM-Q-2026-118_NordMarine.pdf", "NordMarine Spares AS - Quotation NM-Q-2026-118", [
        ("Quotation Details", [
            "Quotation number NM-Q-2026-118 was issued on 2 November 2026 to MV Ocean Pioneer (IMO 9481123) "
            "and is valid until 2 December 2026.",
            "All prices are in USD and are quoted FCA Rotterdam (Incoterms 2020).",
            "Payment terms are 30 days net from invoice date."]),
        ("Commercial Terms", [
            "A volume discount of 5% applies to orders with a total value above USD 20,000 before freight.",
            "Freight to Singapore is charged at a flat USD 650 per consignment.",
            "All parts carry a 12-month warranty from the date of delivery and are supplied with DNV certificates."]),
    ], table=[["Item", "Part number", "Description", "Qty", "Unit price (USD)", "Lead time"],
              ["1", "MP-4410", "Fuel injector nozzle", "6", "1,840", "21 days"],
              ["2", "MP-4411", "Fuel injection pump plunger", "2", "3,260", "35 days"],
              ["3", "TC-7702", "Turbocharger cartridge assembly", "1", "21,400", "38 days"]])
    pdf(d / "quotation_ASM-7781_ArabianSea.pdf", "Arabian Sea Marine Supply LLC - Quotation ASM-7781", [
        ("Quotation Details", [
            "Quotation ASM-7781 dated 5 November 2026 is valid for 21 days from the date of issue.",
            "Prices are in USD, delivered DAP Singapore (Incoterms 2020); freight is included in the unit prices.",
            "Payment terms are 50% advance with order and 50% before dispatch."]),
        ("Commercial Terms", [
            "No volume discount is offered on this quotation.",
            "Parts carry a 6-month warranty from delivery and are supplied with Bureau Veritas (BV) certificates.",
            "Fuel injector nozzles (MP-4410) must be ordered in multiples of 4."]),
    ], table=[["Item", "Part number", "Description", "Qty", "Unit price (USD)", "Lead time"],
              ["1", "MP-4410", "Fuel injector nozzle", "8", "1,695", "28 days"],
              ["2", "CP-1180", "Centrifugal pump mechanical seal", "4", "385", "7 days"],
              ["3", "PU-3307", "Purifier bowl disc stack", "1", "2,750", "21 days"]])
    pdf(d / "quotation_HT-26-0457_HarbourTech.pdf", "HarbourTech GmbH - Angebot / Quotation HT-26-0457", [
        ("Quotation Details", [
            "Quotation HT-26-0457 was issued on 9 November 2026 and is valid for 45 days.",
            "Prices are in EUR, EXW Hamburg (Incoterms 2020); packing is charged at 2% of the order value.",
            "Payment terms are 45 days net from invoice date."]),
        ("Commercial Terms", [
            "A discount of 3% applies if payment is made within 10 days of invoice.",
            "All parts are OEM-equivalent, supplied with ABS certificates and carry an 18-month warranty from delivery.",
            "The turbocharger cartridge TC-7702 is supplied on an exchange basis; a core deposit of EUR 4,000 "
            "is refunded when the old cartridge is returned within 60 days."]),
    ], table=[["Item", "Part number", "Description", "Qty", "Unit price (EUR)", "Lead time"],
              ["1", "TC-7702", "Turbocharger cartridge assembly", "1", "18,900", "45 days"],
              ["2", "WT-2205", "Piston ring set", "6", "1,475", "18 days"],
              ["3", "CP-1180", "Centrifugal pump mechanical seal", "4", "349", "12 days"]])


# ---------------------------------------------------- unseen example (NOT a committed demo run)
def it_helpdesk() -> None:
    d = ROOT / "examples" / "it_helpdesk" / "docs"
    d.mkdir(parents=True, exist_ok=True)
    (d / "vpn_guide.md").write_text(
        "# VPN Access Guide\n\nAll staff connect to the corporate network using the GlobalConnect VPN client.\n\n"
        "## Installing\n\nDownload GlobalConnect from the self-service portal. Installation requires "
        "administrator rights; raise a ticket if you do not have them.\n\n"
        "## Troubleshooting\n\nIf the VPN disconnects every few minutes, switch the protocol from UDP to TCP in "
        "Settings. VPN sessions time out after 12 hours and require you to log in again.\n", encoding="utf-8")
    (d / "password_policy.md").write_text(
        "# Password Policy\n\nPasswords must be at least 14 characters long and contain three of: upper case, "
        "lower case, digits, symbols.\n\nPasswords expire every 180 days. The last 10 passwords cannot be reused.\n\n"
        "## Lockout\n\nAccounts lock after 5 failed sign-in attempts and unlock automatically after 30 minutes.\n",
        encoding="utf-8")


if __name__ == "__main__":
    hr()
    procurement()
    it_helpdesk()
    print("Synthetic documents written to demos/*/docs and examples/it_helpdesk/docs")
