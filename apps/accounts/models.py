from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models


class UserManager(BaseUserManager):
    @classmethod
    def normalize_email(cls, email):
        return super().normalize_email(email).lower()

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Укажите электронную почту.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Суперпользователю нужны права администратора.")
        return self.create_user(email, password, **extra_fields)

    def get_by_natural_key(self, username):
        return super().get_by_natural_key(self.normalize_email(username))

    async def aget_by_natural_key(self, username):
        return await super().aget_by_natural_key(self.normalize_email(username))


class User(AbstractUser):
    username = None
    email = models.EmailField("Электронная почта", unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()
