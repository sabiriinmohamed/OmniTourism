from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers

from .models import (
    AuditLog,
    Booking,
    CancellationPolicy,
    Departure,
    Destination,
    Itinerary,
    ItineraryItem,
    Package,
    Payment,
    Quote,
    SeatHold,
    Supplier,
    SupplierAssignment,
    TravelDocument,
    Traveler,
    TravelerBooking,
)

User = get_user_model()


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
class MeSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    role = serializers.SerializerMethodField()
    supplier_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "phone", "role", "role_label", "supplier_id", "date_joined"]
        read_only_fields = ["id", "username", "role", "date_joined"]

    def get_role(self, obj) -> str:
        return "admin" if obj.is_superuser else obj.role

    def get_supplier_id(self, obj) -> int | None:
        sp = getattr(obj, "supplier_profile", None)
        return sp.id if sp else None


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ["username", "email", "first_name", "last_name", "phone", "password"]
        extra_kwargs = {"email": {"required": True}, "first_name": {"required": True}, "last_name": {"required": True}}

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value.lower()

    def validate(self, attrs):
        validate_password(attrs["password"], User(**{k: v for k, v in attrs.items() if k != "password"}))
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(role=User.Role.TRAVELER, **validated_data)
        user.set_password(password)  # PBKDF2 hashed
        user.save()
        return user


class UserAdminSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "phone", "role", "role_label", "is_active", "password", "date_joined", "last_login"]
        read_only_fields = ["id", "date_joined", "last_login"]

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": "Password is required for new users."})
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class UserMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "role"]


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------
class CancellationPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = CancellationPolicy
        fields = ["id", "name", "description", "tiers", "created_at", "updated_at"]

    def validate_tiers(self, tiers):
        if not isinstance(tiers, list) or not tiers:
            raise serializers.ValidationError("Provide at least one tier.")
        seen = set()
        for t in tiers:
            if not isinstance(t, dict) or "min_days" not in t or "fee_percent" not in t:
                raise serializers.ValidationError("Each tier needs min_days and fee_percent.")
            try:
                d, f = int(t["min_days"]), float(t["fee_percent"])
            except (TypeError, ValueError):
                raise serializers.ValidationError("min_days and fee_percent must be numbers.")
            if d < 0 or not 0 <= f <= 100:
                raise serializers.ValidationError("min_days must be ≥ 0 and fee_percent between 0 and 100.")
            if d in seen:
                raise serializers.ValidationError("Duplicate min_days value.")
            seen.add(d)
        if 0 not in seen:
            raise serializers.ValidationError("Include a tier with min_days 0 (last-minute cancellations).")
        return sorted(tiers, key=lambda t: -int(t["min_days"]))


class DestinationSerializer(serializers.ModelSerializer):
    package_count = serializers.IntegerField(read_only=True)
    published_package_count = serializers.IntegerField(read_only=True)
    min_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Destination
        fields = [
            "id", "name", "country", "region", "description", "image_url", "required_documents", "status",
            "package_count", "published_package_count", "min_price", "created_at", "updated_at",
        ]

    def validate_name(self, v):
        if len(v.strip()) < 2:
            raise serializers.ValidationError("Name must be at least 2 characters.")
        return v.strip()

    def validate_required_documents(self, docs):
        valid = {c for c, _ in TravelDocument.DocType.choices}
        if not isinstance(docs, list):
            raise serializers.ValidationError("Must be a list of document types.")
        bad = [d for d in docs if d not in valid]
        if bad:
            raise serializers.ValidationError(f"Unknown document type(s): {', '.join(map(str, bad))}. Valid: {', '.join(sorted(valid))}.")
        return list(dict.fromkeys(docs))

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", None))
        country = attrs.get("country", getattr(self.instance, "country", None))
        qs = Destination.objects.filter(name__iexact=name, country__iexact=country)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError({"name": f"{name} already exists in {country}."})
        return attrs


