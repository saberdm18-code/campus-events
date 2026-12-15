"""Tests for account authentication."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User


class AuthenticationTests(TestCase):
    def test_signup_creates_a_student_and_logs_in(self):
        response = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "newstudent",
                "email": "student@example.com",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
        )

        self.assertRedirects(response, reverse("home"))
        user = User.objects.get(username="newstudent")
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertEqual(user.email, "student@example.com")

        home = self.client.get(reverse("home"))
        self.assertTrue(home.wsgi_request.user.is_authenticated)

    def test_signup_ignores_a_submitted_role(self):
        self.client.post(
            reverse("accounts:signup"),
            {
                "username": "rolecheck",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
                "role": User.Role.ADMIN,
            },
        )

        user = User.objects.get(username="rolecheck")
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_signup_rejects_duplicate_email(self):
        User.objects.create_user(
            username="first",
            email="taken@example.com",
            password="StrongPass123!",
        )

        response = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "second",
                "email": "taken@example.com",
                "password1": "AnotherPass123!",
                "password2": "AnotherPass123!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="second").exists())

    def test_signup_rejects_duplicate_username(self):
        User.objects.create_user(username="existing", password="StrongPass123!")

        response = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "existing",
                "password1": "AnotherPass123!",
                "password2": "AnotherPass123!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_login_with_valid_credentials_redirects_home(self):
        User.objects.create_user(username="student", password="StrongPass123!")

        response = self.client.post(
            reverse("accounts:login"),
            {"username": "student", "password": "StrongPass123!"},
        )

        self.assertRedirects(response, reverse("home"))

    def test_login_with_invalid_credentials_stays_on_page(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "missing", "password": "wrong"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_logout_ends_the_session(self):
        User.objects.create_user(username="student", password="StrongPass123!")
        self.client.login(username="student", password="StrongPass123!")

        response = self.client.post(reverse("accounts:logout"))

        self.assertRedirects(response, reverse("home"))
        home = self.client.get(reverse("home"))
        self.assertFalse(home.wsgi_request.user.is_authenticated)

    def test_admin_link_visible_only_to_staff(self):
        User.objects.create_user(
            username="adminuser",
            password="StrongPass123!",
            role=User.Role.ADMIN,
        )
        User.objects.create_user(
            username="studentuser",
            password="StrongPass123!",
        )

        self.client.login(username="adminuser", password="StrongPass123!")
        admin_response = self.client.get(reverse("home"))
        self.assertContains(admin_response, "/admin/")

        self.client.logout()
        self.client.login(username="studentuser", password="StrongPass123!")
        student_response = self.client.get(reverse("home"))
        self.assertNotContains(student_response, "/admin/")

        self.client.logout()
        anonymous_response = self.client.get(reverse("home"))
        self.assertNotContains(anonymous_response, "/admin/")