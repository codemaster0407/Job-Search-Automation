import os
import csv
from datetime import datetime


TRACKER_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'job_applications.csv')

COLUMNS = ['Date Applied', 'Company Name', 'Role', 'Status', 'Remarks']


def _ensure_csv_exists():
    """Create the CSV with a header row if it doesn't already exist."""
    if not os.path.exists(TRACKER_PATH):
        with open(TRACKER_PATH, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
        print(f"📋 Created job application tracker: {TRACKER_PATH}")


def _application_exists(company_name: str, role: str) -> bool:
    """Return True if an entry for this company + role already exists."""
    if not os.path.exists(TRACKER_PATH):
        return False
    with open(TRACKER_PATH, 'r', newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row['Company Name'].strip().lower() == company_name.strip().lower() \
                    and row['Role'].strip().lower() == role.strip().lower():
                return True
    return False


def log_application(company_name: str, role: str, status: str = 'Applied', remarks: str = ''):
    """
    Append a new job application row to the tracker CSV.

    Args:
        company_name: Name of the company.
        role:         Job title / role applied for.
        status:       Application status (default: 'Applied').
        remarks:      Any free-text notes (default: empty).
    """
    _ensure_csv_exists()

    if _application_exists(company_name, role):
        print(f"⚠️  Application for '{role}' at '{company_name}' already logged — skipping duplicate.")
        return

    date_applied = datetime.now().strftime('%Y-%m-%d')
    row = {
        'Date Applied': date_applied,
        'Company Name': company_name,
        'Role':         role,
        'Status':       status,
        'Remarks':      remarks,
    }

    with open(TRACKER_PATH, 'a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writerow(row)

    print(f"✅ Logged application → {company_name} | {role} | {date_applied}")
    print(f"   Tracker saved at: {TRACKER_PATH}")
