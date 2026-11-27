import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Создать суперпользователя (DJANGO_ADMIN_USER / DJANGO_ADMIN_PASSWORD), если его ещё нет"

    def handle(self, *args, **opts):
        username = os.environ.get("DJANGO_ADMIN_USER", "admin")
        password = os.environ.get("DJANGO_ADMIN_PASSWORD", "Admin2026!")
        User = get_user_model()
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"superuser {username} exists")
            return
        User.objects.create_superuser(username=username, password=password, email="", full_name="Администратор портала")
        self.stdout.write(self.style.SUCCESS(f"superuser {username} created"))
