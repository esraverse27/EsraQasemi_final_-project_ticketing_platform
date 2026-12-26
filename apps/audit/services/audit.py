"""Audit logging service."""
from django.contrib.contenttypes.models import ContentType

from ..models import AuditLog


def log_action(*, actor=None, action, obj, ip_address=None, changes=None):
    """Create an append-only audit record for an object."""
    content_type = ContentType.objects.get_for_model(obj.__class__)
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        content_type=content_type,
        object_id=str(obj.pk),
        ip_address=ip_address,
        changes=changes,
    )
