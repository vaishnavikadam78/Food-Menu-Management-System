from io import BytesIO
import tempfile
from decimal import Decimal

from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import Permission, User
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from .admin import OrderAdmin
from .forms import ItemForm
from .models import Category, Item, Order, OrderItem


def test_image(name):
    image = Image.new("RGB", (2, 2), color="green")
    image_file = BytesIO()
    image.save(image_file, format="PNG")
    return SimpleUploadedFile(name, image_file.getvalue(), content_type="image/png")


class ItemValidationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="validation-user")
        self.api_client = APIClient()
        self.api_client.force_authenticate(user=self.user)

    def test_form_rejects_zero_or_negative_price(self):
        for price in ["-1.00", "0.00"]:
            with self.subTest(price=price):
                form = ItemForm(
                    data={
                        "item_name": "Soup",
                        "item_desc": "Warm vegetable broth",
                        "item_price": price,
                        "stock": 2,
                        "is_available": "on",
                    }
                )

                self.assertFalse(form.is_valid())
                self.assertIn("item_price", form.errors)

    def test_form_rejects_negative_stock(self):
        form = ItemForm(
            data={
                "item_name": "Soup",
                "item_desc": "Warm vegetable broth",
                "item_price": "4.00",
                "stock": -1,
                "is_available": "on",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("stock", form.errors)

    def test_api_rejects_zero_or_negative_price(self):
        for price in ["-1.00", "0.00"]:
            with self.subTest(price=price):
                response = self.api_client.post(
                    reverse("myapp:item-list"),
                    {
                        "item_name": "Soup",
                        "item_desc": "Warm vegetable broth",
                        "item_price": price,
                        "stock": 2,
                    },
                    format="json",
                )

                self.assertEqual(response.status_code, 400)
                self.assertIn("item_price", response.data)

    def test_api_rejects_negative_stock(self):
        response = self.api_client.post(
            reverse("myapp:item-list"),
            {
                "item_name": "Soup",
                "item_desc": "Warm vegetable broth",
                "item_price": "4.00",
                "stock": -1,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("stock", response.data)


class CheckoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="buyer", password="test-pass")
        self.client.force_login(self.user)
        self.item = Item.objects.create(
            user_name=self.user,
            item_name="Tea",
            item_desc="Black tea",
            item_price=Decimal("3.50"),
            stock=4,
        )

    def test_checkout_page_lists_items_and_stock(self):
        response = self.client.get(reverse("myapp:checkout"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Tea")
        self.assertContains(response, "4 in stock")

    def test_checkout_reduces_stock_and_saves_price_snapshot(self):
        response = self.client.post(
            reverse("myapp:checkout"),
            {f"quantity_{self.item.pk}": "2"},
            follow=True,
        )

        self.item.refresh_from_db()
        order = Order.objects.get(user=self.user)
        line = OrderItem.objects.get(order=order, item=self.item)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.item.stock, 2)
        self.assertEqual(line.quantity, 2)
        self.assertEqual(line.price_at_order, Decimal("3.50"))
        self.assertContains(response, "Your order was placed successfully.")

    def test_insufficient_stock_leaves_stock_and_orders_unchanged(self):
        unavailable_item = Item.objects.create(
            user_name=self.user,
            item_name="Coffee",
            item_desc="Ground coffee",
            item_price=Decimal("8.00"),
            stock=1,
        )

        response = self.client.post(
            reverse("myapp:checkout"),
            {
                f"quantity_{self.item.pk}": "2",
                f"quantity_{unavailable_item.pk}": "2",
            },
            follow=True,
        )

        self.item.refresh_from_db()
        unavailable_item.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.item.stock, 4)
        self.assertEqual(unavailable_item.stock, 1)
        self.assertFalse(Order.objects.filter(user=self.user).exists())
        self.assertContains(response, "Only 1 of Coffee left in stock.")


class ItemAccessAndInventoryTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="item-owner")
        self.other_user = User.objects.create_user(username="other-item-user")
        self.item = Item.objects.create(
            user_name=self.owner,
            item_name="Tea",
            item_desc="Black tea",
            item_price=Decimal("3.50"),
            stock=4,
        )
        self.api_client = APIClient()

    def test_index_item_links_to_detail_page(self):
        response = self.client.get(reverse("myapp:index"))

        detail_url = reverse("myapp:detail", kwargs={"id": self.item.pk})
        self.assertContains(response, f'href="{detail_url}"')

    def test_anonymous_item_api_write_is_denied(self):
        response = self.api_client.post(
            reverse("myapp:item-list"),
            {
                "item_name": "Coffee",
                "item_desc": "Ground coffee",
                "item_price": "4.00",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(Item.objects.count(), 1)

    def test_owner_can_restock_through_item_api(self):
        self.item.stock = 0
        self.item.save(update_fields=["stock"])
        self.assertFalse(Item.objects.filter(pk=self.item.pk).exists())
        self.api_client.force_authenticate(user=self.owner)

        response = self.api_client.patch(
            reverse("myapp:item-detail", kwargs={"pk": self.item.pk}),
            {"stock": 9, "is_deleted": True},
            format="json",
        )

        self.item.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.item.stock, 9)
        self.assertFalse(self.item.is_deleted)

    def test_owner_can_find_and_restock_hidden_item_in_my_items(self):
        self.item.stock = 0
        self.item.save(update_fields=["stock"])
        self.client.force_login(self.owner)

        list_response = self.client.get(reverse("myapp:my_items"))
        update_response = self.client.post(
            reverse("myapp:update_item", kwargs={"pk": self.item.pk}),
            {
                "item_name": "Tea",
                "item_desc": "Black tea",
                "category": "",
                "item_price": "3.50",
                "stock": "9",
                "is_available": "on",
            },
            follow=True,
        )

        self.item.refresh_from_db()
        self.assertContains(list_response, "Tea")
        self.assertContains(list_response, "Stock: 0")
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(self.item.stock, 9)
        self.assertTrue(Item.objects.filter(pk=self.item.pk).exists())

    def test_unavailable_items_are_hidden_from_catalog_and_checkout(self):
        self.item.is_available = False
        self.item.save(update_fields=["is_available"])

        catalog_response = self.client.get(reverse("myapp:index"))
        self.client.force_login(self.owner)
        checkout_response = self.client.get(reverse("myapp:checkout"))

        self.assertNotContains(catalog_response, "Tea")
        self.assertNotContains(checkout_response, "Tea")

    def test_other_user_cannot_edit_item_and_anonymous_web_edits_redirect(self):
        self.api_client.force_authenticate(user=self.other_user)
        api_response = self.api_client.patch(
            reverse("myapp:item-detail", kwargs={"pk": self.item.pk}),
            {"stock": 9},
            format="json",
        )
        update_response = self.client.get(
            reverse("myapp:update_item", kwargs={"pk": self.item.pk})
        )
        delete_response = self.client.get(
            reverse("myapp:delete_item", kwargs={"pk": self.item.pk})
        )

        self.assertEqual(api_response.status_code, 403)
        self.assertEqual(update_response.status_code, 302)
        self.assertEqual(delete_response.status_code, 302)

    def test_index_category_filter_shows_only_matching_items(self):
        category = Category.objects.create(name="Drinks")
        self.item.category = category
        self.item.save(update_fields=["category"])
        other_category = Category.objects.create(name="Snacks")
        Item.objects.create(
            user_name=self.owner,
            item_name="Chips",
            item_desc="Potato chips",
            item_price=Decimal("2.00"),
            category=other_category,
        )

        response = self.client.get(
            reverse("myapp:index"),
            {"category": category.pk},
        )

        self.assertContains(response, "Tea")
        self.assertNotContains(response, "Chips")

    def test_index_uses_fallback_when_item_image_file_is_missing(self):
        self.item.item_image = "item_images/missing.png"
        self.item.save(update_fields=["item_image"])

        response = self.client.get(reverse("myapp:index"))

        self.assertContains(response, "No image")
        self.assertNotContains(response, "item_images/missing.png")

    def test_item_image_can_be_kept_replaced_and_removed(self):
        self.client.force_login(self.owner)
        update_url = reverse("myapp:update_item", kwargs={"pk": self.item.pk})

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.item.item_image.save("old.png", test_image("old.png"), save=True)
                old_image_name = self.item.item_image.name

                response = self.client.get(update_url)
                self.assertContains(response, "Current image")
                self.assertContains(response, "Choose new image")
                self.assertContains(response, 'accept="image/*"')
                self.assertContains(response, "Remove image")

                data = {
                    "item_name": "Tea",
                    "item_desc": "Black tea",
                    "category": "",
                    "item_price": "3.50",
                    "stock": "4",
                    "is_available": "on",
                }
                self.client.post(update_url, data)
                self.item.refresh_from_db()
                self.assertEqual(self.item.item_image.name, old_image_name)

                data["item_image"] = test_image("new.png")
                response = self.client.post(update_url, data, follow=True)
                self.item.refresh_from_db()
                self.assertTrue(self.item.item_image.name.endswith("new.png"))

                for url in [
                    reverse("myapp:index"),
                    reverse("myapp:detail", kwargs={"id": self.item.pk}),
                    reverse("myapp:my_items"),
                ]:
                    response = self.client.get(url)
                    self.assertContains(response, self.item.item_image.url)

                data.pop("item_image")
                data["item_image-clear"] = "on"
                self.client.post(update_url, data)
                self.item.refresh_from_db()
                self.assertFalse(self.item.item_image)

                for url in [
                    reverse("myapp:index"),
                    reverse("myapp:detail", kwargs={"id": self.item.pk}),
                    reverse("myapp:my_items"),
                ]:
                    response = self.client.get(url)
                    self.assertContains(response, "No image")

    def test_add_item_upload_appears_in_catalog_and_item_list(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("myapp:create_item"))

        self.assertContains(response, "Choose new image")
        self.assertContains(response, 'accept="image/*"')
        self.assertContains(response, 'enctype="multipart/form-data"')

        response = self.client.post(
            reverse("myapp:create_item"),
            {
                "item_name": "Soup",
                "item_desc": "Warm vegetable broth",
                "category": "",
                "item_price": "4.00",
                "stock": "3",
                "is_available": "on",
                "item_image": test_image("soup.png"),
            },
            follow=True,
        )
        item = Item.objects.get(item_name="Soup")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, item.item_image.url)
        self.assertContains(self.client.get(reverse("myapp:my_items")), item.item_image.url)

    def test_item_web_image_links_show_no_image_fallback(self):
        Item.objects.filter(pk=self.item.pk).update(
            item_image="http://example.com/item.png"
        )
        self.client.force_login(self.owner)

        for url in [
            reverse("myapp:index"),
            reverse("myapp:detail", kwargs={"id": self.item.pk}),
            reverse("myapp:my_items"),
        ]:
            response = self.client.get(url)
            self.assertContains(response, "No image")
            self.assertNotContains(response, "http://example.com/item.png")


class OrderStatusTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="status-buyer")
        self.order = Order.objects.create(user=self.user)

    def test_order_can_follow_delivery_lifecycle(self):
        self.assertEqual(self.order.status, Order.Status.PLACED)

        self.order.change_status(Order.Status.PREPARING)
        self.order.change_status(Order.Status.OUT_FOR_DELIVERY)
        self.order.change_status(Order.Status.DELIVERED)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DELIVERED)

    def test_invalid_transition_raises_value_error_without_changing_status(self):
        with self.assertRaises(ValueError):
            self.order.change_status(Order.Status.DELIVERED)

        with self.assertRaises(ValueError):
            self.order.change_status("NOT_A_STATUS")

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PLACED)

    def test_cancelled_order_is_terminal(self):
        self.order.change_status(Order.Status.CANCELLED)

        with self.assertRaises(ValueError):
            self.order.change_status(Order.Status.PREPARING)

    def test_cancellation_restores_stock_only_once(self):
        item = Item.objects.create(
            user_name=self.user,
            item_name="Tea",
            item_desc="Black tea",
            item_price=Decimal("3.50"),
            stock=2,
        )
        OrderItem.objects.create(
            order=self.order,
            item=item,
            quantity=3,
            price_at_order=item.item_price,
        )

        self.order.change_status(Order.Status.CANCELLED)
        item.refresh_from_db()
        self.assertEqual(item.stock, 5)

        with self.assertRaises(ValueError):
            self.order.change_status(Order.Status.CANCELLED)

        item.refresh_from_db()
        self.assertEqual(item.stock, 5)


