from shop import cart
from shop.pricing import calculate_totals
from shop.store import ORDERS, PRODUCTS


class OrderError(Exception):
    pass


def create_order(discount_code=None):
    items = cart.get_items()
    if not items:
        raise OrderError("Košík je prázdný.")

    for i in items:
        if PRODUCTS[i["product_id"]]["stock"] < i["quantity"]:
            raise OrderError("Nedostatek zboží: " + i["name"])

    order = {
        "id": len(ORDERS) + 1,
        "items": [dict(i) for i in items],
        "totals": calculate_totals(items, discount_code),
        "status": "new",
    }

    for i in items:
        PRODUCTS[i["product_id"]]["stock"] -= 1

    ORDERS.append(order)
    cart.clear()
    return order


def get_order(order_id):
    for o in ORDERS:
        if o["id"] == order_id:
            return o
    return None


def cancel_order(order_id):
    order = get_order(order_id)
    if order is None:
        return None
    ORDERS.remove(order)
    order["status"] = "cancelled"
    return order


def list_orders():
    return list(ORDERS)
