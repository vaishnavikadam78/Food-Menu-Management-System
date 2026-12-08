import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic.edit import DeleteView, UpdateView

from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication

from .forms import ItemForm
from .models import Category, Item, Order, OrderItem
from .permissions import IsOwnerOrReadOnly
from .serializers import ItemSerializer, OrderSerializer

logger = logging.getLogger(__name__)


class CheckoutError(Exception):
    pass


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Order.objects.all()
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset().select_related("user").prefetch_related(
            "order_items__item"
        )
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(user=self.request.user)


class ItemViewSet(viewsets.ModelViewSet):
    queryset = Item.objects.all()
    serializer_class = ItemSerializer
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsOwnerOrReadOnly]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = ["category"]
    search_fields = ["item_name", "item_price"]

    def get_queryset(self):
        if self.action in {"update", "partial_update", "destroy"}:
            return Item.all_objects.filter(is_deleted=False)
        return super().get_queryset()

    def perform_create(self, serializer):
        serializer.save(user_name=self.request.user)

def index(request):
    logger.info("Fetching all items from the database")
    logger.info(
        f"User{timezone.now().isoformat()} {request.user} requested item list from {request.META.get('REMOTE_ADDR')}"
    )

    item_list = Item.objects.all()
    categories = Category.objects.order_by("name")
    selected_category_id = ""
    category_id = request.GET.get("category", "")
    if category_id.isdecimal():
        selected_category = categories.filter(pk=int(category_id)).first()
        if selected_category:
            selected_category_id = selected_category.pk
            item_list = item_list.filter(category=selected_category)
    item_list = item_list.order_by("id")

    logger.debug(f"Found {item_list.count()} items")

    paginator = Paginator(item_list, 5)

    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    preparing_orders = Order.objects.filter(
        status=Order.Status.PREPARING
    ).count()
    estimated_time = (
        "45 min (kitchen busy)" if preparing_orders > 5 else "30 min"
    )

    return render(
        request,
        "myapp/index.html",
        {
            "page_obj": page_obj,
            "estimated_time": estimated_time,
            "categories": categories,
            "selected_category_id": selected_category_id,
        },
    )


@login_required
def order_history(request):
    orders = (
        Order.objects.filter(user=request.user)
        .prefetch_related("order_items__item")
        .order_by("-created_at")
    )
    return render(request, "myapp/order_history.html", {"orders": orders})


@login_required
def my_items(request):
    items = (
        Item.all_objects.filter(user_name=request.user, is_deleted=False)
        .select_related("category")
        .order_by("item_name")
    )
    return render(request, "myapp/my_items.html", {"items": items})


def detail(request, id):
    logger.info(f"Fetching an item with id: {id}")
    item = get_object_or_404(Item, pk=id)
    logger.debug(f"Item found {item.item_name} (${item.item_price})")
    context = {"item": item}

    return render(request, "myapp/detail.html", context)


@login_required
def create_item(request):
    form = ItemForm(request.POST or None, request.FILES or None)

    if request.method == "POST":
        if form.is_valid():
            item = form.save(commit=False)
            item.user_name = request.user
            item.save()
            return redirect("myapp:index")

    context = {"form": form}

    return render(request, "myapp/item_form.html", context)


def _get_checkout_quantities(post_data):
    quantities = {}
    for key, value in post_data.items():
        if not key.startswith("quantity_"):
            continue

        try:
            item_id = int(key.removeprefix("quantity_"))
            quantity = int(value)
        except ValueError:
            return None, "Enter a valid whole-number quantity."

        if item_id <= 0 or quantity < 0:
            return None, "Quantities must be zero or greater."

        if quantity:
            quantities[item_id] = quantity

    if not quantities:
        return None, "Choose at least one item to place an order."

    return quantities, None


def _place_order(user, quantities):
    with transaction.atomic():
        locked_items = {
            item.pk: item
            for item in Item.all_objects.select_for_update()
            .filter(
                pk__in=quantities,
                is_deleted=False,
                is_available=True,
            )
            .order_by("pk")
        }

        if len(locked_items) != len(quantities):
            raise CheckoutError("One or more selected items are no longer available.")

        for item_id, quantity in quantities.items():
            item = locked_items[item_id]
            if quantity > item.stock:
                raise CheckoutError(
                    f"Only {item.stock} of {item.item_name} left in stock."
                )

        order = Order.objects.create(user=user)
        order_items = []
        for item_id, quantity in quantities.items():
            item = locked_items[item_id]
            item.stock -= quantity
            item.save(update_fields=["stock"])
            order_items.append(
                OrderItem(
                    order=order,
                    item=item,
                    quantity=quantity,
                    price_at_order=item.item_price,
                )
            )
        OrderItem.objects.bulk_create(order_items)


@login_required
def checkout(request):
    if request.method == "POST":
        quantities, error = _get_checkout_quantities(request.POST)
        if error:
            messages.error(request, error)
            return redirect("myapp:checkout")

        try:
            _place_order(request.user, quantities)
        except CheckoutError as error:
            messages.error(request, str(error))
            return redirect("myapp:checkout")

        messages.success(request, "Your order was placed successfully.")
        return redirect("myapp:index")

    return render(
        request,
        "myapp/checkout.html",
        {"items": Item.objects.all().order_by("item_name")},
    )


class ItemUpdateView(LoginRequiredMixin, UpdateView):
    model = Item
    fields = [
        "item_name",
        "item_desc",
        "category",
        "item_price",
        "stock",
        "is_available",
        "item_image",
    ]
    template_name_suffix = "_update_form"
    success_url = reverse_lazy("myapp:index")

    def get_queryset(self):
        return Item.all_objects.filter(
            user_name=self.request.user,
            is_deleted=False,
        )


class ItemDeleteView(LoginRequiredMixin, DeleteView):
    model = Item
    success_url = reverse_lazy("myapp:index")

    def get_queryset(self):
        return Item.all_objects.filter(
            user_name=self.request.user,
            is_deleted=False,
        )
