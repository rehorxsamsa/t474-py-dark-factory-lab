# Globalni stav obchodu - "databaze" v pameti.
# Stary styl: zadne typy, sdilene globalni promenne.

PRODUCTS = {}
CART = []
ORDERS = []

DISCOUNT_CODES = {
    "SLEVA10": 10,
}

INITIAL_PRODUCTS = [
    {"id": 1, "name": "Klávesnice", "price": 1000.0, "stock": 10},
    {"id": 2, "name": "Myš", "price": 349.9, "stock": 25},
    {"id": 3, "name": "USB kabel", "price": 89.5, "stock": 100},
    {"id": 4, "name": "Monitor", "price": 4990.0, "stock": 5},
    {"id": 5, "name": "Podložka pod myš", "price": 199.0, "stock": 40},
    {"id": 6, "name": "Sluchátka", "price": 1490.0, "stock": 8},
]


def reset():
    PRODUCTS.clear()
    for p in INITIAL_PRODUCTS:
        PRODUCTS[p["id"]] = dict(p)
    del CART[:]
    del ORDERS[:]


reset()
