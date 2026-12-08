from django import template
from decimal import Decimal

register = template.Library()


@register.filter(name='currency')
def currency(value):
    try:
        float_value = float(value)
        return f"${float_value}"
    except (ValueError, TypeError):
        return value


@register.filter(name='discount')
def discount(value, percentage):

    value = Decimal(value)
    percentage = Decimal(percentage)

    return value - (value * (percentage / Decimal("100")))


@register.filter
def image_exists(image):
    if not image:
        return False

    return image.storage.exists(image.name)


@register.filter
def order_total(order):
    total = Decimal("0.00")
    for line in order.order_items.all():
        total += line.price_at_order * line.quantity

    return total