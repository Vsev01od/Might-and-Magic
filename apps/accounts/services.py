from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.heroes.models import Hero
from apps.heroes.services import rank_for_xp

from .models import User


def register_hero(*, email: str, password: str, hero_name: str) -> User:
    email = User.objects.normalize_email(email)
    name = hero_name.strip()
    try:
        User._meta.get_field("email").clean(email, None)
    except ValidationError as error:
        raise ValidationError({"email": error}) from error
    try:
        Hero._meta.get_field("name").clean(name, None)
    except ValidationError as error:
        raise ValidationError({"hero_name": error}) from error
    try:
        validate_password(password, user=User(email=email))
    except ValidationError as error:
        raise ValidationError({"password": error}) from error

    with transaction.atomic():
        try:
            with transaction.atomic():
                user = User.objects.create_user(email=email, password=password)
        except IntegrityError as error:
            if User.objects.filter(email=email).exists():
                raise ValidationError({"email": "Эта почта уже зарегистрирована."}) from error
            raise
        Hero.objects.create(user=user, name=name, rank=rank_for_xp(Decimal(0)))
    return user
