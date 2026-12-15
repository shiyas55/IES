"""Create initial administrator user from environment variables or interactive prompt."""

import getpass
import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from attendance.models import AttendancePolicy, UserProfile, WhatsAppConfig


class Command(BaseCommand):
    help = "Initialize solo policy/config rows and create the first admin account if none exists."

    def handle(self, *args, **options):
        AttendancePolicy.get_solo()
        WhatsAppConfig.get_solo()

        if User.objects.filter(is_superuser=True).exists():
            self.stdout.write(self.style.SUCCESS("Administrator account already exists."))
            return

        username = os.getenv("ADMIN_USERNAME", "admin").strip() or "admin"
        email = os.getenv("ADMIN_EMAIL", "admin@irshadschool.local").strip()
        password = os.getenv("ADMIN_INITIAL_PASSWORD", "").strip()

        if not password:
            password = getpass.getpass(f"Enter initial password for '{username}' (min 8 chars): ")
        if len(password) < 8:
            self.stderr.write(self.style.ERROR("Password must be at least 8 characters."))
            return

        user = User.objects.create_superuser(username=username, email=email, password=password)
        UserProfile.objects.get_or_create(user=user, defaults={"role": UserProfile.ROLE_ADMIN})
        self.stdout.write(self.style.SUCCESS(f"Created administrator '{username}'."))
