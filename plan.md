# Backend Development Plan
## Theatre & Concert Ticketing Platform
**Technology:** Python, Django, Django REST Framework, PostgreSQL

---

## 1. Project Overview

Build a REST API backend for an online ticketing platform where users can discover theatre performances and concerts, purchase tickets, and manage their bookings.

The platform must support:

- User registration, authentication, and authorization.
- Multiple user roles with different permissions.
- Organizer and organization management.
- Theatre and concert event management.
- Venue, hall, seating layout, and seat management.
- Multiple sessions (performances) for each event.
- Ticket types, prices, and inventory management.
- Temporary ticket reservations.
- Order and payment management.
- Digital ticket generation and validation.
- Event lifecycle and status management.
- Administrative management and audit logs.

### Architecture

Use a **Modular Monolith** architecture.

Each business domain should be implemented as an independent Django app with clear responsibilities.

Avoid microservices and unnecessary architectural complexity in the MVP.

---

## 2. Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3 |
| Backend Framework | Django |
| REST API | Django REST Framework |
| Database | PostgreSQL |
| Authentication | JWT (SimpleJWT) |
| API Documentation | drf-spectacular |
| Background Tasks | Celery |
| Message Broker | Redis |
| Image Storage | S3-compatible storage |
| Testing | pytest + pytest-django |
| Environment | django-environ |

Use environment variables for secrets and configuration.

---

## 3. Django Apps Structure

Create the following apps:

```text
config/
    settings/
    dev.py
    prod.py
    base.py
    urls.py
    celery.py

apps/
    accounts/
    organizations/
    venues/
    events/
    ticketing/
    orders/
    payments/
    notifications/
    audit/
```

### Responsibilities

| App | Responsibility |
|---|---|
| accounts | Users, authentication, roles and permissions |
| organizations | Organizers and organization memberships |
| venues | Venues, halls, seating plans and seats |
| events | Events, categories, sessions and event statuses |
| ticketing | Ticket types, inventory and reservations |
| orders | Shopping orders and order items |
| payments | Payment transactions and refunds |
| notifications | Email and SMS notifications |
| audit | Tracking important administrative actions |

Keep business logic out of serializers and views. Use service modules for operations involving multiple models or transactions.

---

# 4. Database Models

## 4.1 Accounts App

### User

Use a custom user model extending `AbstractUser`.

Fields:

- id: UUID (primary key)
- email: EmailField (unique)
- phone_number: CharField (nullable, unique when provided)
- first_name: CharField
- last_name: CharField
- is_active: BooleanField
- is_staff: BooleanField
- is_superuser: BooleanField
- date_joined: DateTimeField
- created_at: DateTimeField
- updated_at: DateTimeField

Requirements:

- Set `AUTH_USER_MODEL` before creating initial migrations.
- Use email as the primary login identifier if appropriate.
- Normalize email addresses.
- Never store passwords manually; use Django's authentication system.
- Keep Django superuser privileges separate from business roles.

### Role

Represent business roles using Django Groups and Permissions rather than hardcoding role names directly into the User model.

Initial roles:

1. SUPER_ADMIN
2. ADMIN
3. ORGANIZER
4. EVENT_MANAGER
5. BOX_OFFICE
6. CUSTOMER

Use Django's built-in `Group` and `Permission` models.

### UserProfile

Fields:

- id: UUID
- user: OneToOneField(User)
- avatar: ImageField (nullable)
- birth_date: DateField (nullable)
- national_id: CharField (nullable, only if legally necessary)
- created_at
- updated_at

Do not duplicate authentication-related fields here.

---

## 4.2 Organizations App

An organization represents a company or individual responsible for organizing events.

### Organization

Fields:

- id: UUID
- name: CharField
- slug: SlugField (unique)
- description: TextField (nullable)
- logo: ImageField (nullable)
- email: EmailField
- phone_number: CharField
- website: URLField (nullable)
- address: TextField (nullable)
- status: ChoiceField
- created_at
- updated_at

Organization statuses:

- PENDING
- ACTIVE
- SUSPENDED
- REJECTED

