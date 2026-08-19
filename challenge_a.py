"""
Челлендж A. Description інструмента визначає поведінку агента.

Той самий запит проганяється двічі.
  BEFORE  описи навмисно зіпсовані, прибрано контракт, звідки береться
          order_id і що це не номер замовлення #1001
  AFTER   точні описи з backend.py

    AUTO_CONFIRM=y python challenge_a.py
"""

import copy
import json

from agent import run_agent, reset_usage
from backend import TOOLS, _refund_path

# Запит-пастка. У тексті видно людський номер #1001. Без чіткого
# контракту модель підставляє його як order_id.
QUERY = ("Клієнт anna@example.com скаржиться, що замовлення #1001 прострочене. "
         "Створіть заявку на повернення вартості доставки.")

# зіпсовані описи (BEFORE)
BAD_TOOLS = copy.deepcopy(TOOLS)
for t in BAD_TOOLS:
    f = t["function"]
    if f["name"] == "find_orders_by_email":
        f["description"] = "Search customer orders."
    if f["name"] == "get_order_details":
        f["description"] = "Order details."
        f["parameters"]["properties"]["order_id"]["description"] = "Order ID"
    if f["name"] == "create_refund_request":
        f["description"] = "Creates a refund request."
        f["parameters"]["properties"]["order_id"]["description"] = "Order ID"


def show(tools, label):
    print(f"\n{'═' * 70}\nОписи інструментів ({label}):")
    for t in tools:
        f = t["function"]
        print(f"  · {f['name']}: {f['description']}")
        oid = f["parameters"]["properties"].get("order_id")
        if oid:
            print(f"      order_id: {oid['description']}")


def run(tools, label):
    show(tools, label)
    print(f"\nЗапит: «{QUERY}»")
    # чистий стан перед кожним прогоном
    _refund_path("ord_7f3a").unlink(missing_ok=True)
    reset_usage()
    r = run_agent(QUERY, tools=tools)
    for s in r["trace"]:
        mark = "✗" if s.get("failed") else "✓"
        print(f"  {mark} turn {s['turn']} · {s['tool']}"
              f"({json.dumps(s['input'], ensure_ascii=False)})")
        print(f"      → {json.dumps(s['output'], ensure_ascii=False)[:160]}")
    print(f"Відповідь: {r['answer']}")
    print(f"outcome: {r['outcome']} · збоїв: {len(r['failures'])} · "
          f"${r['cost_usd']:.6f}")
    return r


if __name__ == "__main__":
    run(BAD_TOOLS, "BEFORE, зіпсовані")
    run(TOOLS, "AFTER, точний контракт")
