"""
run_order_pilot.py — AGENT 1 pilot runner (Virtual MR / Order Agent)

Usage:
  python run_order_pilot.py --dry-run          # print prompts only, no calls, no Sheets
  python run_order_pilot.py --test             # call YOUR phone instead of pharmacies
  python run_order_pilot.py                    # real run — calls every pharmacy in data/pharmacies.csv
  python run_order_pilot.py --pharmacy "Ashish Medical"   # call just one pharmacy

Flow:
  1. Read data/pharmacies.csv
  2. Show the list, ask to confirm (unless --yes)
  3. For each pharmacy: build prompt, call, wait, print transcript + extracted
     order, write to Sheets
  4. Print end-of-day summary
"""

import argparse
import json
import sys

from config import AGENT_NAME, COMPANY_NAME, TEST_PHONE_NUMBER
from agent.call_manager import CallManager, build_morning_call_list
from agent.order_prompt import build_prompt
from agent.bolna_client import BolnaClient
from sheets_writer import write_order_result, write_call_log


def parse_args():
    p = argparse.ArgumentParser(description="Run the Virtual MR order-call pilot")
    p.add_argument("--test", action="store_true", help="Call your own phone (config.TEST_PHONE_NUMBER) instead of real pharmacy numbers")
    p.add_argument("--dry-run", action="store_true", help="Print prompts only — no calls placed, nothing written to Sheets")
    p.add_argument("--pharmacy", default=None, help="Only call this one pharmacy (by name)")
    p.add_argument("--yes", action="store_true", help="Skip the confirmation prompt")
    return p.parse_args()


def main():
    args = parse_args()

    pharmacies = build_morning_call_list()
    if args.pharmacy:
        pharmacies = [p for p in pharmacies if p["name"].lower() == args.pharmacy.lower()]
        if not pharmacies:
            print(f"No pharmacy named '{args.pharmacy}' found in data/pharmacies.csv")
            sys.exit(1)

    print(f"\n{'='*60}")
    print(f"  VIRTUAL MR — {AGENT_NAME} @ {COMPANY_NAME}")
    print(f"  Mode: {'DRY RUN' if args.dry_run else ('TEST (your phone)' if args.test else 'LIVE')}")
    print(f"{'='*60}\n")
    print(f"  {len(pharmacies)} pharmacy(ies) queued for order calls:\n")
    for p in pharmacies:
        print(f"    - {p['name']} ({p['owner']}) — {p['phone']} — {p['area']}")

    if not args.yes and not args.dry_run:
        confirm = input(f"\nProceed with {len(pharmacies)} call(s)? [y/N] ").strip().lower()
        if confirm != "y":
            print("Cancelled.")
            return

    manager = CallManager(bolna_client=BolnaClient())

    if not args.dry_run:
        print("\nRegistering order agent with Bolna...")
        manager.order_agent_id = manager.bolna.create_agent(
            f"{AGENT_NAME} - Order Agent", build_prompt(pharmacies[0]) if pharmacies else "",
        )

    calls_made = answered = orders_taken = total_items = 0
    test_phone = TEST_PHONE_NUMBER if args.test else None

    for pharmacy in pharmacies:
        print(f"\nCalling {pharmacy['name']}... {test_phone or pharmacy['phone']}")

        if args.dry_run:
            prompt = build_prompt(pharmacy)
            print("── PROMPT ──")
            print(prompt)
            continue

        result = manager.run_order_call(pharmacy, test_phone=test_phone)
        calls_made += 1

        print("── RESULT ──")
        print(json.dumps(result, indent=2, ensure_ascii=False))

        if result.get("call_status") == "completed":
            answered += 1
            orders = result.get("orders", [])
            if orders:
                orders_taken += 1
                total_items += sum(int(o.get("qty", 0) or 0) for o in orders)
                write_order_result(result, pharmacy)

        write_call_log(
            pharmacy["name"], test_phone or pharmacy["phone"], "order",
            result.get("call_status", "unknown"),
            duration=result.get("call_duration", 0),
            pickup=result.get("call_status") == "completed",
            completed=result.get("call_status") == "completed",
            notes=result.get("notes", ""),
        )

    if args.dry_run:
        print(f"\n[DRY RUN] {len(pharmacies)} prompt(s) printed above — no calls placed.")
        return

    print(f"\n{'='*60}")
    print("  SUMMARY")
    print(f"{'='*60}")
    print(f"  Calls made:          {calls_made}")
    print(f"  Answered:            {answered}")
    print(f"  Orders taken:        {orders_taken}")
    print(f"  Total items ordered: {total_items}")


if __name__ == "__main__":
    main()
