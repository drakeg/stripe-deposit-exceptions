from django.db import models
from django.conf import settings

class Client(models.Model):
    name = models.CharField(max_length=160)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True)
    configuration = models.JSONField(default=dict, blank=True)
    def __str__(self):
        return self.name


class OwnerSetup(models.Model):
    """Permanent record of initial owner creation, even if that user is later removed."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
