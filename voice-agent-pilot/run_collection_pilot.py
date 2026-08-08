"""
run_collection_pilot.py — AGENT 2 pilot runner (Collection Agent)

Usage:
  python run_collection_pilot.py --dry-run     # print prompts only, no calls, no Sheets
  python run_collection_pilot.py --test        # call YOUR phone instead of pharmacies
  python run_collection_pilot.py               # real run — calls every pharmacy > 7 days overdue

Flow:
  1. Read data/outstanding.csv
  2. Filter to pharmacies > 7 days overdue, determine escalation level per pharmacy
  3. Show the list with amounts + levels, ask to confirm (unless --yes)
  4. For each: build collection prompt, call, track any promise, write to Sheets
  5. Print summary
"""

import argparse
import json
import sys

from config import AGENT_NAME, COMPANY_NAME, TEST_PHONE_NUMBER
from agent.call_manager import CallManager, build_afternoon_call_list
from agent.collection_prompt import build_collection_prompt
from agent.bolna_client import BolnaClient
from sheets_writer import write_collection_result, write_call_log


def parse_args():
    p = argparse.ArgumentParser(description="Run the Collection Agent pilot")
    p.add_argument("--test", action="store_true", help="Call your own phone (config.TEST_PHONE_NUMBER) instead of real pharmacy numbers")
    p.add_argument("--dry-run", action="store_true", help="Print prompts only — no calls placed, nothing written to Sheets")
    p.add_argument("--pharmacy", default=None, help="Only call this one pharmacy (by name)")
    p.add_argument("--yes", action="store_true", help="Skip the confirmation prompt")
    return p.parse_args()


def main():
    args = parse_args()

    call_list = build_afternoon_call_list()
    if args.pharmacy:
        call_list = [c for c in call_list if c["pharmacy"]["name"].lower() == args.pharmacy.lower()]
        if not call_list:
            print(f"No overdue pharmacy named '{args.pharmacy}' found (either not in outstanding.csv, or < 7 days overdue)")
            sys.exit(1)

    print(f"\n{'='*60}")
    print(f"  COLLECTION AGENT — {AGENT_NAME} @ {COMPANY_NAME}")
    print(f"  Mode: {'DRY RUN' if args.dry_run else ('TEST (your phone)' if args.test else 'LIVE')}")
    print(f"{'='*60}\n")
    print(f"  {len(call_list)} pharmacy(ies) queued for collection calls:\n")
    for c in call_list:
        p, o = c["pharmacy"], c["outstanding"]
        print(f"    - {p['name']} ({p['owner']}) — Rs {o['amount_due']:.0f} — "
              f"{o['days_overdue']} days overdue — {c['level']}")

    if not call_list:
        print("\nNo pharmacies overdue past config.COLLECTION_MIN_DAYS_OVERDUE. Nothing to do.")
        return

    if not args.yes and not args.dry_run:
        confirm = input(f"\nProceed with {len(call_list)} call(s)? [y/N] ").strip().lower()
        if confirm != "y":
            print("Cancelled.")
            return

    manager = CallManager(bolna_client=BolnaClient())

    if not args.dry_run:
        print("\nRegistering collection agent with Bolna...")
        first = call_list[0]
        manager.collection_agent_id = manager.bolna.create_agent(
            f"{AGENT_NAME} - Collection Agent",
            build_collection_prompt(first["pharmacy"], first["outstanding"]),
        )

    calls_made = promises_received = 0
    promised_amount_total = 0.0
    test_phone = TEST_PHONE_NUMBER if args.test else None

    for c in call_list:
        pharmacy, outstanding, level = c["pharmacy"], c["outstanding"], c["level"]
        print(f"\nCalling {pharmacy['name']}... {test_phone or pharmacy['phone']} (Level: {level})")

        if args.dry_run:
            prompt = build_collection_prompt(pharmacy, outstanding)
            print("── PROMPT ──")
            print(prompt)
            continue

        result = manager.run_collection_call(pharmacy, outstanding, level, test_phone=test_phone)
        calls_made += 1

        print("── RESULT ──")
        print(json.dumps(result, indent=2, ensure_ascii=False))

        if result.get("call_status") == "completed":
            write_collection_result(result, pharmacy, outstanding)
            if result.get("promise_date"):
                promises_received += 1
                promised_amount_total += float(result.get("promise_amount", 0) or 0)

        write_call_log(
            pharmacy["name"], test_phone or pharmacy["phone"], "collection",
            result.get("call_status", "unknown"),
            duration=result.get("call_duration", 0),
            pickup=result.get("call_status") == "completed",
            completed=result.get("call_status") == "completed",
            notes=result.get("notes", ""),
        )

    if args.dry_run:
        print(f"\n[DRY RUN] {len(call_list)} prompt(s) printed above — no calls placed.")
        return

    print(f"\n{'='*60}")
    print("  SUMMARY")
    print(f"{'='*60}")
    print(f"  Calls made:            {calls_made}")
    print(f"  Promises received:     {promises_received}")
    print(f"  Total promised amount: Rs {promised_amount_total:.0f}")


if __name__ == "__main__":
    main()
