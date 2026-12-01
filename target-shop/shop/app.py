from flask import Flask, jsonify, render_template, request

from shop import cart, catalog, orders
from shop.pricing import calculate_totals

app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html", products=catalog.list_products())


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/api/products")
def products():
    q = request.args.get("q")
    if q:
        return jsonify(catalog.search(q))
    return jsonify(catalog.list_products())


@app.route("/api/products/<int:product_id>")
def product_detail(product_id):
    p = catalog.get_product(product_id)
    if p is None:
        return jsonify({"error": "Produkt nenalezen."}), 404
    return jsonify(p)


@app.route("/api/cart")
def get_cart():
    items = cart.get_items()
    return jsonify({"items": items, "totals": calculate_totals(items, request.args.get("code"))})


@app.route("/api/cart/items", methods=["POST"])
def add_to_cart():
    data = request.get_json(force=True)
    item = cart.add_item(data.get("product_id"), data.get("quantity", 1))
    if item is None:
        return jsonify({"error": "Produkt nenalezen."}), 404
    return jsonify(item), 201


@app.route("/api/cart/items/<int:product_id>", methods=["DELETE"])
def remove_from_cart(product_id):
    cart.remove_item(product_id)
    return "", 204


@app.route("/api/orders", methods=["GET"])
def order_list():
    return jsonify(orders.list_orders())


@app.route("/api/orders", methods=["POST"])
def create_order():
    data = request.get_json(silent=True) or {}
    try:
        order = orders.create_order(data.get("discount_code"))
    except orders.OrderError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(order), 201


@app.route("/api/orders/<int:order_id>")
def order_detail(order_id):
    o = orders.get_order(order_id)
    if o is None:
        return jsonify({"error": "Objednávka nenalezena."}), 404
    return jsonify(o)


@app.route("/api/orders/<int:order_id>/cancel", methods=["POST"])
def cancel_order(order_id):
    o = orders.cancel_order(order_id)
    if o is None:
        return jsonify({"error": "Objednávka nenalezena."}), 404
    return jsonify(o)
