from io import BytesIO
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .forms import ProfileForm
from .models import Profile


def test_image(name):
    image = Image.new("RGB", (2, 2), color="green")
    image_file = BytesIO()
    image.save(image_file, format="PNG")
    return SimpleUploadedFile(name, image_file.getvalue(), content_type="image/png")


class ProfilePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="profile-user",
            password="test-pass",
        )
        self.profile = Profile.objects.create(user=self.user)
        self.client.force_login(self.user)

    def test_missing_default_image_uses_fallback(self):
        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No profile image")
        self.assertNotContains(response, "profile_pics/profile_pics.png")

    def test_logged_in_user_visiting_login_is_redirected_home(self):
        response = self.client.get(reverse("login"))

        self.assertRedirects(response, reverse("home"))

    def test_profile_form_updates_location(self):
        response = self.client.post(
            reverse("profile"),
            {"location": "Toronto"},
            follow=True,
        )

        self.profile.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.profile.location, "Toronto")

    def test_profile_image_can_be_kept_replaced_and_removed(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.profile.image.save("old.png", test_image("old.png"), save=True)
                old_image_name = self.profile.image.name

                response = self.client.get(reverse("profile"))
                self.assertContains(response, "Current image")
                self.assertContains(response, "Choose new image")
                self.assertContains(response, 'accept="image/*"')
                self.assertContains(response, "Remove image")

                self.client.post(
                    reverse("profile"),
                    {"location": "Toronto"},
                )
                self.profile.refresh_from_db()
                self.assertEqual(self.profile.image.name, old_image_name)

                response = self.client.post(
                    reverse("profile"),
                    {
                        "location": "Toronto",
                        "image": test_image("new.png"),
                    },
                    follow=True,
                )
                self.profile.refresh_from_db()
                self.assertTrue(self.profile.image.name.endswith("new.png"))
                self.assertContains(response, self.profile.image.url)

                clear_form = ProfileForm(
                    data={"location": "Toronto", "image-clear": "on"},
                    instance=self.profile,
                )
                self.assertTrue(clear_form.is_valid(), clear_form.errors)
                self.assertIs(clear_form.cleaned_data["image"], False)

                response = self.client.post(
                    reverse("profile"),
                    {"location": "Toronto", "image-clear": "on"},
                    follow=True,
                )
                self.profile.refresh_from_db()
                self.assertFalse(self.profile.image)
                self.assertContains(response, "No profile image")

    def test_profile_treats_web_image_links_as_missing(self):
        Profile.objects.filter(pk=self.profile.pk).update(
            image="http://example.com/profile.png"
        )

        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "profile-user")
        self.assertNotContains(response, "http://example.com/profile.png")

    def test_missing_profile_is_created_when_profile_page_is_loaded(self):
        self.profile.delete()

        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(Profile.objects.filter(user=self.user).exists())
