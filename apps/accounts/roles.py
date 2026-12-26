"""Business role names backed by Django groups."""
from django.db import models


class Role(models.TextChoices):
    SUPER_ADMIN = "SUPER_ADMIN", "ابرمدیر"
    ADMIN = "ADMIN", "مدیر پلتفرم"
    ORGANIZER = "ORGANIZER", "برگزارکننده"
    EVENT_MANAGER = "EVENT_MANAGER", "مدیر رویداد"
    BOX_OFFICE = "BOX_OFFICE", "باکس‌آفیس"
    CUSTOMER = "CUSTOMER", "مشتری"


PLATFORM_ADMIN_ROLES = (Role.SUPER_ADMIN, Role.ADMIN)
STAFF_ROLES = (
    Role.SUPER_ADMIN,
    Role.ADMIN,
    Role.ORGANIZER,
    Role.EVENT_MANAGER,
    Role.BOX_OFFICE,
)
