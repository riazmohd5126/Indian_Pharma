"""
sheets_writer.py — VOICE AGENT PILOT
Writes order-call and collection-call results to Google Sheets.

Uses the same service-account credentials pattern as the existing MR
Pipeline (../sheets_writer.py) — set SERVICE_ACCOUNT_JSON in config.py to
the same JSON file if you want everything in one Google Cloud project.

Tabs (auto-created, headers self-heal on every write):
  orders           — one row per product ordered on an order call
  collections      — one row per collection call
  call_log         — one row per call attempt, any type
  promise_tracker  — one row per payment promise, updated as it's kept/broken
"""

import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime

from config import (
    GOOGLE_SHEET_ID, SERVICE_ACCOUNT_JSON,
    SHEET_ORDERS, SHEET_COLLECTIONS, SHEET_CALL_LOG, SHEET_PROMISE_TRACKER,
)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

ORDERS_HEADERS = [
    "Date", "Pharmacy Name", "Owner", "Area", "Phone",
    "Product Name", "Quantity", "Unit", "Call Duration",
    "Agent Type", "Timestamp",
]

COLLECTIONS_HEADERS = [
    "Date", "Pharmacy Name", "Owner", "Phone",
    "Amount Due", "Days Overdue", "Escalation Level",
    "Promise Date", "Promise Amount", "Call Duration",
    "Call Status", "Timestamp",
]

CALL_LOG_HEADERS = [
    "Date", "Time", "Pharmacy", "Phone", "Agent Type",
    "Call Status", "Duration", "Pickup", "Completed",
    "Retry Count", "Notes",
]

PROMISE_TRACKER_HEADERS = [
    "Pharmacy Name", "Phone", "Promise Date", "Promise Amount",
    "Actual Payment Date", "Actual Amount", "Status (kept/broken)",
    "Days Since Promise", "Auto Escalated",
]

_HEADER_FORMAT = {
    "backgroundColor": {"red": 0.11, "green": 0.17, "blue": 0.29},
    "textFormat": {"bold": True, "foregroundColor": {"red": 1, "green": 1, "blue": 1}},
    "horizontalAlignment": "CENTER",
}


def _get_sheet():
    creds = Credentials.from_service_account_file(SERVICE_ACCOUNT_JSON, scopes=SCOPES)
    client = gspread.authorize(creds)
    return client.open_by_key(GOOGLE_SHEET_ID)


def _ensure_tab(sheet, tab_name: str, headers: list):
    """Get-or-create a worksheet and make sure row 1 matches `headers` exactly
    (self-healing — fixes headers if someone edits/reorders them by hand)."""
    try:
        ws = sheet.worksheet(tab_name)
        if ws.row_values(1) != headers:
            ws.delete_rows(1)
            ws.insert_row(headers, 1)
            ws.format("1:1", _HEADER_FORMAT)
            ws.freeze(rows=1)
            print(f"  ✓ Headers fixed: {tab_name}")
    except gspread.WorksheetNotFound:
        ws = sheet.add_worksheet(title=tab_name, rows=1000, cols=len(headers))
        ws.append_row(headers)
        ws.format("1:1", _HEADER_FORMAT)
        ws.freeze(rows=1)
        print(f"  ✓ Tab created: {tab_name}")
    return ws


def write_order_result(result: dict, pharmacy: dict) -> int:
    """Write one order-call result. One row per product ordered.
    Returns the number of rows written."""
    orders = result.get("orders", [])
    if not orders:
        return 0

    sheet = _get_sheet()
    ws = _ensure_tab(sheet, SHEET_ORDERS, ORDERS_HEADERS)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    today = datetime.now().strftime("%Y-%m-%d")
    rows_written = 0

    for order in orders:
        row = [
            today,
            result.get("pharmacy", pharmacy.get("name", "")),
            result.get("owner", pharmacy.get("owner", "")),
            pharmacy.get("area", ""),
            pharmacy.get("phone", ""),
            order.get("product", ""),
            order.get("qty", 0),
            order.get("unit", ""),
            result.get("call_duration", 0),
            "order",
            ts,
        ]
        ws.append_row(row)
        rows_written += 1

    print(f"  ✓ {rows_written} order line(s) written — {result.get('pharmacy', '')}")
    return rows_written


def write_collection_result(result: dict, pharmacy: dict, outstanding: dict) -> str:
    """Write one collection-call result. Returns 'written'."""
    sheet = _get_sheet()
    ws = _ensure_tab(sheet, SHEET_COLLECTIONS, COLLECTIONS_HEADERS)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    today = datetime.now().strftime("%Y-%m-%d")

    row = [
        today,
        result.get("pharmacy", pharmacy.get("name", "")),
        result.get("owner", pharmacy.get("owner", "")),
        pharmacy.get("phone", ""),
        outstanding.get("amount_due", 0),
        outstanding.get("days_overdue", 0),
        result.get("escalation_level", ""),
        result.get("promise_date", ""),
        result.get("promise_amount", 0),
        result.get("call_duration", 0),
        result.get("call_status", ""),
        ts,
    ]
    ws.append_row(row)
    print(f"  ✓ Collection result written — {result.get('pharmacy', '')}")

    if result.get("promise_date"):
        write_promise(result, pharmacy)

    return "written"


def write_call_log(pharmacy_name: str, phone: str, agent_type: str, call_status: str,
                    duration: int = 0, pickup: bool = False, completed: bool = False,
                    retry_count: int = 0, notes: str = "") -> str:
    sheet = _get_sheet()
    ws = _ensure_tab(sheet, SHEET_CALL_LOG, CALL_LOG_HEADERS)
    now = datetime.now()

    row = [
        now.strftime("%Y-%m-%d"),
        now.strftime("%H:%M:%S"),
        pharmacy_name,
        phone,
        agent_type,
        call_status,
        duration,
        "Yes" if pickup else "No",
        "Yes" if completed else "No",
        retry_count,
        notes,
    ]
    ws.append_row(row)
    return "written"


def write_promise(result: dict, pharmacy: dict) -> str:
    sheet = _get_sheet()
    ws = _ensure_tab(sheet, SHEET_PROMISE_TRACKER, PROMISE_TRACKER_HEADERS)

    row = [
        result.get("pharmacy", pharmacy.get("name", "")),
        pharmacy.get("phone", ""),
        result.get("promise_date", ""),
        result.get("promise_amount", 0),
        "",   # Actual Payment Date — filled in later once MARG confirms payment
        "",   # Actual Amount
        "pending",
        0,
        "No",
    ]
    ws.append_row(row)
    print(f"  ✓ Promise logged — {result.get('pharmacy', '')} on {result.get('promise_date', '')}")
    return "written"
