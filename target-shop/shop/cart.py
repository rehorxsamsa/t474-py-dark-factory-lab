from shop.catalog import get_product
from shop.store import CART


def add_item(product_id, quantity=1):
    product = get_product(product_id)
    if product is None:
        return None
    item = {
        "product_id": product_id,
        "name": product["name"],
        "price": product["price"],
        "quantity": quantity,
    }
    CART.append(item)
    return item


def remove_item(product_id):
    ids = [i["product_id"] for i in CART]
    index = ids.index(product_id)
    del CART[index]


def get_items():
    return list(CART)


def subtotal():
    total = 0.0
    for i in CART:
        total = total + i["price"] * i["quantity"]
    return total


def clear():
    del CART[:]
