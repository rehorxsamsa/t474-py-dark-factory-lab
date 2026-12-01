def test_index(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Klávesnice" in r.get_data(as_text=True)


def test_health(client):
    assert client.get("/health").get_json() == {"status": "ok"}


def test_products(client):
    r = client.get("/api/products")
    assert r.status_code == 200
    assert len(r.get_json()) == 6


def test_product_not_found(client):
    assert client.get("/api/products/999").status_code == 404


def test_cart_and_order_flow(client):
    r = client.post("/api/cart/items", json={"product_id": 4, "quantity": 1})
    assert r.status_code == 201

    cart = client.get("/api/cart").get_json()
    assert cart["totals"]["subtotal"] == 4990.0

    r = client.post("/api/orders", json={})
    assert r.status_code == 201
    order = r.get_json()
    assert order["totals"]["total"] == 6037.9

    assert client.get("/api/orders/" + str(order["id"])).status_code == 200
    assert client.get("/api/cart").get_json()["items"] == []


def test_add_unknown_product_returns_404(client):
    r = client.post("/api/cart/items", json={"product_id": 999, "quantity": 1})
    assert r.status_code == 404


def test_order_with_empty_cart_returns_400(client):
    assert client.post("/api/orders", json={}).status_code == 400