class DepartureSerializer(serializers.ModelSerializer):
    package_title = serializers.CharField(source="package.title", read_only=True)
    package_code = serializers.CharField(source="package.code", read_only=True)
    destination_name = serializers.CharField(source="package.destination.name", read_only=True)
    end_date = serializers.DateField(read_only=True)
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    held_seats = serializers.SerializerMethodField()
    available_seats = serializers.SerializerMethodField()
    availability_label = serializers.CharField(read_only=True)
    occupancy_percent = serializers.SerializerMethodField()
    supplier_count = serializers.SerializerMethodField()

    class Meta:
        model = Departure
        fields = [
            "id", "package", "package_title", "package_code", "destination_name", "start_date", "end_date",
            "capacity", "seats_booked", "held_seats", "available_seats", "availability_label", "occupancy_percent",
            "price_override", "unit_price", "status", "notes", "supplier_count", "created_at", "updated_at",
        ]
        read_only_fields = ["seats_booked"]

    def get_held_seats(self, obj) -> int:
        return obj.active_held_seats()

    def get_available_seats(self, obj) -> int:
        return obj.available_seats()

    def get_occupancy_percent(self, obj) -> int:
        return round(100 * obj.seats_booked / obj.capacity) if obj.capacity else 0

    def get_supplier_count(self, obj) -> int:
        return obj.supplier_assignments.exclude(status__in=["declined", "cancelled"]).count()

    def validate_start_date(self, v):
        if (self.instance is None or self.instance.start_date != v) and v <= timezone.localdate():
            raise serializers.ValidationError("Departure date must be in the future.")
        return v

    def validate(self, attrs):
        capacity = attrs.get("capacity", getattr(self.instance, "capacity", None))
        if self.instance and capacity is not None:
            committed = self.instance.seats_booked + self.instance.active_held_seats()
            if capacity < committed:
                raise serializers.ValidationError(
                    {"capacity": f"Capacity cannot be lower than seats already booked or held ({committed})."}
                )
        if "status" in attrs and attrs["status"] == Departure.Status.CANCELLED and self.instance is not None:
            raise serializers.ValidationError({"status": "Use the cancel action to cancel a departure (it refunds bookings)."})
        package = attrs.get("package", getattr(self.instance, "package", None))
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        qs = Departure.objects.filter(package=package, start_date=start)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError({"start_date": "This package already has a departure on that date."})
        return attrs


class ItineraryItemSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True, default=None)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = ItineraryItem
        fields = ["id", "itinerary", "day_number", "start_time", "kind", "kind_label", "title", "location", "description", "supplier", "supplier_name"]

    def validate(self, attrs):
        itinerary = attrs.get("itinerary", getattr(self.instance, "itinerary", None))
        day = attrs.get("day_number", getattr(self.instance, "day_number", None))
        if itinerary and day and day > itinerary.package.duration_days:
            raise serializers.ValidationError(
                {"day_number": f"Day must be between 1 and {itinerary.package.duration_days} (package length)."}
            )
        if itinerary and itinerary.status in (Itinerary.Status.CONFIRMED, Itinerary.Status.CANCELLED):
            raise serializers.ValidationError({"itinerary": "Confirmed or cancelled itineraries cannot be edited."})
        return attrs


class ItinerarySerializer(serializers.ModelSerializer):
    items = ItineraryItemSerializer(many=True, read_only=True)
    package_title = serializers.CharField(source="package.title", read_only=True)
    destination_name = serializers.CharField(source="package.destination.name", read_only=True)
    image_url = serializers.SerializerMethodField()
    booking_reference = serializers.CharField(source="booking.reference", read_only=True, default=None)
    start_date = serializers.SerializerMethodField()
    is_template = serializers.SerializerMethodField()
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Itinerary
        fields = [
            "id", "package", "package_title", "destination_name", "image_url", "booking", "booking_reference", "title", "status",
            "confirmation_code", "confirmed_at", "start_date", "is_template", "item_count", "items", "created_at", "updated_at",
        ]
        read_only_fields = ["booking", "confirmation_code", "confirmed_at"]

    def get_start_date(self, obj) -> str | None:
        return obj.booking.departure.start_date if obj.booking_id else None

    def get_is_template(self, obj) -> bool:
        return obj.booking_id is None

    def get_image_url(self, obj) -> str:
        return obj.package.image_url or obj.package.destination.image_url

    def get_item_count(self, obj) -> int:
        return obj.items.count()

    def validate_status(self, v):
        if v in (Itinerary.Status.CONFIRMED, Itinerary.Status.CANCELLED):
            raise serializers.ValidationError("Templates can only be draft or published; confirmation happens after payment.")
        return v


