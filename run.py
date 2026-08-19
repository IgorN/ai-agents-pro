"""
Запуск агента підтримки TechShop.

    python run.py "Замовлення на anna@example.com не прийшло, поверніть гроші за доставку"
    python run.py --budget 0.0003 "..."    # демо бюджет-гварда
"""

import argparse
import json

from agent import run_agent, reset_usage
from config import BUDGET_USD, MODEL, MAX_TURNS

DEFAULT_QUERY = ("Добрий день! Моє замовлення на пошту anna@example.com "
                 "досі не прийшло. Поверніть мені гроші за доставку.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?", default=DEFAULT_QUERY)
    ap.add_argument("--budget", type=float, default=BUDGET_USD)
    args = ap.parse_args()

    print(f"Запит: «{args.query}»")
    print(f"Модель: {MODEL} · MAX_TURNS={MAX_TURNS} · бюджет ${args.budget}")
    print("─" * 70)

    reset_usage()
    result = run_agent(args.query, budget_usd=args.budget)

    for step in result["trace"]:
        mark = "✗" if step.get("failed") else "✓"
        print(f"  {mark} turn {step['turn']} · {step['tool']}"
              f"({json.dumps(step['input'], ensure_ascii=False)})")
        print(f"      → {json.dumps(step['output'], ensure_ascii=False)[:180]}")

    print("─" * 70)
    print(f"Відповідь: {result['answer']}")
    print(f"\noutcome: {result['outcome']}"
          + (" · no_tool_used!" if result.get("no_tool_used") else ""))
    if result["failures"]:
        print(f"збої інструментів: {result['failures']}")
    u = result["usage"]
    print(f"викликів API: {u['calls']} · токени {u['in']}→{u['out']} · "
          f"вартість ${result['cost_usd']:.6f} · {result['elapsed_sec']}с")


if __name__ == "__main__":
    main()
