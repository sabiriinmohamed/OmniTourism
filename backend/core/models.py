"""
OmniTourism data model.

Entity map (minimum entities from the brief in CAPS):
  User(role) ─┬─ TRAVELER (profiles owned by a user)
              └─ SUPPLIER (optional login for a supplier company)
  DESTINATION ─< PACKAGE ─< DEPARTURE ─< SeatHold
                    │            ├─< SupplierAssignment >─ SUPPLIER
                    │            └─< QUOTE ─1:1─ BOOKING ─< TRAVELERBOOKING >─ TRAVELER
                    │                            ├─< PAYMENT
                    │                            ├─< TravelDocument
                    │                            └─1:1─ ITINERARY (confirmed copy)
                    ├─ CancellationPolicy (published fee tiers)
                    └─1:N─ ITINERARY (template) ─< ItineraryItem

State transitions are explicit status fields; every transition is done in
core/services.py inside a DB transaction and written to AuditLog.
"""
import secrets
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone


def make_ref(prefix):
    return f"{prefix}-{secrets.token_hex(4).upper()}"


class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


# ---------------------------------------------------------------------------
# Users & roles
# ---------------------------------------------------------------------------
class User(AbstractUser):
    class Role(models.TextChoices):
        TRAVELER = "traveler", "Traveler"
        AGENT = "agent", "Travel Agent"
        SUPPLIER = "supplier", "Supplier"
        ADMIN = "admin", "Admin"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.TRAVELER, db_index=True)
    phone = models.CharField(max_length=30, blank=True)

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_agent_or_admin(self):
        return self.is_admin_role or self.role == self.Role.AGENT

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"


# ---------------------------------------------------------------------------
# F01 Destination catalog
# ---------------------------------------------------------------------------
class Destination(TimeStamped):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    name = models.CharField(max_length=120)
    country = models.CharField(max_length=80, db_index=True)
    region = models.CharField(max_length=80, blank=True)
    description = models.TextField(blank=True)
    image_url = models.URLField(blank=True)
    # Travel document checklist template applied to new bookings (F12).
    required_documents = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["name", "country"], name="uniq_destination_name_country")]

    def __str__(self):
        return f"{self.name}, {self.country}"


class CancellationPolicy(TimeStamped):
    """Published cancellation policy. `tiers` is a list sorted by days, e.g.
    [{"min_days": 30, "fee_percent": 0}, {"min_days": 14, "fee_percent": 25},
     {"min_days": 7, "fee_percent": 50}, {"min_days": 0, "fee_percent": 100}]
    The first tier whose min_days <= days-before-departure applies."""

    name = models.CharField(max_length=80, unique=True)
    description = models.TextField(blank=True)
    tiers = models.JSONField(default=list)

    class Meta:
        verbose_name_plural = "cancellation policies"
        ordering = ["name"]

    def fee_percent_for(self, days_before):
        for tier in sorted(self.tiers, key=lambda t: -int(t["min_days"])):
            if days_before >= int(tier["min_days"]):
                return Decimal(str(tier["fee_percent"]))
        return Decimal("100")

    def __str__(self):
        return self.name


# ---------------------------------------------------------------------------
# F02 Tour packages
# ---------------------------------------------------------------------------
class Package(TimeStamped):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    destination = models.ForeignKey(Destination, on_delete=models.PROTECT, related_name="packages")
    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=160)
    summary = models.TextField(blank=True)
    inclusions = models.TextField(blank=True)
    duration_days = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(60)])
    base_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("1"))])
    category = models.CharField(max_length=40, blank=True, db_index=True)
    image_url = models.URLField(blank=True)
    cancellation_policy = models.ForeignKey(CancellationPolicy, on_delete=models.PROTECT, related_name="packages")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["title"]
        indexes = [models.Index(fields=["destination", "status"])]

    def __str__(self):
        return f"{self.code} · {self.title}"


