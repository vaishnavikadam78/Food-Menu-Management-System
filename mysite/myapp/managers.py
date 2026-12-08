from django.db import models


class ItemManager(models.Manager):
    def get_queryset(self):
        # Hide both soft-deleted items and items that are out of stock.
        return super().get_queryset().filter(
            is_deleted=False,
            is_available=True,
            stock__gt=0,
        )

    def deleted(self):
        return super().get_queryset().filter(is_deleted=True)

