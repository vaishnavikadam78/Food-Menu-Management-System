from django.db import models, transaction
from django.contrib.auth.models import User
from django.utils import timezone
from django.urls import reverse

from .managers import ItemManager


class Item(models.Model):
    class Meta:
        indexes = [
            models.Index(
                fields=["user_name", "item_price"],
                name="user_price_idx",
            )
        ]

    def __str__(self):
        return f"{self.item_name}:{self.item_price}"

    def get_absolute_url(self):
        return reverse("myapp:index")

    def delete(self, using=None, keep_parents=False):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])

    # Creation views must explicitly assign the authenticated item owner.
    user_name = models.ForeignKey(User, on_delete=models.CASCADE, db_index=True)
    item_name = models.CharField(max_length=200)
    item_desc = models.CharField(max_length=200)
    item_price = models.DecimalField(max_digits=6, decimal_places=2)
    # Default to 20 so existing and newly created items remain in stock.
    stock = models.PositiveIntegerField(default=20)
    category = models.ForeignKey(
        "Category",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="items",
    )
    item_image = models.ImageField(
        upload_to="item_images/",
        null=True,
        blank=True,
    )
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    objects = ItemManager()
    all_objects = models.Manager()


class Category(models.Model):
    name = models.CharField(max_length=100)
    added_on = models.DateField(auto_now=True)

    def __str__(self):
        return self.name


class Order(models.Model):
    class Status(models.TextChoices):
        PLACED = "PLACED", "Placed"
        PREPARING = "PREPARING", "Preparing"
        OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY", "Out for delivery"
        DELIVERED = "DELIVERED", "Delivered"
        CANCELLED = "CANCELLED", "Cancelled"

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PLACED,
    )
    items = models.ManyToManyField(
        Item,
        through="OrderItem",
        related_name="orders",
    )

    def change_status(self, new_status):
        transitions = {
            self.Status.PLACED: {self.Status.PREPARING, self.Status.CANCELLED},
            self.Status.PREPARING: {
                self.Status.OUT_FOR_DELIVERY,
                self.Status.CANCELLED,
            },
            self.Status.OUT_FOR_DELIVERY: {self.Status.DELIVERED},
            self.Status.DELIVERED: set(),
            self.Status.CANCELLED: set(),
        }

        if new_status not in self.Status.values:
            raise ValueError(f"Invalid order status: {new_status}")

        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=self.pk)
            if new_status not in transitions.get(order.status, set()):
                raise ValueError(
                    f"Cannot change order status from {order.status} to {new_status}."
                )

            if new_status == self.Status.CANCELLED:
                order_items = list(
                    order.order_items.values_list("item_id", "quantity").order_by(
                        "item_id"
                    )
                )
                locked_items = {
                    item.pk: item
                    for item in Item.all_objects.select_for_update()
                    .filter(pk__in=[item_id for item_id, _ in order_items])
                    .order_by("pk")
                }
                for item_id, quantity in order_items:
                    item = locked_items[item_id]
                    item.stock += quantity
                    item.save(update_fields=["stock"])

            order.status = new_status
            order.save(update_fields=["status"])

        self.status = new_status

    def __str__(self):
        return f"Order {self.id} by {self.user.username}"


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="order_items",
    )
    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        related_name="order_lines",
    )
    quantity = models.PositiveIntegerField()
    price_at_order = models.DecimalField(max_digits=6, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "item"],
                name="unique_item_per_order",
            )
        ]

    def __str__(self):
        return f"{self.quantity} x {self.item.item_name} (order {self.order_id})"