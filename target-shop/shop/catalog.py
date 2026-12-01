from shop.store import PRODUCTS


def list_products():
    return list(PRODUCTS.values())


def get_product(product_id):
    return PRODUCTS.get(product_id)


def search(query):
    result = []
    for p in PRODUCTS.values():
        if query in p["name"]:
            result.append(p)
    return result