class PackageSerializer(serializers.ModelSerializer):
    destination_name = serializers.CharField(source="destination.name", read_only=True)
    destination_country = serializers.CharField(source="destination.country", read_only=True)
    destination_image_url = serializers.CharField(source="destination.image_url", read_only=True)
    cancellation_policy_name = serializers.CharField(source="cancellation_policy.name", read_only=True)
    cancellation_policy_tiers = serializers.JSONField(source="cancellation_policy.tiers", read_only=True)
    upcoming_departures = serializers.SerializerMethodField()
    next_departure = serializers.SerializerMethodField()
    total_available = serializers.SerializerMethodField()

    class Meta:
        model = Package
        fields = [
            "id", "code", "title", "summary", "inclusions", "destination", "destination_name", "destination_country",
            "duration_days", "base_price", "category", "image_url", "destination_image_url", "cancellation_policy", "cancellation_policy_name",
            "cancellation_policy_tiers", "status", "upcoming_departures", "next_departure", "total_available",
            "created_at", "updated_at",
        ]

    def _upcoming(self, obj):
        if not hasattr(obj, "_upcoming_cache"):
            obj._upcoming_cache = [d for d in obj.departures.all() if d.start_date > timezone.localdate() and d.status == "open"]
        return obj._upcoming_cache

    def get_upcoming_departures(self, obj) -> int:
        return len(self._upcoming(obj))

    def get_next_departure(self, obj) -> str | None:
        up = sorted(self._upcoming(obj), key=lambda d: d.start_date)
        return up[0].start_date if up else None

    def get_total_available(self, obj) -> int:
        return sum(d.available_seats() for d in self._upcoming(obj))

    def validate_code(self, v):
        v = v.strip().upper()
        if not v.replace("-", "").isalnum():
            raise serializers.ValidationError("Use letters, numbers and dashes only.")
        return v

    def validate(self, attrs):
        dest = attrs.get("destination", getattr(self.instance, "destination", None))
        status = attrs.get("status", getattr(self.instance, "status", None))
        if dest and status == Package.Status.PUBLISHED and dest.status != Destination.Status.ACTIVE:
            raise serializers.ValidationError({"status": "Cannot publish a package for an inactive destination."})
        return attrs


class PackageDetailSerializer(PackageSerializer):
    departures = serializers.SerializerMethodField()
    itinerary = serializers.SerializerMethodField()

    class Meta(PackageSerializer.Meta):
        fields = PackageSerializer.Meta.fields + ["departures", "itinerary"]

    def get_departures(self, obj) -> list:
        qs = obj.departures.filter(start_date__gt=timezone.localdate()).order_by("start_date")
        return DepartureSerializer(qs, many=True).data

    def get_itinerary(self, obj) -> dict | None:
        tpl = obj.itineraries.filter(booking__isnull=True).order_by("-status", "-updated_at").first()
        return ItinerarySerializer(tpl).data if tpl else None


