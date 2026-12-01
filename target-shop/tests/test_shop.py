from shop import cart, catalog, orders
from shop.pricing import calculate_totals, with_vat


def test_list_products():
    assert len(catalog.list_products()) == 6


def test_search_finds_product():
    names = [p["name"] for p in catalog.search("Monitor")]
    assert names == ["Monitor"]


def test_add_item_and_subtotal():
    cart.add_item(3, 2)
    assert cart.subtotal() == 179.0


def test_add_unknown_product():
    assert cart.add_item(999, 1) is None


def test_remove_item():
    cart.add_item(1, 1)
    cart.add_item(2, 1)
    cart.remove_item(1)
    assert [i["product_id"] for i in cart.get_items()] == [2]


def test_with_vat():
    assert with_vat(100.0) == 121.0


def test_totals_without_discount():
    totals = calculate_totals([{"price": 1000.0, "quantity": 1}])
    assert totals["vat"] == 210.0
    assert totals["shipping"] == 0.0
    assert totals["total"] == 1210.0


def test_small_order_pays_shipping():
    totals = calculate_totals([{"price": 199.0, "quantity": 1}])
    assert totals["shipping"] == 99.0


def test_create_order_clears_cart():
    cart.add_item(1, 1)
    order = orders.create_order()
    assert order["id"] == 1
    assert order["status"] == "new"
    assert cart.get_items() == []
    assert catalog.get_product(1)["stock"] == 9


def test_empty_cart_cannot_be_ordered():
    try:
        orders.create_order()
    except orders.OrderError:
        pass
    else:
        raise AssertionError("expected OrderError")