# ---------------------------------------------------------------------------
# F03 Availability management
# ---------------------------------------------------------------------------
class Departure(TimeStamped):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    package = models.ForeignKey(Package, on_delete=models.CASCADE, related_name="departures")
    start_date = models.DateField(db_index=True)
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(500)])
    seats_booked = models.PositiveIntegerField(default=0)
    price_override = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["start_date"]
        constraints = [
            models.UniqueConstraint(fields=["package", "start_date"], name="uniq_departure_package_date"),
            models.CheckConstraint(condition=Q(seats_booked__lte=models.F("capacity")), name="departure_booked_lte_capacity"),
        ]

    @property
    def end_date(self):
        return self.start_date + timezone.timedelta(days=self.package.duration_days - 1)

    @property
    def unit_price(self):
        return self.price_override if self.price_override is not None else self.package.base_price

    def active_held_seats(self, exclude_hold_id=None):
        qs = self.holds.filter(status=SeatHold.Status.ACTIVE, expires_at__gt=timezone.now())
        if exclude_hold_id:
            qs = qs.exclude(pk=exclude_hold_id)
        return qs.aggregate(n=Sum("seats"))["n"] or 0

    def available_seats(self, exclude_hold_id=None):
        return max(0, self.capacity - self.seats_booked - self.active_held_seats(exclude_hold_id))

    @property
    def availability_label(self):
        if self.status != self.Status.OPEN:
            return self.get_status_display()
        left = self.available_seats()
        if left == 0:
            return "Sold out"
        if left <= max(3, self.capacity // 10):
            return "Limited"
        return "Available"

    def __str__(self):
        return f"{self.package.code} @ {self.start_date}"


class SeatHold(TimeStamped):
    """Temporary inventory hold (business rule: hold inventory temporarily)."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        CONVERTED = "converted", "Converted to booking"
        RELEASED = "released", "Released"
        EXPIRED = "expired", "Expired"

    departure = models.ForeignKey(Departure, on_delete=models.CASCADE, related_name="holds")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="seat_holds")
    seats = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    expires_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["departure", "status", "expires_at"])]

    @property
    def is_live(self):
        return self.status == self.Status.ACTIVE and self.expires_at > timezone.now()


# ---------------------------------------------------------------------------
# F04 Traveler profiles
# ---------------------------------------------------------------------------
class Traveler(TimeStamped):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="travelers")
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    nationality = models.CharField(max_length=60, blank=True)
    passport_number = models.CharField(max_length=30, blank=True, help_text="Fictional data only")
    passport_expiry = models.DateField(null=True, blank=True)
    dietary_needs = models.CharField(max_length=160, blank=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        constraints = [models.UniqueConstraint(fields=["owner", "email"], name="uniq_traveler_owner_email")]

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def __str__(self):
        return self.full_name


# ---------------------------------------------------------------------------
# F09 Price quotes
# ---------------------------------------------------------------------------
class Quote(TimeStamped):
    class Status(models.TextChoices):
        ISSUED = "issued", "Issued"
        ACCEPTED = "accepted", "Accepted"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"

    reference = models.CharField(max_length=20, unique=True, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quotes")
    departure = models.ForeignKey(Departure, on_delete=models.PROTECT, related_name="quotes")
    hold = models.OneToOneField(SeatHold, null=True, blank=True, on_delete=models.SET_NULL, related_name="quote")
    seats = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    valid_until = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ISSUED, db_index=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = make_ref("QT")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.reference


# ---------------------------------------------------------------------------
# F05/F06 Booking requests & group reservations
# ---------------------------------------------------------------------------
class Booking(TimeStamped):
    class Status(models.TextChoices):
        RESERVED = "reserved", "Reserved – awaiting payment"
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"
        REFUNDED = "refunded", "Refunded"
        PARTIALLY_REFUNDED = "partially_refunded", "Partially refunded"

    reference = models.CharField(max_length=20, unique=True, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings")
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="managed_bookings")
    quote = models.OneToOneField(Quote, on_delete=models.PROTECT, related_name="booking")
    departure = models.ForeignKey(Departure, on_delete=models.PROTECT, related_name="bookings")
    seats = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    is_group = models.BooleanField(default=False, db_index=True)
    group_name = models.CharField(max_length=120, blank=True)
    contact_name = models.CharField(max_length=120)
    contact_email = models.EmailField()
    contact_phone = models.CharField(max_length=30, blank=True)
    special_requests = models.TextField(blank=True)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    payment_due_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RESERVED, db_index=True)
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID, db_index=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    cancellation_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["owner", "status"]), models.Index(fields=["departure", "status"])]

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = make_ref("BK")
        super().save(*args, **kwargs)

    @property
    def balance_due(self):
        return max(Decimal("0"), self.total_amount - self.amount_paid)

    def __str__(self):
        return self.reference


class TravelerBooking(TimeStamped):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="traveler_links")
    traveler = models.ForeignKey(Traveler, on_delete=models.PROTECT, related_name="booking_links")
    is_lead = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_lead", "id"]
        constraints = [models.UniqueConstraint(fields=["booking", "traveler"], name="uniq_traveler_per_booking")]


# ---------------------------------------------------------------------------
# F10 Payment status simulation
# ---------------------------------------------------------------------------
class Payment(TimeStamped):
    class Method(models.TextChoices):
        CARD = "card", "Card (simulated)"
        MOBILE_MONEY = "mobile_money", "Mobile money (simulated)"
        BANK_TRANSFER = "bank_transfer", "Bank transfer (simulated)"

    class Kind(models.TextChoices):
        CHARGE = "charge", "Charge"
        REFUND = "refund", "Refund"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    reference = models.CharField(max_length=20, unique=True, editable=False)
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="payments")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CHARGE)
    method = models.CharField(max_length=20, choices=Method.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    failure_reason = models.CharField(max_length=160, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = make_ref("PAY")
        super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# F08 Suppliers & assignments
# ---------------------------------------------------------------------------
class Supplier(TimeStamped):
    class ServiceType(models.TextChoices):
        HOTEL = "hotel", "Hotel"
        TRANSPORT = "transport", "Transport"
        GUIDE = "guide", "Tour guide"
        ACTIVITY = "activity", "Activity"
        AIRLINE = "airline", "Airline"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"

    name = models.CharField(max_length=140, unique=True)
    service_type = models.CharField(max_length=20, choices=ServiceType.choices, db_index=True)
    contact_email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    country = models.CharField(max_length=80, blank=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="supplier_profile")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SupplierAssignment(TimeStamped):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        CONFIRMED = "confirmed", "Confirmed"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"

    departure = models.ForeignKey(Departure, on_delete=models.CASCADE, related_name="supplier_assignments")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="assignments")
    service_description = models.CharField(max_length=200)
    service_date = models.DateField(null=True, blank=True)
    cost = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(Decimal("0"))])
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    supplier_notes = models.CharField(max_length=255, blank=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["departure__start_date", "id"]
        constraints = [
            models.UniqueConstraint(fields=["departure", "supplier", "service_description"], name="uniq_supplier_assignment")
        ]


# ---------------------------------------------------------------------------
# F07 Itinerary builder
# ---------------------------------------------------------------------------
class Itinerary(TimeStamped):
    """A package template itinerary (booking is null) or the confirmed copy
    generated for a booking at step 7."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    package = models.ForeignKey(Package, on_delete=models.CASCADE, related_name="itineraries")
    booking = models.OneToOneField(Booking, null=True, blank=True, on_delete=models.CASCADE, related_name="itinerary")
    title = models.CharField(max_length=160)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    confirmation_code = models.CharField(max_length=20, blank=True, db_index=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "itineraries"

    def __str__(self):
        return self.title


class ItineraryItem(TimeStamped):
    class Kind(models.TextChoices):
        ACTIVITY = "activity", "Activity"
        TRANSFER = "transfer", "Transfer"
        ACCOMMODATION = "accommodation", "Accommodation"
        MEAL = "meal", "Meal"
        FLIGHT = "flight", "Flight"

    itinerary = models.ForeignKey(Itinerary, on_delete=models.CASCADE, related_name="items")
    day_number = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    start_time = models.TimeField(null=True, blank=True)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.ACTIVITY)
    title = models.CharField(max_length=160)
    location = models.CharField(max_length=160, blank=True)
    description = models.TextField(blank=True)
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name="itinerary_items")

    class Meta:
        ordering = ["day_number", "start_time", "id"]


