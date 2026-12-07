from django.db import models
from django.utils.text import slugify

from apps.core.models import TimeStampedUUIDModel


class Tenant(TimeStampedUUIDModel):
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True)
    allow_negative_stock = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or "company"
            slug = base_slug
            counter = 1
            while Tenant.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base_slug}-{counter}"
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name