### OrganizationMembership

Connect users to organizations.

Fields:

- id: UUID
- organization: ForeignKey(Organization)
- user: ForeignKey(User)
- role: ForeignKey(Group) or an organization-specific role
- is_active: BooleanField
- joined_at: DateTimeField

Constraints:

- A user should not have duplicate memberships in the same organization.
- A user may belong to multiple organizations.
- Organization-level permissions must not automatically grant access to other organizations.

Suggested organization roles:

- OWNER
- MANAGER
- EVENT_EDITOR
- BOX_OFFICE

Use explicit permission checks for every organization-scoped operation.

---

## 4.3 Venues App

### Venue

Represents a physical location where events take place.

Fields:

- id: UUID
- name: CharField
- slug: SlugField
- description: TextField (nullable)
- address: TextField
- city: CharField
- country: CharField
- latitude: DecimalField (nullable)
- longitude: DecimalField (nullable)
- owner_organization: ForeignKey(Organization, nullable)
- capacity: PositiveIntegerField
- status: ChoiceField
- created_at
- updated_at

Venue statuses:

- ACTIVE
- INACTIVE
- UNDER_MAINTENANCE

### Hall

A venue may contain multiple halls.

Fields:

- id: UUID
- venue: ForeignKey(Venue)
- name: CharField
- capacity: PositiveIntegerField
- description: TextField (nullable)
- created_at
- updated_at

### SeatingPlan

Defines the seating configuration of a hall.

Fields:

- id: UUID
- hall: ForeignKey(Hall)
- name: CharField
- version: PositiveIntegerField
- layout_data: JSONField
- is_active: BooleanField
- created_at

The `layout_data` field may store frontend rendering information such as rows, sections, coordinates, and seat positions.

### Seat

Represents a physical seat.

Fields:

- id: UUID
- seating_plan: ForeignKey(SeatingPlan)
- section: CharField
- row: CharField
- seat_number: CharField
- seat_type: ChoiceField
- is_active: BooleanField

Seat types:

- STANDARD
- VIP
- ACCESSIBLE

Constraints:

- Unique combination of seating_plan, section, row, and seat_number.
- Inactive seats must not be available for new reservations.

Important: A published session should use a stable seating-plan version. Changes to a seating plan must not silently change existing ticket allocations.

---

## 4.4 Events App

### EventCategory

Fields:

- id: UUID
- name: CharField
- slug: SlugField (unique)
- description: TextField (nullable)
- is_active: BooleanField

Examples:

- Theatre
- Concert
- Comedy
- Music Festival
- Musical

### Event

Represents a theatre production, concert, or other event.

Fields:

- id: UUID
- organization: ForeignKey(Organization)
- category: ForeignKey(EventCategory)
- title: CharField
- slug: SlugField
- description: TextField
- short_description: CharField (nullable)
- poster: ImageField
- cover_image: ImageField (nullable)
- duration_minutes: PositiveIntegerField (nullable)
- age_limit: PositiveIntegerField (nullable)
- language: CharField (nullable)
- status: ChoiceField
- visibility: ChoiceField
- published_at: DateTimeField (nullable)
- created_by: ForeignKey(User)
- created_at
- updated_at

Event statuses:

- DRAFT
- PUBLISHED
- CANCELLED
- COMPLETED

Visibility:

- PUBLIC
- PRIVATE
- UNLISTED

Business rules:

- New events must start as DRAFT.
- Organizers can edit their own drafts.
- Events requiring approval must pass an administrative review before publication.
- Only PUBLISHED events should appear in public listings.
- CANCELLED and COMPLETED events must not accept new purchases.
- POSTPONED events should follow a defined ticket-holder notification and refund policy.
- Status changes must be validated through business services, not arbitrary API updates.

### EventSession

An event may have multiple performances or concert sessions.

Fields:

