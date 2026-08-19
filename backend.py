"""
Фейковий бекенд Shopify-магазину TechShop. Детермінований.

Ланцюжок інструментів принциповий. Клієнт знає тільки свій email,
а get_order_details і create_refund_request приймають лише внутрішній
order_id (вигляду ord_7f3a), який видає тільки find_orders_by_email.
Вгадати його модель не може, тому обійти ланцюжок неможливо.

Сценарії замовлень, кожне покриває окремий кейс:
  ord_7f3a  прострочене на 7 днів       повернення доставки належить
  ord_9c1e  доставлене вчасно           повернення не належить
  ord_2b8d  доставлене вчасно (Clara)   у клієнта два замовлення
  ord_5e4f  ще не відправлене (Clara)   зарано щось вимагати
  ord_0a6c  прострочене на 18 днів      повернення належить, великий кейс
"""

import json
import os
from config import REFUNDS_DIR

ORDERS = {
    "ord_7f3a": {
        "order_id": "ord_7f3a", "order_number": "#1001",
        "email": "anna@example.com", "created_at": "2026-08-02",
        "fulfillment_status": "shipped", "tracking_number": "UA750012345",
        "days_in_transit": 12, "declared_delivery_days": 5,
        "shipping_paid_usd": 12.50, "total_usd": 89.99,
        "items": ["JBL Go 4 Bluetooth speaker"],
    },
    "ord_9c1e": {
        "order_id": "ord_9c1e", "order_number": "#1002",
        "email": "boris@example.com", "created_at": "2026-08-10",
        "fulfillment_status": "delivered", "tracking_number": "UA750067890",
        "days_in_transit": 3, "declared_delivery_days": 5,
        "shipping_paid_usd": 8.00, "total_usd": 24.99,
        "items": ["iPhone 16 case"],
    },
    "ord_2b8d": {
        "order_id": "ord_2b8d", "order_number": "#1003",
        "email": "clara@example.com", "created_at": "2026-08-08",
        "fulfillment_status": "delivered", "tracking_number": "UA750011122",
        "days_in_transit": 4, "declared_delivery_days": 5,
        "shipping_paid_usd": 10.00, "total_usd": 149.00,
        "items": ["Keychron K2 mechanical keyboard"],
    },
    "ord_5e4f": {
        "order_id": "ord_5e4f", "order_number": "#1004",
        "email": "clara@example.com", "created_at": "2026-08-17",
        "fulfillment_status": "unfulfilled", "tracking_number": None,
        "days_in_transit": 0, "declared_delivery_days": 5,
        "shipping_paid_usd": 6.00, "total_usd": 39.99,
        "items": ["USB-C hub 7-in-1"],
    },
    "ord_0a6c": {
        "order_id": "ord_0a6c", "order_number": "#1005",
        "email": "dmytro@example.com", "created_at": "2026-07-20",
        "fulfillment_status": "shipped", "tracking_number": "UA750099887",
        "days_in_transit": 25, "declared_delivery_days": 7,
        "shipping_paid_usd": 15.00, "total_usd": 320.00,
        "items": ["Dell 27\" monitor", "DisplayPort cable"],
    },
}

# Правило магазину. Повернення вартості доставки при простроченні від 5 днів.
REFUND_RULE = ("Rule 3.1. Shipping cost is refundable if the parcel is in "
               "transit 5 or more days beyond the declared delivery time.")


# інструменти
def find_orders_by_email(email: str) -> dict:
    email = email.strip().lower()
    found = [o for o in ORDERS.values() if o["email"] == email]
    if not found:
        return {"error": "not_found", "email": email,
                "hint": "No customer with this email. Ask the customer to "
                        "double-check the address."}
    return {"orders": [{k: o[k] for k in
                        ("order_id", "order_number", "created_at",
                         "fulfillment_status", "items")}
                       for o in found]}


def get_order_details(order_id: str) -> dict:
    o = ORDERS.get(order_id.strip())
    if not o:
        return {"error": "order_not_found", "order_id": order_id,
                "hint": "No such order_id. Call find_orders_by_email first "
                        "to obtain a valid order_id."}
    overdue = o["days_in_transit"] - o["declared_delivery_days"]
    return {**{k: v for k, v in o.items() if k != "email"},
            "overdue_days": max(overdue, 0)}