class OrderAdminWorkflowTests(TestCase):
    def test_staff_without_change_permission_cannot_run_status_actions(self):
        read_only_staff = User.objects.create_user(
            username="read-only-staff",
            is_staff=True,
        )
        order_content_type = ContentType.objects.get_for_model(Order)
        read_only_staff.user_permissions.add(
            Permission.objects.get(
                content_type=order_content_type,
                codename="view_order",
            )
        )
        request = RequestFactory().get("/admin/myapp/order/")
        request.user = read_only_staff
        order_admin = OrderAdmin(Order, AdminSite())

        self.assertNotIn("cancel_orders", order_admin.get_actions(request))

    def test_staff_can_cancel_order_and_restore_inventory(self):
        staff = User.objects.create_user(username="order-staff", is_staff=True)
        order_content_type = ContentType.objects.get_for_model(Order)
        staff.user_permissions.add(
            *Permission.objects.filter(
                content_type=order_content_type,
                codename__in=["view_order", "change_order"],
            )
        )
        item = Item.objects.create(
            user_name=staff,
            item_name="Tea",
            item_desc="Black tea",
            item_price=Decimal("3.50"),
            stock=2,
        )
        order = Order.objects.create(user=staff)
        OrderItem.objects.create(
            order=order,
            item=item,
            quantity=3,
            price_at_order=item.item_price,
        )
        self.client.force_login(staff)

        response = self.client.post(
            reverse("admin:myapp_order_changelist"),
            {
                "action": "cancel_orders",
                "_selected_action": [str(order.pk)],
                "index": "0",
            },
            follow=True,
        )

        order.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(item.stock, 5)


class OrderHistoryAndEstimateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="history-buyer")
        self.client.force_login(self.user)

    def test_root_url_shows_catalog_and_profile_link_resolves(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="/"')
        self.assertContains(response, 'href="/users/profile/"')

    def test_order_history_shows_order_total(self):
        order = Order.objects.create(user=self.user)
        item = Item.objects.create(
            user_name=self.user,
            item_name="Tea",
            item_desc="Black tea",
            item_price=Decimal("3.50"),
        )
        OrderItem.objects.create(
            order=order,
            item=item,
            quantity=2,
            price_at_order=Decimal("3.50"),
        )

        response = self.client.get(reverse("myapp:order_history"))

        self.assertContains(response, "Total: $7.00")

    def test_order_history_only_shows_current_users_orders(self):
        other_user = User.objects.create_user(username="another-buyer")
        own_order = Order.objects.create(user=self.user)
        other_order = Order.objects.create(user=other_user)
        own_item = Item.objects.create(
            user_name=self.user,
            item_name="My tea",
            item_desc="Tea",
            item_price=Decimal("3.00"),
        )
        other_item = Item.objects.create(
            user_name=other_user,
            item_name="Other coffee",
            item_desc="Coffee",
            item_price=Decimal("4.00"),
        )
        OrderItem.objects.create(
            order=own_order,
            item=own_item,
            quantity=1,
            price_at_order=own_item.item_price,
        )
        OrderItem.objects.create(
            order=other_order,
            item=other_item,
            quantity=1,
            price_at_order=other_item.item_price,
        )

        response = self.client.get(reverse("myapp:order_history"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My tea")
        self.assertNotContains(response, "Other coffee")

    def test_index_estimate_changes_after_five_preparing_orders(self):
        for _ in range(5):
            Order.objects.create(
                user=self.user,
                status=Order.Status.PREPARING,
            )

        response = self.client.get(reverse("myapp:index"))
        self.assertContains(response, "Estimated preparation time: 30 min")

        Order.objects.create(user=self.user, status=Order.Status.PREPARING)
        response = self.client.get(reverse("myapp:index"))
        self.assertContains(
            response,
            "Estimated preparation time: 45 min (kitchen busy)",
        )


class OrderAPIAccessTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(username="api-customer")
        self.other_customer = User.objects.create_user(username="other-customer")
        self.staff = User.objects.create_user(username="api-staff", is_staff=True)
        self.customer_order = Order.objects.create(user=self.customer)
        self.other_order = Order.objects.create(user=self.other_customer)
        self.url = reverse("myapp:order-list")
        self.client = APIClient()

    def test_customer_lists_only_their_orders(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        order_ids = {order["id"] for order in response.data["results"]}
        self.assertEqual(order_ids, {self.customer_order.pk})

    def test_anonymous_user_cannot_list_orders(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 401)

    def test_customer_cannot_retrieve_another_customers_order(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(
            reverse("myapp:order-detail", kwargs={"pk": self.other_order.pk})
        )

        self.assertEqual(response.status_code, 404)

    def test_staff_can_list_all_orders(self):
        self.client.force_authenticate(user=self.staff)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        order_ids = {order["id"] for order in response.data["results"]}
        self.assertEqual(order_ids, {self.customer_order.pk, self.other_order.pk})

    def test_order_api_rejects_mutations(self):
        self.client.force_authenticate(user=self.customer)

        create_response = self.client.post(self.url, {}, format="json")
        delete_response = self.client.delete(
            reverse("myapp:order-detail", kwargs={"pk": self.customer_order.pk})
        )

        self.assertEqual(create_response.status_code, 405)
        self.assertEqual(delete_response.status_code, 405)