- id: UUID
- event: ForeignKey(Event)
- hall: ForeignKey(Hall)
- seating_plan: ForeignKey(SeatingPlan, nullable)
- starts_at: DateTimeField
- ends_at: DateTimeField
- doors_open_at: DateTimeField (nullable)
- sales_start_at: DateTimeField
- sales_end_at: DateTimeField
- status: ChoiceField
- created_at
- updated_at

Session statuses:

- SCHEDULED
- ON_SALE
- SOLD_OUT
- POSTPONED
- CANCELLED
- COMPLETED

Requirements:

- Validate that ends_at is later than starts_at.
- Validate sales_start_at and sales_end_at.
- Prevent overlapping sessions in the same hall when the venue's operational rules prohibit them.
- Use timezone-aware datetimes.
- A session must not accept sales if its parent event is not PUBLISHED.
- Each session has independent ticket inventory.

---

## 4.5 Ticketing App

### TicketType

Defines ticket categories and pricing for an event session.

Fields:

- id: UUID
- session: ForeignKey(EventSession)
- name: CharField
- description: TextField (nullable)
- price: DecimalField
- currency: CharField
- capacity: PositiveIntegerField
- min_per_order: PositiveIntegerField
- max_per_order: PositiveIntegerField
- sales_start_at: DateTimeField (nullable)
- sales_end_at: DateTimeField (nullable)
- is_active: BooleanField
- created_at
- updated_at

Examples:

- Regular
- VIP
- Student
- Early Bird

Requirements:

- Store money using DecimalField, never FloatField.
- Use a consistent currency policy.
- Validate that prices are non-negative.
- Enforce per-order purchase limits.
- Prevent ticket capacity from exceeding available inventory.

For assigned seating, define the relationship between ticket types and seats using an additional model.

### TicketTypeSeat

Fields:

- id: UUID
- ticket_type: ForeignKey(TicketType)
- seat: ForeignKey(Seat)

Constraints:

- A seat must belong to the seating plan used by the session.
- A seat must not be assigned to multiple incompatible ticket types for the same session.

### TicketReservation

Represents a temporary hold on ticket inventory.

Fields:

- id: UUID
- user: ForeignKey(User)
- session: ForeignKey(EventSession)
- status: ChoiceField
- expires_at: DateTimeField
- created_at
- updated_at

Statuses:

- ACTIVE
- CONFIRMED
- EXPIRED
- CANCELLED

### ReservationItem

Fields:

- id: UUID
- reservation: ForeignKey(TicketReservation)
- ticket_type: ForeignKey(TicketType)
- seat: ForeignKey(Seat, nullable)
- quantity: PositiveIntegerField
- unit_price: DecimalField
- created_at

Rules:

- For general admission tickets, quantity represents the number of tickets.
- For assigned seating, each item should represent an individual seat, with quantity equal to 1.
- Save the ticket price at reservation time.
- Reservations must expire automatically through a Celery task.
- Expired reservations must release their inventory.
- A user must not reserve an already-held or sold seat.

Critical concurrency requirement:

Use database transactions and PostgreSQL row-level locking (`select_for_update`) when reserving inventory.

Do not rely only on checking availability in Python. Concurrent requests must not oversell tickets.

For assigned seating, enforce uniqueness of the session-seat allocation at database level, including both active holds and sold tickets through a dedicated allocation model or equivalent robust database constraint.

---

## 4.6 Orders App

### Order

Represents a customer's purchase.

Fields:

- id: UUID
- order_number: CharField (unique)
- user: ForeignKey(User)
- reservation: OneToOneField(TicketReservation, nullable)
- subtotal: DecimalField
- discount_amount: DecimalField
- service_fee: DecimalField
- total_amount: DecimalField
- currency: CharField
- status: ChoiceField
- customer_email: EmailField
- customer_phone: CharField (nullable)
- created_at
- updated_at
- paid_at: DateTimeField (nullable)

Order statuses:

- PENDING
- AWAITING_PAYMENT
- PAID
- FAILED
- CANCELLED
- EXPIRED
- REFUNDED
- PARTIALLY_REFUNDED

### OrderItem

Fields:

