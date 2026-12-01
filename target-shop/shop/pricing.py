from shop.store import DISCOUNT_CODES

VAT_RATE = 0.21
SHIPPING_PRICE = 99.0
FREE_SHIPPING_FROM = 1000.0  # cena zbozi s DPH, od ktere je doprava zdarma


def with_vat(amount):
    return amount * (1 + VAT_RATE)


def discount_amount(subtotal, percent):
    return with_vat(subtotal) * percent / 100


def shipping(goods_with_vat):
    if goods_with_vat > FREE_SHIPPING_FROM:
        return 0.0
    return SHIPPING_PRICE


def round_czk(amount):
    return round(amount, 2)


def calculate_totals(items, discount_code=None):
    subtotal = 0.0
    for i in items:
        subtotal += i["price"] * i["quantity"]

    percent = DISCOUNT_CODES.get(discount_code, 0)
    discount = discount_amount(subtotal, percent)

    net = subtotal - discount
    vat = net * VAT_RATE
    goods_with_vat = net + vat
    ship = shipping(goods_with_vat)

    return {
        "subtotal": round_czk(subtotal),
        "discount": round_czk(discount),
        "vat": round_czk(vat),
        "shipping": ship,
        "total": round_czk(goods_with_vat + ship),
    }
