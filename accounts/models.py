"""User model with three roles: student, organizer, admin."""

from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models

ROLE_VALUES = ["student", "organizer", "admin"]


class UserQuerySet(models.QuerySet):
    """Stop a plain update() on the role, because it skips the flag sync.

    Known limit: raw SQL and `bulk_update()` still bypass this guard.
    """

    def update(self, **kwargs):
        if "role" in kwargs:
            raise ValueError(
                "Change the role with set_role() or "
                "save(update_fields=['role']), so the admin flags stay in sync."
            )
        return super().update(**kwargs)


class UserManager(DjangoUserManager.from_queryset(UserQuerySet)):
    """Create superusers with the admin role so the panel stays reachable."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", User.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "دانشجو"
        ORGANIZER = "organizer", "برگزارکننده"
        ADMIN = "admin", "مدیر"

    email = models.EmailField("ایمیل", blank=True, null=True, unique=True)
    role = models.CharField(
        "نقش",
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        help_text="نقش مدیر به‌طور خودکار دسترسی پنل مدیریت می‌دهد.",
    )

    objects = UserManager()

    class Meta:
        verbose_name = "کاربر"
        verbose_name_plural = "کاربران"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=ROLE_VALUES),
                name="user_role_valid",
            ),
        ]

    def save(self, *args, **kwargs):
        """Keep staff and superuser flags in sync with the admin role.

        An empty email is stored as NULL, so many users can leave it empty
        while a real address stays unique. When only the role is written,
        the two flag columns are written with it.
        """
        if not self.email:
            self.email = None
        self._sync_admin_flags()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "role" in set(update_fields):
            kwargs["update_fields"] = set(update_fields) | {
                "is_staff",
                "is_superuser",
            }
        super().save(*args, **kwargs)

    def _sync_admin_flags(self) -> None:
        """Set the panel access flags from the role."""
        is_admin = self.role == self.Role.ADMIN
        self.is_staff = is_admin
        self.is_superuser = is_admin

    def set_role(self, role: str) -> None:
        """Change the role and save the flags that must follow it."""
        self.role = role
        self.save(update_fields=["role"])

    @property
    def is_student(self) -> bool:
        return self.role == self.Role.STUDENT

    @property
    def is_organizer(self) -> bool:
        return self.role == self.Role.ORGANIZER

    def __str__(self) -> str:
        return self.get_full_name() or self.username