- id: UUID
- order: ForeignKey(Order)
- ticket_type: ForeignKey(TicketType)
- session: ForeignKey(EventSession)
- seat: ForeignKey(Seat, nullable)
- ticket_title: CharField
- unit_price: DecimalField
- quantity: PositiveIntegerField
- total_price: DecimalField
- created_at

Important:

- Keep historical price and ticket information.
- Never calculate old order totals from current ticket prices.
- Once an order is paid, its purchased items should not be editable through normal customer APIs.

---

## 4.7 Payments App

### Payment

Fields:

- id: UUID
- order: ForeignKey(Order)
- provider: CharField
- provider_transaction_id: CharField (nullable)
- amount: DecimalField
- currency: CharField
- status: ChoiceField
- idempotency_key: CharField (unique where applicable)
- gateway_response: JSONField (nullable)
- created_at
- updated_at
- paid_at: DateTimeField (nullable)

Payment statuses:

- INITIATED
- PENDING
- SUCCESS
- FAILED
- CANCELLED
- REFUNDED
- PARTIALLY_REFUNDED

### Refund

Fields:

- id: UUID
- payment: ForeignKey(Payment)
- amount: DecimalField
- reason: TextField
- status: ChoiceField
- provider_refund_id: CharField (nullable)
- requested_by: ForeignKey(User)
- created_at
- updated_at

Rules:

- Verify payment gateway callbacks on the server.
- Never trust frontend payment success responses.
- Make payment callbacks idempotent.
- Verify payment amount and currency against the order.
- Only issue tickets after confirmed successful payment.
- Support partial and full refunds.
- Do not store card numbers, CVV, or sensitive payment credentials.

---

## 4.8 Ticket Model

A Ticket represents an individually issued entry pass.

### Ticket

Fields:

- id: UUID
- ticket_code: UUID (unique)
- order_item: ForeignKey(OrderItem)
- session: ForeignKey(EventSession)
- seat: ForeignKey(Seat, nullable)
- holder_name: CharField (nullable)
- qr_token: CharField (unique)
- status: ChoiceField
- issued_at: DateTimeField
- checked_in_at: DateTimeField (nullable)
- checked_in_by: ForeignKey(User, nullable)

Ticket statuses:

- VALID
- USED
- CANCELLED
- REFUNDED

Requirements:

- Generate a unique, unpredictable QR token.
- QR codes must not expose sensitive user information.
- Each issued ticket must be individually verifiable.
- A ticket must not be checked in more than once.
- Check-in must be atomic and concurrency-safe.
- Only authorized box-office or gate staff can validate tickets.
- A refunded or cancelled ticket must not pass validation.

---

## 4.9 Notifications App

### Notification

Fields:

- id: UUID
- user: ForeignKey(User)
- title: CharField
- message: TextField
- notification_type: ChoiceField
- channel: ChoiceField
- is_read: BooleanField
- sent_at: DateTimeField (nullable)
- created_at

Initial notification events:

- Order confirmation
- Payment success
- Payment failure
- Ticket issuance
- Event postponed
- Event cancelled
- Session schedule changed
- Refund processed

Use Celery for asynchronous delivery.

---

## 4.10 Audit App

### AuditLog

Track important operations for accountability and security.

Fields:

- id: UUID
- actor: ForeignKey(User, nullable)
- action: CharField
- content_type: ForeignKey(ContentType, nullable)
- object_id: CharField
- ip_address: GenericIPAddressField (nullable)
- changes: JSONField (nullable)
- created_at

Track operations such as:

- User role changes
- Organization approval and suspension
- Event publication and cancellation
- Ticket price changes
- Session schedule changes
- Refund approvals
- Ticket check-ins

Audit records should be append-only through the application.

---

# 5. Relationships Overview

```text
User
 ├── UserProfile
 ├── Groups / Permissions
 ├── OrganizationMembership
 ├── Orders
 ├── TicketReservations
 └── Notifications

Organization
 ├── OrganizationMembership
 ├── Venues
 └── Events
      └── EventSession
           ├── TicketType
           │    └── TicketTypeSeat
           ├── TicketReservation
           │    └── ReservationItem
           └── Hall

Venue
 └── Hall
      └── SeatingPlan
           └── Seat

Order
 ├── OrderItem
 │    └── Ticket
 └── Payment
      └── Refund

AuditLog
 └── Actor (User)
```

