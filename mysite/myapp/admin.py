from django.contrib import admin
from django.contrib import messages

from .models import Category, Item, Order, OrderItem


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = (
        "item_name",
        "category",
        "stock",
        "item_price",
        "is_available",
    )
    list_filter = ("category", "is_available")
    search_fields = ("item_name",)

    def get_queryset(self, request):
        return Item.all_objects.all()


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    readonly_fields = ("item", "quantity", "price_at_order")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    inlines = [OrderItemInline]
    list_display = ("id", "user", "status", "created_at")
    list_filter = ("status",)
    readonly_fields = ("status",)
    actions = (
        "mark_preparing",
        "mark_out_for_delivery",
        "mark_delivered",
        "cancel_orders",
    )

    def has_delete_permission(self, request, obj=None):
        return False

    def _transition_orders(self, request, queryset, new_status, label):
        changed = 0
        rejected = 0
        for order in queryset:
            try:
                order.change_status(new_status)
            except ValueError:
                rejected += 1
            else:
                changed += 1

        if changed:
            self.message_user(
                request,
                f"{changed} order(s) changed to {label}.",
                level=messages.SUCCESS,
            )
        if rejected:
            self.message_user(
                request,
                f"{rejected} order(s) could not transition to {label}.",
                level=messages.WARNING,
            )

    @admin.action(
        description="Mark selected orders as preparing",
        permissions=["change"],
    )
    def mark_preparing(self, request, queryset):
        self._transition_orders(
            request,
            queryset,
            Order.Status.PREPARING,
            "Preparing",
        )

    @admin.action(
        description="Mark selected orders out for delivery",
        permissions=["change"],
    )
    def mark_out_for_delivery(self, request, queryset):
        self._transition_orders(
            request,
            queryset,
            Order.Status.OUT_FOR_DELIVERY,
            "Out for delivery",
        )

    @admin.action(
        description="Mark selected orders as delivered",
        permissions=["change"],
    )
    def mark_delivered(self, request, queryset):
        self._transition_orders(
            request,
            queryset,
            Order.Status.DELIVERED,
            "Delivered",
        )

    @admin.action(
        description="Cancel selected orders and restore stock",
        permissions=["change"],
    )
    def cancel_orders(self, request, queryset):
        self._transition_orders(
            request,
            queryset,
            Order.Status.CANCELLED,
            "Cancelled",
        )