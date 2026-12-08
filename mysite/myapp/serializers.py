from django.contrib.auth.models import User

from rest_framework import serializers

from .models import Item, Order, OrderItem


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email"]


class ItemSerializer(serializers.ModelSerializer):
    user_name = UserSerializer(read_only=True)

    class Meta:
        model = Item
        read_only_fields = ["is_deleted", "deleted_at"]
        fields = [
            "id",
            "user_name",
            "item_name",
            "item_desc",
            "item_price",
            "stock",
            "category",
            "item_image",
            "is_available",
            "created_at",
            "is_deleted",
            "deleted_at",
        ]

    def validate_item_price(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "Item price must be greater than zero."
            )
        return value

    def validate_stock(self, value):
        if value < 0:
            raise serializers.ValidationError("Stock cannot be negative.")
        return value

    def validate(self, data):
        name = data.get("item_name", getattr(self.instance, "item_name", ""))
        description = data.get(
            "item_desc",
            getattr(self.instance, "item_desc", ""),
        )
        if name.lower() == description.lower():
            raise serializers.ValidationError(
                "Item name and description cannot be the same."
            )
        return data


class OrderSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    user = serializers.StringRelatedField()
    status = serializers.CharField(read_only=True)

    class Meta:
        model = Order
        fields = ["id", "user", "created_at", "status", "items"]

    def get_items(self, order):
        return OrderItemSerializer(
            order.order_items.select_related("item").all(),
            many=True,
        ).data


class OrderItemSerializer(serializers.ModelSerializer):
    item = ItemSerializer(read_only=True)

    class Meta:
        model = OrderItem
        fields = ["item", "quantity", "price_at_order"]