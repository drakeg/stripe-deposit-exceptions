from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.core.exceptions import ValidationError
import getpass
from web.models import OwnerSetup

class Command(BaseCommand):
    help = "Create the first administrator from a trusted operator terminal."
    def handle(self,*args,**kwargs):
        User=get_user_model()
        if OwnerSetup.objects.exists() or User.objects.exists():
            raise CommandError("Initial setup closed. Use existing administration or trusted recovery.")
        username=input("Owner username: ").strip()
        password=getpass.getpass("Password: ")
        if password != getpass.getpass("Confirm password: "):
            raise CommandError("Passwords do not match.")
        if not username:
            raise CommandError("Username required.")
        user=User(username=username)
        try:
            validate_password(password,user)
        except ValidationError:
            raise CommandError("Password does not meet security policy.") from None
        # Fixed primary key makes concurrent initial setup attempts collide.
        with transaction.atomic():
            if OwnerSetup.objects.exists() or User.objects.exists():
                raise CommandError("Initial setup closed.")
            OwnerSetup.objects.create(pk=1)
            user.is_staff=user.is_superuser=True
            user.set_password(password)
            user.save(force_insert=True)
        self.stdout.write("Initial owner created.")