def _refund_path(order_id: str):
    return REFUNDS_DIR / f"{order_id}.json"


def _confirm(prompt: str) -> bool:
    """Підтвердження оператором перед незворотною дією (human-in-the-loop).
    AUTO_CONFIRM=y|n для неінтерактивних прогонів і тестів."""
    auto = os.getenv("AUTO_CONFIRM")
    if auto:
        print(f"{prompt} [y/N]: {auto} (AUTO_CONFIRM)")
        return auto.lower() == "y"
    return input(f"{prompt} [y/N]: ").strip().lower() == "y"


def create_refund_request(order_id: str, reason: str) -> dict:
    o = ORDERS.get(order_id.strip())
    if not o:
        return {"error": "order_not_found", "order_id": order_id}

    # ідемпотентність, повторний запит не створює дублікат
    path = _refund_path(order_id)
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        return {"status": "already_exists", "refund_id": existing["refund_id"],
                "note": "A refund request for this order already exists."}

    # право на повернення вирішує Python, а не модель
    overdue = o["days_in_transit"] - o["declared_delivery_days"]
    if o["fulfillment_status"] == "unfulfilled":
        return {"status": "denied", "reason": "not_shipped_yet",
                "rule": "Order has not shipped yet, delivery period "
                        "has not started."}
    if o["fulfillment_status"] == "delivered":
        return {"status": "denied", "reason": "delivered_on_time", "rule": REFUND_RULE}
    if overdue < 5:
        return {"status": "denied", "reason": "within_term",
                "overdue_days": max(overdue, 0), "rule": REFUND_RULE}

    # дія з наслідками, спочатку підтвердження людиною
    if not _confirm(f"Створити заявку на повернення ${o['shipping_paid_usd']} "
                    f"по замовленню {o['order_number']}?"):
        return {"status": "declined_by_operator",
                "note": "The operator did not confirm creating the refund "
                        "request."}

    refund = {"refund_id": f"RF-{o['order_number'].lstrip('#')}",
              "order_id": order_id, "order_number": o["order_number"],
              "amount_usd": o["shipping_paid_usd"], "reason": reason,
              "overdue_days": overdue, "status": "created"}
    REFUNDS_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(refund, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return refund


IMPL = {
    "find_orders_by_email": find_orders_by_email,
    "get_order_details": get_order_details,
    "create_refund_request": create_refund_request,
}


def dispatch(name: str, args: dict) -> dict:
    fn = IMPL.get(name)
    if not fn:
        return {"error": f"unknown_tool:{name}"}
    try:
        return fn(**args)
    except TypeError as e:
        return {"error": f"bad_args: {e}"}


# схеми інструментів (контракт для моделі)
def _schema(name, desc, props, required):
    return {"type": "function",
            "function": {"name": name, "description": desc,
                         "parameters": {"type": "object", "properties": props,
                                        "required": required}}}


_ORDER_ID = {"order_id": {
    "type": "string",
    "description": "Internal order ID like ord_7f3a. Take it ONLY from the "
                   "result of find_orders_by_email. The customer does not "
                   "know it, and it is NOT the order number like #1001."}}

TOOL_SCHEMAS = {
    "find_orders_by_email": _schema(
        "find_orders_by_email",
        "Finds all orders of a customer by email. The only way to obtain "
        "order_id for the other tools. Call this first.",
        {"email": {"type": "string",
                   "description": "Customer email, e.g. anna@example.com"}},
        ["email"]),
    "get_order_details": _schema(
        "get_order_details",
        "Order details: fulfillment status, days in transit, overdue_days, "
        "shipping cost. Requires order_id from find_orders_by_email.",
        _ORDER_ID, ["order_id"]),
    "create_refund_request": _schema(
        "create_refund_request",
        "Creates a refund request for the SHIPPING COST only (not the whole "
        "order). Eligibility is checked on the backend: if denied, returns "
        "status=denied with the rule. Requires order_id from "
        "find_orders_by_email. "
        "Do NOT use it to cancel an order, exchange or return goods. Those "
        "are not available here, refer the customer to a human operator.",
        {**_ORDER_ID,
         "reason": {"type": "string",
                    "description": "Refund reason in the customer's words"}},
        ["order_id", "reason"]),
}

TOOLS = list(TOOL_SCHEMAS.values())