---

# 6. Role-Based Access Control (RBAC)

Implement permissions using Django Groups, Permissions, and custom DRF permission classes.

### SUPER_ADMIN

- Full access to the platform.
- Manage administrators.
- Manage all organizations.
- Approve or reject events.
- Manage all events and sessions.
- View orders and payments.
- Approve refunds.
- View audit logs.

### ADMIN

- Manage users and organizations within assigned administrative permissions.
- Review events.
- Manage categories and venues.
- Monitor orders and transactions.

### ORGANIZER

- Manage their own organization.
- Create and manage their own events.
- Create and manage sessions.
- Configure ticket types and prices.
- View sales and orders related to their organization.
- View reports.

### EVENT_MANAGER

- Manage assigned events and sessions.
- Manage ticket inventory.
- View event-related orders.

### BOX_OFFICE

- View assigned sessions.
- Validate tickets.
- Check in attendees.
- View limited ticket information.

### CUSTOMER

- Browse published events.
- View available sessions.
- Reserve tickets.
- Purchase tickets.
- View personal orders.
- Access personal tickets.
- Request refunds according to platform policies.

**Security requirements:**

- Never rely on frontend role restrictions.
- Check object ownership on every relevant endpoint.
- Apply organization-level access filtering to querysets.
- Prevent IDOR vulnerabilities.
- Use custom permission classes for sensitive operations.
- Keep administrative and customer permissions separate.

---

# 7. Event and Session Lifecycle

Event and session statuses must be independent.

### Event lifecycle

```text
DRAFT
  |
  v
PUBLISHED
  |
  +----> CANCELLED
  |
  +----> COMPLETED
```

An administrator may reject an event during review.

### Session lifecycle

```text
SCHEDULED
  |
  v
ON_SALE
  |
  +----> SOLD_OUT
  |
  +----> POSTPONED
  |
  +----> CANCELLED
  |
  +----> COMPLETED
```

Note:

- SOLD_OUT is an inventory-derived state and should be synchronized with availability.
- ON_SALE must also depend on sales dates and event publication.
- A session can be unavailable for purchase without necessarily being SOLD_OUT.
- Status transitions must be implemented in dedicated service functions.
- All important transitions must generate audit records.

---

# 8. Core Business Workflows

## 8.1 Event Creation

1. Organizer creates an event.
2. Event starts in DRAFT.
3. Organizer adds event details.
4. Organizer creates one or more sessions.
5. Organizer configures ticket types and pricing.
6. Organizer submits event for review.
7. Administrator approves or rejects the event.
8. Approved event becomes available for publication.
9. Published event appears in public APIs.

## 8.2 Ticket Reservation

1. Customer selects an event session.
2. Customer selects ticket types and quantities or seats.
3. Backend validates ticket availability.
4. Backend locks relevant inventory records.
5. Backend creates a temporary reservation.
6. Reservation receives an expiration time.
7. Backend returns reservation information.

## 8.3 Purchase and Payment

1. Customer creates an order from an active reservation.
2. Backend calculates order totals.
3. Backend creates a payment transaction.
4. Customer is redirected to the payment gateway.
5. Gateway sends a payment callback.
6. Backend verifies the callback.
7. Backend marks payment as SUCCESS.
8. Backend marks order as PAID.
9. Reservation becomes CONFIRMED.
10. Backend generates individual tickets.
11. Notifications are sent to the customer.

All critical operations must be atomic and idempotent.

If payment confirmation fails or times out, implement a reconciliation strategy rather than immediately assuming payment failure.

## 8.4 Ticket Check-in

1. Staff scans a ticket QR code.
2. Backend verifies the QR token.
3. Backend checks ticket status.
4. Backend verifies that the ticket belongs to the expected session.
5. Backend checks that the ticket has not already been used.
6. Backend marks the ticket as USED atomically.
7. Backend records staff member and check-in time.