# ---------------------------------------------------------------------------
# Travelers
# ---------------------------------------------------------------------------
class TravelerSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    owner_username = serializers.CharField(source="owner.username", read_only=True)
    booking_count = serializers.IntegerField(read_only=True)
    passport_status = serializers.SerializerMethodField()

    class Meta:
        model = Traveler
        fields = [
            "id", "owner", "owner_username", "first_name", "last_name", "full_name", "email", "phone", "date_of_birth",
            "nationality", "passport_number", "passport_expiry", "passport_status", "dietary_needs", "booking_count",
            "created_at", "updated_at",
        ]
        read_only_fields = ["owner"]

    def get_passport_status(self, obj) -> str:
        if not obj.passport_number:
            return "missing"
        if obj.passport_expiry and obj.passport_expiry < timezone.localdate() + timezone.timedelta(days=180):
            return "expiring"
        return "valid"

    def validate_date_of_birth(self, v):
        if v and v >= timezone.localdate():
            raise serializers.ValidationError("Date of birth must be in the past.")
        return v

    def validate_passport_number(self, v):
        v = v.strip().upper()
        if v and (len(v) < 6 or not v.isalnum()):
            raise serializers.ValidationError("Passport number must be 6+ letters/digits.")
        return v

    def validate(self, attrs):
        number = attrs.get("passport_number", getattr(self.instance, "passport_number", ""))
        expiry = attrs.get("passport_expiry", getattr(self.instance, "passport_expiry", None))
        if expiry and expiry <= timezone.localdate():
            raise serializers.ValidationError({"passport_expiry": "Passport has expired."})
        if number and not expiry:
            raise serializers.ValidationError({"passport_expiry": "Enter the passport expiry date."})
        req = self.context["request"]
        owner = req.user if self.instance is None else self.instance.owner
        if self.instance is None and getattr(req.user, "is_agent_or_admin", False) and self.initial_data.get("owner"):
            owner = User.objects.filter(pk=self.initial_data.get("owner")).first() or owner
        email = attrs.get("email", getattr(self.instance, "email", None))
        qs = Traveler.objects.filter(owner=owner, email__iexact=email)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError({"email": "You already have a traveler with this email."})
        return attrs


# ---------------------------------------------------------------------------
# Workflow: holds, quotes, bookings, payments
# ---------------------------------------------------------------------------
class SeatHoldSerializer(serializers.ModelSerializer):
    departure_detail = DepartureSerializer(source="departure", read_only=True)
    seconds_left = serializers.SerializerMethodField()
    is_live = serializers.BooleanField(read_only=True)
    owner_username = serializers.CharField(source="owner.username", read_only=True)

    class Meta:
        model = SeatHold
        fields = ["id", "departure", "departure_detail", "owner", "owner_username", "seats", "expires_at", "seconds_left", "status", "is_live", "created_at"]
        read_only_fields = ["expires_at", "status", "owner"]

    def get_seconds_left(self, obj) -> int:
        return max(0, int((obj.expires_at - timezone.now()).total_seconds())) if obj.is_live else 0


class QuoteSerializer(serializers.ModelSerializer):
    package_title = serializers.CharField(source="departure.package.title", read_only=True)
    package_id = serializers.IntegerField(source="departure.package_id", read_only=True)
    destination_name = serializers.CharField(source="departure.package.destination.name", read_only=True)
    start_date = serializers.DateField(source="departure.start_date", read_only=True)
    owner_username = serializers.CharField(source="owner.username", read_only=True)
    owner_name = serializers.SerializerMethodField()
    owner_email = serializers.CharField(source="owner.email", read_only=True)
    owner_phone = serializers.CharField(source="owner.phone", read_only=True)
    hold_expires_at = serializers.DateTimeField(source="hold.expires_at", read_only=True, default=None)
    booking_id = serializers.SerializerMethodField()

    class Meta:
        model = Quote
        fields = [
            "id", "reference", "owner", "owner_username", "owner_name", "owner_email", "owner_phone", "departure", "package_id", "package_title", "destination_name",
            "start_date", "hold", "hold_expires_at", "seats", "unit_price", "subtotal", "discount_percent",
            "discount_amount", "tax_amount", "total", "valid_until", "status", "notes", "booking_id", "created_at",
        ]
        read_only_fields = fields

    def get_owner_name(self, obj) -> str:
        return obj.owner.get_full_name() or obj.owner.username

    def get_booking_id(self, obj) -> int | None:
        b = getattr(obj, "booking", None)
        return b.id if b else None


class QuoteCreateSerializer(serializers.Serializer):
    hold = serializers.IntegerField()
    notes = serializers.CharField(required=False, allow_blank=True, max_length=255)


