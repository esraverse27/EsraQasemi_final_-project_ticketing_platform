"""Reusable abstract model building blocks."""
import uuid

from django.db import models


class UUIDModel(models.Model):
    """Abstract model with an immutable UUID primary key."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    """Abstract model tracking creation and modification timestamps."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TimeStampedUUIDModel(UUIDModel, TimeStampedModel):
    """Abstract UUID model with timestamps."""

    class Meta:
        abstract = True
