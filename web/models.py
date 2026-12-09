from django.db import models
from django.conf import settings

class Client(models.Model):
    name = models.CharField(max_length=160)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True)
    configuration = models.JSONField(default=dict, blank=True)
    def __str__(self):
        return self.name