# ---------------------------------------------------------------------------
# F12 Travel document checklist
# ---------------------------------------------------------------------------
class TravelDocument(TimeStamped):
    class DocType(models.TextChoices):
        PASSPORT = "passport", "Passport"
        VISA = "visa", "Visa"
        INSURANCE = "insurance", "Travel insurance"
        VACCINATION = "vaccination", "Vaccination certificate"
        ID_CARD = "id_card", "National ID"
        PERMIT = "permit", "Park / entry permit"

    class Status(models.TextChoices):
        MISSING = "missing", "Missing"
        SUBMITTED = "submitted", "Submitted"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="documents")
    traveler = models.ForeignKey(Traveler, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=20, choices=DocType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.MISSING, db_index=True)
    document_number = models.CharField(max_length=60, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    file = models.FileField(upload_to="documents/%Y/%m/", blank=True)
    reviewer_notes = models.CharField(max_length=255, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["booking", "traveler", "doc_type"]
        constraints = [
            models.UniqueConstraint(fields=["booking", "traveler", "doc_type"], name="uniq_document_per_traveler")
        ]


# ---------------------------------------------------------------------------
# Audit trail
# ---------------------------------------------------------------------------
class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=60, db_index=True)
    entity = models.CharField(max_length=40, db_index=True)
    entity_id = models.CharField(max_length=40, blank=True)
    summary = models.CharField(max_length=255, blank=True)
    data = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at"]