---

# 9. API Structure

Use versioned endpoints with the `/api/v1/` prefix.

### Accounts

```text
POST   /api/v1/auth/register/
POST   /api/v1/auth/login/
POST   /api/v1/auth/token/refresh/
POST   /api/v1/auth/logout/
GET    /api/v1/users/me/
PATCH  /api/v1/users/me/
```

### Organizations

```text
GET    /api/v1/organizations/
POST   /api/v1/organizations/
GET    /api/v1/organizations/{id}/
PATCH  /api/v1/organizations/{id}/
POST   /api/v1/organizations/{id}/members/
GET    /api/v1/organizations/{id}/members/
```

### Venues

```text
GET    /api/v1/venues/
POST   /api/v1/venues/
GET    /api/v1/venues/{id}/
POST   /api/v1/venues/{id}/halls/
GET    /api/v1/halls/{id}/seating-plans/
```

### Events

```text
GET    /api/v1/events/
POST   /api/v1/events/
GET    /api/v1/events/{slug}/
PATCH  /api/v1/events/{id}/
POST   /api/v1/events/{id}/submit/
POST   /api/v1/events/{id}/approve/
POST   /api/v1/events/{id}/publish/
POST   /api/v1/events/{id}/cancel/
```

### Sessions

```text
GET    /api/v1/events/{id}/sessions/
POST   /api/v1/events/{id}/sessions/
GET    /api/v1/sessions/{id}/
PATCH  /api/v1/sessions/{id}/
GET    /api/v1/sessions/{id}/availability/
```

### Ticketing

```text
GET    /api/v1/sessions/{id}/ticket-types/
POST   /api/v1/reservations/
GET    /api/v1/reservations/{id}/
POST   /api/v1/reservations/{id}/cancel/
```

### Orders and Payments

```text
POST   /api/v1/orders/
GET    /api/v1/orders/
GET    /api/v1/orders/{id}/
POST   /api/v1/orders/{id}/payments/
GET    /api/v1/payments/{id}/
POST   /api/v1/payments/webhook/
POST   /api/v1/orders/{id}/refund-requests/
```

### Tickets

```text
GET    /api/v1/tickets/
GET    /api/v1/tickets/{id}/
POST   /api/v1/tickets/validate/
POST   /api/v1/tickets/check-in/
```

These are initial API contracts. Refine them during implementation.

---

# 10. Important Database and Security Rules

1. Use UUID primary keys for business entities.
2. Use PostgreSQL as the production database.
3. Use DecimalField for all financial amounts.
4. Use timezone-aware datetimes.
5. Add database indexes for frequently queried fields.
6. Add unique constraints where required.
7. Use `transaction.atomic()` for financial and inventory operations.
8. Use `select_for_update()` for inventory locking.
9. Implement idempotency for payment and reservation-related operations.
10. Prevent overselling through database-level constraints and locking.
11. Never trust prices submitted by the frontend.
12. Calculate prices and fees on the backend.
13. Never allow customers to access other customers' orders or tickets.
14. Never expose private payment gateway information.
15. Use secure QR tokens.
16. Validate all file uploads.
17. Add pagination and filtering to list endpoints.
18. Add rate limiting to authentication, reservation, and ticket validation endpoints.
19. Log important state transitions.
20. Never hard-delete paid orders or issued tickets.

---

# 11. Testing Strategy

Use pytest and pytest-django.

### Accounts tests

- User registration.
- Login and JWT authentication.
- Role-based access.
- Organization membership permissions.

### Events tests

- Event creation.
- Event approval.
- Event publication.
- Invalid status transitions.
- Organizer ownership validation.
- Session schedule validation.

### Ticketing tests

- Ticket availability.
- Reservation creation.
- Reservation expiration.
- Seat allocation.
- Concurrent reservation requests.
- Prevention of overselling.

### Orders and Payments tests

- Order creation.
- Price calculation.
- Payment success and failure.
- Duplicate payment callbacks.
- Refund processing.
- Ticket generation after successful payment.