class TravelerBookingSerializer(serializers.ModelSerializer):
    traveler_name = serializers.CharField(source="traveler.full_name", read_only=True)
    traveler_email = serializers.CharField(source="traveler.email", read_only=True)

    class Meta:
        model = TravelerBooking
        fields = ["id", "traveler", "traveler_name", "traveler_email", "is_lead"]


class PaymentSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source="booking.reference", read_only=True)
    method_label = serializers.CharField(source="get_method_display", read_only=True)

    class Meta:
        model = Payment
        fields = ["id", "reference", "booking", "booking_reference", "kind", "method", "method_label", "amount", "status", "failure_reason", "created_at"]
        read_only_fields = fields


class TravelDocumentSerializer(serializers.ModelSerializer):
    traveler_name = serializers.CharField(source="traveler.full_name", read_only=True)
    booking_reference = serializers.CharField(source="booking.reference", read_only=True)
    doc_type_label = serializers.CharField(source="get_doc_type_display", read_only=True)
    reviewed_by_username = serializers.CharField(source="reviewed_by.username", read_only=True, default=None)
    has_file = serializers.SerializerMethodField()

    class Meta:
        model = TravelDocument
        fields = [
            "id", "booking", "booking_reference", "traveler", "traveler_name", "doc_type", "doc_type_label", "status",
            "document_number", "expiry_date", "file", "has_file", "reviewer_notes", "reviewed_by_username", "updated_at",
        ]
        read_only_fields = ["booking", "traveler", "doc_type", "status", "reviewer_notes", "reviewed_by_username"]
        extra_kwargs = {"file": {"write_only": True, "required": False}}

    def get_has_file(self, obj) -> bool:
        return bool(obj.file)

    def validate_file(self, f):
        if not f:
            return f
        ext = f.name.rsplit(".", 1)[-1].lower() if "." in f.name else ""
        if ext not in settings.DOCUMENT_UPLOAD_EXTENSIONS:
            raise serializers.ValidationError(f"Allowed file types: {', '.join(settings.DOCUMENT_UPLOAD_EXTENSIONS)}.")
        if f.size > settings.DOCUMENT_UPLOAD_MAX_BYTES:
            raise serializers.ValidationError("File is larger than 5 MB.")
        head = f.read(8)
        f.seek(0)
        magic_ok = head.startswith(b"%PDF") or head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8")
        if not magic_ok:
            raise serializers.ValidationError("File content does not match an allowed PDF/PNG/JPEG type.")
        return f

    def validate_expiry_date(self, v):
        if v and v <= timezone.localdate():
            raise serializers.ValidationError("Document has already expired.")
        return v


class BookingSerializer(serializers.ModelSerializer):
    package_id = serializers.IntegerField(source="departure.package_id", read_only=True)
    package_title = serializers.CharField(source="departure.package.title", read_only=True)
    destination_name = serializers.CharField(source="departure.package.destination.name", read_only=True)
    start_date = serializers.DateField(source="departure.start_date", read_only=True)
    end_date = serializers.DateField(source="departure.end_date", read_only=True)
    owner_username = serializers.CharField(source="owner.username", read_only=True)
    agent_username = serializers.CharField(source="agent.username", read_only=True, default=None)
    quote_reference = serializers.CharField(source="quote.reference", read_only=True)
    balance_due = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    travelers = TravelerBookingSerializer(source="traveler_links", many=True, read_only=True)
    documents_summary = serializers.SerializerMethodField()
    itinerary_id = serializers.SerializerMethodField()
    itinerary_code = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id", "reference", "owner", "owner_username", "agent", "agent_username", "quote", "quote_reference",
            "departure", "package_id", "package_title", "destination_name", "start_date", "end_date", "seats",
            "is_group", "group_name", "contact_name", "contact_email", "contact_phone", "special_requests",
            "total_amount", "amount_paid", "balance_due", "payment_due_at", "status", "status_label", "payment_status",
            "confirmed_at", "cancelled_at", "cancellation_reason", "cancellation_fee", "refund_amount", "travelers",
            "documents_summary", "itinerary_id", "itinerary_code", "created_at", "updated_at",
        ]
        read_only_fields = [f for f in fields if f not in ("contact_name", "contact_email", "contact_phone", "special_requests", "group_name", "agent")]

    def get_documents_summary(self, obj) -> dict:
        docs = list(obj.documents.all())
        total = len(docs)
        verified = sum(1 for d in docs if d.status == TravelDocument.Status.VERIFIED)
        submitted = sum(1 for d in docs if d.status == TravelDocument.Status.SUBMITTED)
        return {"total": total, "verified": verified, "submitted": submitted, "missing": total - verified - submitted,
                "complete": total > 0 and verified == total}

    def get_itinerary_id(self, obj) -> int | None:
        it = getattr(obj, "itinerary", None)
        return it.id if it else None

    def get_itinerary_code(self, obj) -> str | None:
        it = getattr(obj, "itinerary", None)
        return it.confirmation_code if it else None

    def validate_agent(self, v):
        if v and v.role not in ("agent", "admin"):
            raise serializers.ValidationError("Assigned user must be a travel agent.")
        return v

    def validate(self, attrs):
        if self.instance and self.instance.status == Booking.Status.CANCELLED:
            raise serializers.ValidationError({"non_field_errors": ["Cancelled bookings cannot be edited."]})
        return attrs


