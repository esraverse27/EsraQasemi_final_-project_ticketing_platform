"""Create realistic Persian demo data for the ticketing platform.

The command is idempotent: rerunning it reuses existing records and only fills
missing pieces (tickets/notifications are issued only when the paid order has no
tickets yet).
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from django.conf import settings
import hashlib
import hmac
import json

from apps.events.models import (
    Event,
    EventCategory,
    EventSession,
    EventVisibility,
    SessionStatus,
)
from apps.events.services.events import (
    approve_event,
    create_event,
    create_session,
    publish_event,
    set_session_on_sale,
    submit_event,
)
from apps.notifications.models import Notification, NotificationChannel, NotificationType
from apps.notifications.services.notifications import notify_user
from apps.orders.services.orders import create_order_from_reservation
from apps.organizations.models import Organization, OrganizationMembership, OrganizationMembershipRole
from apps.organizations.services.organizations import create_organization
from apps.payments.models import Refund
from apps.payments.services.payments import initiate_payment, handle_payment_webhook
from apps.payments.services.refunds import request_refund
from apps.ticketing.models import SessionSeatAllocation, Ticket, TicketReservation
from apps.ticketing.services.tickets import check_in_ticket
from apps.ticketing.services.ticketing import assign_seats_to_ticket_type, create_reservation, create_ticket_type
from apps.venues.models import Hall, Seat, SeatingPlan, Venue
from apps.venues.services.venues import add_seats, create_hall, create_seating_plan, create_venue

User = get_user_model()

PASSWORD = "DemoPass!123"


class Command(BaseCommand):
    help = "Create demo users, organizations, venues, events, orders, tickets, and notifications."

    @transaction.atomic
    def handle(self, *args, **options):
        # Demo seeding should work on a laptop without a running Redis broker.
        from config.celery import app as celery_app

        previous_eager = celery_app.conf.task_always_eager
        celery_app.conf.task_always_eager = True
        try:
            self._seed()
        finally:
            celery_app.conf.task_always_eager = previous_eager

    def _seed(self):
        call_command("seed_roles")
        now = timezone.now()

        users = self._users()
        org = self._organization(users)
        venue, hall, plan, seats = self._venue(users["owner"], org)
        categories = self._categories()
        events = self._events(users, org, categories, hall, plan, now)
        self._reservations_and_orders(users, events, seats)
        self._notifications(users["customer"], events["published"])
        self._pending_org(users)

        self.stdout.write(self.style.SUCCESS("Demo data is ready."))
        self.stdout.write(f"  admin:    admin@example.com / {PASSWORD}")
        self.stdout.write(f"  owner:    owner@example.com / {PASSWORD}")
        self.stdout.write(f"  boxoffice:boxoffice@example.com / {PASSWORD}")
        self.stdout.write(f"  customer: customer@example.com / {PASSWORD}")

    def _ensure_user(self, *, email, first_name, last_name, phone_number, is_staff=False):
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "first_name": first_name,
                "last_name": last_name,
                "phone_number": phone_number,
                "is_active": True,
                "is_staff": is_staff,
            },
        )
        changed = False
        for field, value in {
            "first_name": first_name,
            "last_name": last_name,
            "phone_number": phone_number,
            "is_active": True,
            "is_staff": is_staff,
        }.items():
            if getattr(user, field) != value:
                setattr(user, field, value)
                changed = True
        if created or not user.has_usable_password() or not user.check_password(PASSWORD):
            user.set_password(PASSWORD)
            changed = True
        if changed:
            user.save()
        return user

    def _users(self):
        admin = self._ensure_user(
            email="admin@example.com",
            first_name="مدیر",
            last_name="پلتفرم",
            phone_number="09120000001",
            is_staff=False,
        )
        # Platform admin role (not is_staff escalation).
        from django.contrib.auth.models import Group
        from apps.accounts.roles import Role

        admin.groups.add(Group.objects.get(name=Role.ADMIN))

        owner = self._ensure_user(
            email="owner@example.com",
            first_name="سارا",
            last_name="مدیری",
            phone_number="09120000002",
        )
        boxoffice = self._ensure_user(
            email="boxoffice@example.com",
            first_name="علی",
            last_name="ورودی",
            phone_number="09120000003",
        )
        customer = self._ensure_user(
            email="customer@example.com",
            first_name="مینا",
            last_name="خریدار",
            phone_number="09120000004",
        )
        other = self._ensure_user(
            email="other@example.com",
            first_name="حامد",
            last_name="کاربر",
            phone_number="09120000005",
        )
        return {"admin": admin, "owner": owner, "boxoffice": boxoffice, "customer": customer, "other": other}

    def _organization(self, users):
        org = Organization.objects.filter(name="گروه هنری تهران").first()
        if not org:
            org = create_organization(
                actor=users["owner"],
                name="گروه هنری تهران",
                email="info@tehran-art.example",
                phone_number="02188000000",
                description="برگزارکننده نمایش و کنسرت‌های نمایشی در تهران.",
                website="https://tehran-art.example",
            )
        # Approve/activate for demo.
        if org.status != "ACTIVE":
            org.status = "ACTIVE"
            org.save(update_fields=["status", "updated_at"])

        for user, role in (
            (users["owner"], OrganizationMembershipRole.OWNER),
            (users["boxoffice"], OrganizationMembershipRole.BOX_OFFICE),
        ):
            if not OrganizationMembership.objects.filter(organization=org, user=user).exists():
                OrganizationMembership.objects.create(organization=org, user=user, role=role)
        return org

    def _venue(self, owner, org):
        venue = Venue.objects.filter(name="تالار شهر", owner_organization=org).first()
        if not venue:
            venue = create_venue(
                actor=owner,
                owner_organization=org,
                name="تالار شهر",
                address="خیابان ولیعصر، پلاک ۱۲۳",
                city="تهران",
                country="ایران",
                capacity=300,
                description="سالن اصلی برای تئاتر و موسیقی.",
            )
        hall = Hall.objects.filter(venue=venue, name="سالن اصلی").first()
        if not hall:
            hall = create_hall(actor=owner, venue=venue, name="سالن اصلی", capacity=120)
        plan = SeatingPlan.objects.filter(hall=hall, name="چیدمان استاندارد").first()
        if not plan:
            plan = create_seating_plan(actor=owner, hall=hall, name="چیدمان استاندارد")
        if not Seat.objects.filter(seating_plan=plan).exists():
            rows = []
            for section in ("A", "B"):
                for row in ("1", "2", "3"):
                    for num in ("1", "2", "3", "4", "5"):
                        rows.append(
                            {
                                "section": section,
                                "row": row,
                                "seat_number": num,
                                "seat_type": "STANDARD" if section == "A" else "VIP",
                            }
                        )
            add_seats(actor=owner, seating_plan=plan, seats_data=rows)
        seats = list(Seat.objects.filter(seating_plan=plan).order_by("section", "row", "seat_number"))
        return venue, hall, plan, seats

    def _categories(self):
        names = ["تئاتر", "کنسرت", "کمدی"]
        out = {}
        for name in names:
            slug = slugify(name, allow_unicode=True) or "cat"
            cat, _ = EventCategory.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "description": f"دسته {name}", "is_active": True},
            )
            if cat.name != name:
                cat.name = name
                cat.save(update_fields=["name"])
            out[name] = cat
        return out

    def _events(self, users, org, categories, hall, plan, now):
        owner = users["owner"]
        admin = users["admin"]

        published = Event.objects.filter(slug="night-of-stars-concert").first()
        if not published:
            published = create_event(
                actor=owner,
                organization=org,
                category=categories["کنسرت"],
                title="کنسرت شب ستاره‌ها",
                description="اجرای زنده موسیقی پاپ با گروه مهمان.",
                visibility=EventVisibility.PUBLIC,
            )
            published.slug = "night-of-stars-concert"
            published.save(update_fields=["slug"])
        if published.status == "DRAFT":
            submit_event(actor=owner, event=published)
        if published.status == "PENDING_REVIEW":
            approve_event(actor=admin, event=published)
        if published.status == "APPROVED":
            publish_event(actor=owner, event=published)

        draft = Event.objects.filter(slug="city-comedy-show").first()
        if not draft:
            draft = create_event(
                actor=owner,
                organization=org,
                category=categories["کمدی"],
                title="شو کمدی شهر",
                description="یک اجرای طنز درباره زندگی شهری.",
                visibility=EventVisibility.PUBLIC,
            )
            draft.slug = "city-comedy-show"
            draft.save(update_fields=["slug"])

        # Event awaiting platform moderation (for the approve/reject demo).
        pending = Event.objects.filter(slug="autumn-theatre-night").first()
        if not pending:
            pending = create_event(
                actor=owner,
                organization=org,
                category=categories["تئاتر"],
                title="شب تئاتر پاییز",
                description="نمایشی کوتاه درباره امید و دوستی.",
                visibility=EventVisibility.PUBLIC,
            )
            pending.slug = "autumn-theatre-night"
            pending.save(update_fields=["slug"])
        if pending.status == "DRAFT":
            submit_event(actor=owner, event=pending)

        # Sessions for published event.
        session1 = EventSession.objects.filter(event=published, starts_at__date=(now + timedelta(days=7)).date()).first()
        if not session1:
            session1 = create_session(
                actor=owner,
                event=published,
                hall=hall,
                seating_plan=plan,
                starts_at=now.replace(hour=16, minute=0, second=0, microsecond=0) + timedelta(days=7),
                ends_at=now.replace(hour=18, minute=0, second=0, microsecond=0) + timedelta(days=7),
                sales_start_at=now - timedelta(days=1),
                sales_end_at=now.replace(hour=15, minute=0, second=0, microsecond=0) + timedelta(days=7),
            )
        if session1.status == SessionStatus.SCHEDULED:
            set_session_on_sale(actor=owner, session=session1)

        session2 = EventSession.objects.filter(event=published, starts_at__date=(now + timedelta(days=14)).date()).first()
        if not session2:
            session2 = create_session(
                actor=owner,
                event=published,
                hall=hall,
                seating_plan=plan,
                starts_at=now.replace(hour=16, minute=0, second=0, microsecond=0) + timedelta(days=14),
                ends_at=now.replace(hour=18, minute=0, second=0, microsecond=0) + timedelta(days=14),
                sales_start_at=now - timedelta(days=1),
                sales_end_at=now.replace(hour=15, minute=0, second=0, microsecond=0) + timedelta(days=14),
            )
        if session2.status == SessionStatus.SCHEDULED:
            set_session_on_sale(actor=owner, session=session2)

        # Ticket types
        standard = session1.ticket_types.filter(name="عادی").first()
        if not standard:
            standard = create_ticket_type(
                actor=owner,
                session=session1,
                name="عادی",
                description="صندلی ردیف معمولی",
                price=Decimal("250000.00"),
                currency="IRR",
                capacity=30,
            )
        vip = session1.ticket_types.filter(name="ویژه").first()
        if not vip:
            vip = create_ticket_type(
                actor=owner,
                session=session1,
                name="ویژه",
                description="ردیف جلو با پذیرایی",
                price=Decimal("450000.00"),
                currency="IRR",
                capacity=10,
            )
        # Assign some seats to VIP type.
        vip_seats = list(Seat.objects.filter(seating_plan=plan, section="B", row="1").values_list("id", flat=True))
        if vip_seats:
            try:
                assign_seats_to_ticket_type(actor=owner, ticket_type=vip, seat_ids=vip_seats)
            except Exception:
                pass

        return {"published": published, "draft": draft, "session1": session1, "session2": session2, "standard": standard, "vip": vip}

    def _reservations_and_orders(self, users, events, seats):
        customer = users["customer"]
        boxoffice = users["boxoffice"]
        session = events["session1"]
        standard = events["standard"]
        vip = events["vip"]

        # Active reservation (held) for the UI (GA ticket, no seat selection).
        active_exists = TicketReservation.objects.filter(
            user=customer, session=session, status="ACTIVE"
        ).exists()
        if not active_exists:
            create_reservation(
                actor=customer,
                session=session,
                items=[{"ticket_type_id": str(standard.id), "quantity": 1}],
            )

        def pay_new_reservation(items):
            """Create a reservation, order, payment and verified paid webhook."""
            reservation = create_reservation(actor=customer, session=session, items=items)
            order = create_order_from_reservation(actor=customer, reservation=reservation)
            payment = initiate_payment(actor=customer, order=order)
            payload = {
                "event_id": f"demo-{payment.id}",
                "type": "payment.succeeded",
                "status": "SUCCESS",
                "payment_id": str(payment.id),
                "amount": str(payment.amount),
                "currency": payment.currency,
            }
            raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            sig = hmac.new(
                settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"), raw, hashlib.sha256
            ).hexdigest()
            handle_payment_webhook(
                provider_code=payment.provider,
                raw_body=raw,
                signature=sig,
                secret=settings.PAYMENT_WEBHOOK_SECRET,
            )
            return order, payment

        # Paid order with issued tickets (idempotent: only if no tickets exist yet).
        from apps.orders.models import Order

        paid_order = Order.objects.filter(
            user=customer, reservation__session=session, status="PAID"
        ).first()
        payment = None
        if not (paid_order and Ticket.objects.filter(order_item__order=paid_order).exists()):
            vip_seat = Seat.objects.filter(
                seating_plan=session.seating_plan, section="B", row="1", seat_number="1"
            ).first()
            taken = set(
                SessionSeatAllocation.objects.filter(
                    session=session, status__in=["HELD", "SOLD"]
                ).values_list("seat_id", flat=True)
            )
            items = [{"ticket_type_id": str(standard.id), "quantity": 1}]
            if vip_seat and vip_seat.id not in taken:
                items.append(
                    {"ticket_type_id": str(vip.id), "quantity": 1, "seat_id": str(vip_seat.id)}
                )
            paid_order, payment = pay_new_reservation(items)
        else:
            payment = paid_order.payments.first()

        # Demonstrate a single-use gate check-in while leaving a VALID ticket for the UI.
        customer_tickets = Ticket.objects.filter(
            session=session, order_item__order__user=customer
        )
        valid_ticket = customer_tickets.filter(status="VALID").first()
        if valid_ticket and not customer_tickets.filter(status="USED").exists():
            check_in_ticket(
                qr_token=valid_ticket.qr_token,
                actor=boxoffice,
                ip_address="127.0.0.1",
            )

        # Keep at least one VALID ticket so the UI can demo gate check-in.
        if not customer_tickets.filter(status="VALID").exists():
            pay_new_reservation([{"ticket_type_id": str(standard.id), "quantity": 1}])

        # Sample refund request (not approved, so issued tickets remain valid).
        if not Refund.objects.filter(payment__order__user=customer).exists():
            request_refund(
                actor=customer,
                payment=payment,
                amount=Decimal("10000.00"),
                reason="درخواست نمونه بازگشت جزئی وجه",
            )

    def _notifications(self, customer, published_event):
        if not Notification.objects.filter(user=customer).exists():
            notify_user(
                user=customer,
                notification_type=NotificationType.ORDER_CONFIRMATION,
                channel=NotificationChannel.IN_APP,
                title="خوش آمدید",
                message=f"رویداد «{published_event.title}» منتشر شده و آماده فروش است.",
            )

    def _pending_org(self, users):
        if Organization.objects.filter(name="سازمان تازه‌کار").exists():
            return
        pending = create_organization(
            actor=users["other"],
            name="سازمان تازه‌کار",
            email="new-org@example.com",
            phone_number="02177000000",
            description="سازمان در انتظار بررسی.",
        )
        pending.status = "PENDING"
        pending.save(update_fields=["status", "updated_at"])