### Security tests

- Customer accessing another customer's order.
- Organizer accessing another organization's event.
- Box-office staff accessing unauthorized sessions.
- Invalid QR token validation.
- Duplicate ticket check-in.

Run concurrency tests against PostgreSQL rather than relying exclusively on SQLite.

---

# 12. Implementation Phases

## Phase 1 — Project Foundation

- Initialize Django project.
- make modular settings.
- Configure PostgreSQL.
- Configure environment variables.
- Create custom User model.
- Configure DRF.
- Configure JWT authentication.
- Configure API documentation.
- Create common base models and utilities.

## Phase 2 — Accounts and Permissions

- Implement roles and permissions.
- Implement organization models.
- Implement organization memberships.
- Implement custom DRF permission classes.
- Add authorization tests.

## Phase 3 — Venues and Events

- Implement venues.
- Implement halls.
- Implement seating plans and seats.
- Implement categories.
- Implement events.
- Implement event sessions.
- Implement status transitions and approval workflow.

## Phase 4 — Ticket Inventory

- Implement ticket types.
- Implement seat allocation.
- Implement reservation models.
- Implement availability calculation.
- Implement concurrency-safe reservations.
- Implement reservation expiration with Celery.

## Phase 5 — Orders and Payments

- Implement order models.
- Implement order calculation.
- Implement payment integration abstraction.
- Implement payment callbacks.
- Implement refund workflows.

## Phase 6 — Digital Tickets

- Implement ticket issuance.
- Implement QR token generation.
- Implement ticket validation.
- Implement check-in.
- Implement notification delivery.

## Phase 7 — Finalization

- Complete automated tests.
- Add API documentation.
- Add audit logs.
- Review permissions and security.
- Optimize database queries.
- Prepare Docker configuration.
- Prepare production deployment configuration.

---

# 13. MVP Scope

For the first working release, prioritize:

1. Custom User model and authentication.
2. Role-based permissions.
3. Organization management.
4. Venue and hall management.
5. Event and session management.
6. Event approval and publication.
7. Ticket types and inventory.
8. Temporary reservations.
9. Orders and payment integration.
10. Ticket generation and QR validation.

Advanced features such as discount codes, subscriptions, seat-map visual editors, recommendation engines, analytics dashboards, and dynamic pricing can be implemented later.

---

# 14. Instructions for the Coding Agent

Before writing implementation code, follow these instructions:

1. Inspect the existing repository. If it is empty, initialize the project.
2. Read this plan and identify the dependencies between Django apps.
3. Create a detailed implementation checklist.
4. Implement the project incrementally, phase by phase.
5. Use clean Django conventions and modular application boundaries.
6. Keep models focused on data structure and basic validation.
7. Put complex business operations in service modules.
8. Use selectors or dedicated query modules for complex read operations when beneficial.
9. Keep serializers responsible for API input/output validation.
10. Keep views thin.
11. Implement explicit permissions for every protected endpoint.
12. Create migrations after each logical group of models.
13. Write tests alongside each feature.
14. Do not implement payment success based on frontend requests.
15. Do not use unsafe inventory handling.
16. Do not introduce unnecessary abstractions or premature complexity.
17. Do not skip tests to move faster.
18. Update this plan or a separate implementation checklist when requirements change.

### Expected project conventions

```text
apps/
    accounts/
        models.py
        serializers.py
        views.py
        permissions.py
        urls.py
        services/
        selectors/
        tests/

    events/
        models.py
        serializers.py
        views.py
        permissions.py
        urls.py
        services/
        selectors/
        tests/
```

Apply the same convention to other apps where appropriate.

### Definition of Done

A feature is complete only when:

- Its models and migrations exist.
- Its business rules are implemented.
- Its API endpoints are implemented where applicable.
- Its permissions are verified.
- Its automated tests pass.
- Its documentation is updated.

**First task:** Start with Phase 1 and Phase 2. Do not implement all modules at once. Establish the custom user model, authentication, organization membership, and permission architecture before proceeding to event management.

---

## End of Plan