class ReserveSerializer(serializers.Serializer):
    quote = serializers.IntegerField()
    traveler_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)
    contact_name = serializers.CharField(max_length=120)
    contact_email = serializers.EmailField()
    contact_phone = serializers.CharField(max_length=30, required=False, allow_blank=True)
    group_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    special_requests = serializers.CharField(required=False, allow_blank=True, default="")


class PaySerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=Payment.Method.choices)
    outcome = serializers.ChoiceField(choices=[("success", "Success"), ("fail", "Fail")], default="success")
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------
class SupplierSerializer(serializers.ModelSerializer):
    service_type_label = serializers.CharField(source="get_service_type_display", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True, default=None)
    active_assignments = serializers.IntegerField(read_only=True)

    class Meta:
        model = Supplier
        fields = ["id", "name", "service_type", "service_type_label", "contact_email", "phone", "country", "user", "username", "status", "active_assignments", "created_at"]

    def validate_user(self, u):
        if u and u.role != "supplier":
            raise serializers.ValidationError("Linked login must have the Supplier role.")
        return u


class SupplierAssignmentSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    supplier_type = serializers.CharField(source="supplier.get_service_type_display", read_only=True)
    package_title = serializers.CharField(source="departure.package.title", read_only=True)
    start_date = serializers.DateField(source="departure.start_date", read_only=True)
    seats_booked = serializers.IntegerField(source="departure.seats_booked", read_only=True)
    assigned_by_username = serializers.CharField(source="assigned_by.username", read_only=True, default=None)

    class Meta:
        model = SupplierAssignment
        fields = [
            "id", "departure", "package_title", "start_date", "seats_booked", "supplier", "supplier_name", "supplier_type",
            "service_description", "service_date", "cost", "status", "supplier_notes", "assigned_by_username", "created_at", "updated_at",
        ]
        read_only_fields = ["status", "supplier_notes"]

    def validate(self, attrs):
        supplier = attrs.get("supplier", getattr(self.instance, "supplier", None))
        departure = attrs.get("departure", getattr(self.instance, "departure", None))
        if supplier and supplier.status != Supplier.Status.ACTIVE:
            raise serializers.ValidationError({"supplier": "Supplier is suspended."})
        if departure and departure.status == Departure.Status.CANCELLED:
            raise serializers.ValidationError({"departure": "Departure is cancelled."})
        sd = attrs.get("service_date")
        if sd and departure and not (departure.start_date <= sd <= departure.end_date):
            raise serializers.ValidationError({"service_date": f"Service date must be within the trip ({departure.start_date} – {departure.end_date})."})
        return attrs


class AuditLogSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, default="system")

    class Meta:
        model = AuditLog
        fields = ["id", "actor", "actor_username", "action", "entity", "entity_id", "summary", "data", "ip_address", "created_at"]
