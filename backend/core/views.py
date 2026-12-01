from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Count, Min, Prefetch, Q, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from . import services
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
)
from .permissions import CatalogPermission, IsAdmin, IsAgentOrAdmin, SupplierDirectoryPermission, role
from .serializers import (
    AuditLogSerializer,
    BookingSerializer,
    CancellationPolicySerializer,
    CancelSerializer,
    DepartureSerializer,
    DestinationSerializer,
    ItineraryItemSerializer,
    ItinerarySerializer,
    MeSerializer,
    PackageDetailSerializer,
    PackageSerializer,
    PaySerializer,
    PaymentSerializer,
    QuoteCreateSerializer,
    QuoteSerializer,
    RegisterSerializer,
    ReserveSerializer,
    SeatHoldSerializer,
    SupplierAssignmentSerializer,
    SupplierSerializer,
    TravelDocumentSerializer,
    TravelerSerializer,
    UserAdminSerializer,
)

User = get_user_model()


def is_staff_role(user):
    return role(user) in ("agent", "admin")


class AuditedModelViewSet(viewsets.ModelViewSet):
    """ModelViewSet that writes audit records for create/update/delete."""

    def perform_create(self, serializer):
        obj = serializer.save(**self.extra_create_kwargs())
        services.audit(self.request.user, f"{obj.__class__.__name__.lower()}.created", obj, str(obj), request=self.request)

    def perform_update(self, serializer):
        changed = sorted(serializer.validated_data.keys())
        obj = serializer.save()
        services.audit(self.request.user, f"{obj.__class__.__name__.lower()}.updated", obj, f"{obj} ({', '.join(changed)})",
                       {"fields": changed}, request=self.request)

    def perform_destroy(self, instance):
        services.audit(self.request.user, f"{instance.__class__.__name__.lower()}.deleted", instance, str(instance), request=self.request)
        instance.delete()

    def extra_create_kwargs(self):
        return {}


# ---------------------------------------------------------------------------
# System / auth
# ---------------------------------------------------------------------------
@extend_schema(responses={200: dict})
@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        db = "ok"
    except Exception:  # pragma: no cover
        db = "unavailable"
    code = status.HTTP_200_OK if db == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
    return Response({"status": "ok" if db == "ok" else "degraded", "database": db, "vendor": connection.vendor,
                     "time": timezone.now()}, status=code)


class LoginView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        """Sign in with username OR email address."""
        ident = str(request.data.get("username") or "").strip()
        username = ident
        if "@" in ident:
            match = User.objects.filter(email__iexact=ident).first()
            if match:
                username = match.username
        serializer = self.get_serializer(data={"username": username, "password": request.data.get("password", "")})
        serializer.is_valid(raise_exception=True)
        user = serializer.user
        User.objects.filter(pk=user.pk).update(last_login=timezone.now())
        services.audit(user, "auth.login", user, f"{user.username} signed in", request=request)
        return Response({**serializer.validated_data, "user": MeSerializer(user).data})


class LogoutView(APIView):
    @extend_schema(request={"application/json": {"type": "object", "properties": {"refresh": {"type": "string"}}}}, responses={205: None})
    def post(self, request):
        token = request.data.get("refresh")
        if not token:
            raise ValidationError({"refresh": "Refresh token is required."})
        try:
            RefreshToken(token).blacklist()
        except TokenError:
            raise ValidationError({"refresh": "Token is invalid or already logged out."})
        services.audit(request.user, "auth.logout", request.user, f"{request.user.username} signed out", request=request)
        return Response(status=status.HTTP_205_RESET_CONTENT)


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=RegisterSerializer, responses={201: MeSerializer})
    def post(self, request):
        ser = RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = ser.save()
        services.audit(user, "auth.registered", user, f"{user.username} registered", request=request)
        return Response(MeSerializer(user).data, status=status.HTTP_201_CREATED)


class MeView(APIView):
    @extend_schema(responses=MeSerializer)
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    @extend_schema(request=MeSerializer, responses=MeSerializer)
    def patch(self, request):
        ser = MeSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


class UserViewSet(AuditedModelViewSet):
    queryset = User.objects.all().order_by("username")
    serializer_class = UserAdminSerializer
    permission_classes = [IsAdmin]
    filterset_fields = ["role", "is_active"]
    search_fields = ["username", "email", "first_name", "last_name"]
    ordering_fields = ["username", "date_joined", "last_login"]

    def perform_destroy(self, instance):
        if instance == self.request.user:
            raise ValidationError({"detail": "You cannot delete your own account."})
        instance.is_active = False  # soft-delete: keep audit history intact
        instance.save(update_fields=["is_active"])
        services.audit(self.request.user, "user.deactivated", instance, instance.username, request=self.request)


class CustomerViewSet(viewsets.ReadOnlyModelViewSet):
    """Traveler accounts an agent can book for (read-only, agents/admins)."""

    serializer_class = UserAdminSerializer
    permission_classes = [IsAgentOrAdmin]
    search_fields = ["username", "email", "first_name", "last_name"]
    ordering_fields = ["username", "last_name"]

    def get_queryset(self):
        return User.objects.filter(role="traveler", is_active=True).order_by("first_name", "last_name")


# ---------------------------------------------------------------------------
# Catalog: F01 destinations, F02 packages, F03 departures, policies
# ---------------------------------------------------------------------------
class DestinationViewSet(AuditedModelViewSet):
    serializer_class = DestinationSerializer
    permission_classes = [CatalogPermission]
    filterset_fields = ["status", "country", "region"]
    search_fields = ["name", "country", "region", "description"]
    ordering_fields = ["name", "country", "created_at", "min_price"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Destination.objects.none()
        qs = Destination.objects.annotate(
            package_count=Count("packages", distinct=True),
            published_package_count=Count("packages", filter=Q(packages__status="published"), distinct=True),
            min_price=Min("packages__base_price", filter=Q(packages__status="published")),
        )
        if not is_staff_role(self.request.user):
            qs = qs.filter(status=Destination.Status.ACTIVE)
        return qs.order_by("name")

    def extra_create_kwargs(self):
        return {"created_by": self.request.user}

    def perform_destroy(self, instance):
        if instance.packages.exists():
            raise ValidationError({"detail": "Destination has packages. Set it to inactive instead of deleting."})
        super().perform_destroy(instance)

    def perform_update(self, serializer):
        before = serializer.instance.status
        super().perform_update(serializer)
        obj = serializer.instance
        if before == "active" and obj.status == "inactive":
            # Effect on related records: unpublish its packages.
            n = obj.packages.filter(status="published").update(status="draft")
            if n:
                services.audit(self.request.user, "package.unpublished", obj, f"{n} package(s) unpublished (destination inactive)", request=self.request)


class CancellationPolicyViewSet(AuditedModelViewSet):
    queryset = CancellationPolicy.objects.all()
    serializer_class = CancellationPolicySerializer
    search_fields = ["name"]

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [IsAuthenticated()]
        return [IsAdmin()]

    def perform_destroy(self, instance):
        if instance.packages.exists():
            raise ValidationError({"detail": "Policy is used by packages and cannot be deleted."})
        super().perform_destroy(instance)


class PackageViewSet(AuditedModelViewSet):
    permission_classes = [CatalogPermission]
    filterset_fields = {"destination": ["exact"], "status": ["exact"], "category": ["exact"],
                        "duration_days": ["gte", "lte"], "base_price": ["gte", "lte"]}
    search_fields = ["title", "code", "summary", "destination__name", "destination__country", "category"]
    ordering_fields = ["title", "base_price", "duration_days", "created_at"]

    def get_serializer_class(self):
        return PackageDetailSerializer if self.action == "retrieve" else PackageSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Package.objects.none()
        qs = Package.objects.select_related("destination", "cancellation_policy").prefetch_related(
            Prefetch("departures", queryset=Departure.objects.prefetch_related("holds"))
        )
        if not is_staff_role(self.request.user):
            qs = qs.filter(status=Package.Status.PUBLISHED, destination__status=Destination.Status.ACTIVE)
        return qs.order_by("title")

    def extra_create_kwargs(self):
        return {"created_by": self.request.user}

    def perform_destroy(self, instance):
        if Booking.objects.filter(departure__package=instance).exists():
            raise ValidationError({"detail": "Package has bookings. Archive it instead of deleting."})
        super().perform_destroy(instance)


class DepartureViewSet(AuditedModelViewSet):
    serializer_class = DepartureSerializer
    permission_classes = [CatalogPermission]
    filterset_fields = {"package": ["exact"], "status": ["exact"], "start_date": ["gte", "lte", "exact"],
                        "package__destination": ["exact"]}
    search_fields = ["package__title", "package__code", "package__destination__name", "notes"]
    ordering_fields = ["start_date", "capacity", "seats_booked"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Departure.objects.none()
        qs = Departure.objects.select_related("package__destination").prefetch_related("holds", "supplier_assignments")
        r = role(self.request.user)
        if r == "supplier":
            sp = getattr(self.request.user, "supplier_profile", None)
            return qs.filter(supplier_assignments__supplier=sp).distinct().order_by("start_date")
        if r not in ("agent", "admin"):
            qs = qs.filter(package__status="published")
        return qs.order_by("start_date")

    def list(self, request, *args, **kwargs):
        services.expire_stale_records()
        return super().list(request, *args, **kwargs)

    def perform_destroy(self, instance):
        if instance.bookings.exists():
            raise ValidationError({"detail": "Departure has bookings. Cancel it instead."})
        super().perform_destroy(instance)

    @extend_schema(request=None, responses=DepartureSerializer)
    @action(detail=True, methods=["get"], permission_classes=[IsAuthenticated])
    def availability(self, request, pk=None):
        """Step 3 (read): live seat availability for a departure."""
        services.expire_stale_records()
        dep = self.get_object()
        seats = request.query_params.get("seats")
        data = DepartureSerializer(dep).data
        if seats:
            try:
                wanted = int(seats)
            except ValueError:
                raise ValidationError({"seats": "Enter a whole number."})
            data["requested_seats"] = wanted
            data["can_book"] = dep.status == "open" and wanted <= dep.available_seats()
        return Response(data)

    @extend_schema(request=None, responses=DepartureSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAgentOrAdmin])
    def cancel(self, request, pk=None):
        dep = self.get_object()
        if dep.status == Departure.Status.CANCELLED:
            raise ValidationError({"detail": "Departure is already cancelled."})
        dep = services.cancel_departure(request.user, dep, request=request)
        return Response(DepartureSerializer(dep).data)

    @extend_schema(request=None, responses=BookingSerializer(many=True))
    @action(detail=True, methods=["get"], permission_classes=[IsAgentOrAdmin])
    def manifest(self, request, pk=None):
        dep = self.get_object()
        qs = dep.bookings.exclude(status="cancelled").prefetch_related("traveler_links__traveler", "documents")
        return Response(BookingSerializer(qs, many=True).data)


# ---------------------------------------------------------------------------
# F04 Traveler profiles
# ---------------------------------------------------------------------------
class TravelerViewSet(AuditedModelViewSet):
    serializer_class = TravelerSerializer
    filterset_fields = ["nationality", "owner"]
    search_fields = ["first_name", "last_name", "email", "passport_number", "nationality"]
    ordering_fields = ["last_name", "created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Traveler.objects.none()
        qs = Traveler.objects.select_related("owner").annotate(booking_count=Count("booking_links", distinct=True))
        r = role(self.request.user)
        if r in ("agent", "admin"):
            return qs.order_by("last_name", "first_name")
        if r == "supplier":
            return qs.none()
        return qs.filter(owner=self.request.user).order_by("last_name", "first_name")

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if role(request.user) == "supplier":
            raise PermissionDenied("Suppliers cannot access traveler profiles.")

    def extra_create_kwargs(self):
        owner = self.request.user
        owner_id = self.request.data.get("owner")
        if owner_id and is_staff_role(self.request.user):
            owner = User.objects.filter(pk=owner_id).first() or owner
        return {"owner": owner}

    def perform_destroy(self, instance):
        if instance.booking_links.exclude(booking__status="cancelled").exists():
            raise ValidationError({"detail": "Traveler is on an active booking and cannot be deleted."})
        super().perform_destroy(instance)


# ---------------------------------------------------------------------------
# Workflow: holds (step 3), quotes (step 4), bookings (5-7)
# ---------------------------------------------------------------------------
class SeatHoldViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = SeatHoldSerializer
    filterset_fields = ["status", "departure"]
    ordering_fields = ["created_at", "expires_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SeatHold.objects.none()
        qs = SeatHold.objects.select_related("departure__package__destination")
        if is_staff_role(self.request.user):
            return qs
        return qs.filter(owner=self.request.user)

    def create(self, request, *args, **kwargs):
        """Step 3: check seats and place a temporary hold."""
        hold = services.create_hold(request.user, request.data.get("departure"), request.data.get("seats"), request=request,
                                    on_behalf_of=request.data.get("on_behalf_of"))
        return Response(SeatHoldSerializer(hold).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=SeatHoldSerializer)
    @action(detail=True, methods=["post"])
    def release(self, request, pk=None):
        hold = self.get_object()
        if hold.owner_id != request.user.id and not is_staff_role(request.user):
            raise PermissionDenied("Not your hold.")
        services.release_hold(request.user, hold, request=request)
        hold.refresh_from_db()
        return Response(SeatHoldSerializer(hold).data)


class QuoteViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = QuoteSerializer
    filterset_fields = ["status", "departure", "owner"]
    search_fields = ["reference", "departure__package__title", "owner__username"]
    ordering_fields = ["created_at", "total"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Quote.objects.none()
        qs = Quote.objects.select_related("departure__package__destination", "owner", "hold").prefetch_related("booking")
        if is_staff_role(self.request.user):
            return qs
        return qs.filter(owner=self.request.user)

    def list(self, request, *args, **kwargs):
        services.expire_stale_records()
        return super().list(request, *args, **kwargs)

    @extend_schema(request=QuoteCreateSerializer, responses={201: QuoteSerializer})
    def create(self, request, *args, **kwargs):
        """Step 4: price a live seat hold."""
        ser = QuoteCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        quote = services.create_quote(request.user, ser.validated_data["hold"], ser.validated_data.get("notes", ""), request=request)
        return Response(QuoteSerializer(quote).data, status=status.HTTP_201_CREATED)


class BookingViewSet(AuditedModelViewSet):
    serializer_class = BookingSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = {"status": ["exact"], "payment_status": ["exact"], "is_group": ["exact"],
                        "departure": ["exact"], "departure__package": ["exact"], "departure__start_date": ["gte", "lte"],
                        "agent": ["exact"]}
    search_fields = ["reference", "contact_name", "contact_email", "group_name", "departure__package__title",
                     "departure__package__destination__name", "traveler_links__traveler__last_name"]
    ordering_fields = ["created_at", "total_amount", "departure__start_date", "status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        qs = Booking.objects.select_related(
            "owner", "agent", "quote", "departure__package__destination", "departure__package__cancellation_policy"
        ).prefetch_related("traveler_links__traveler", "documents", "itinerary")
        r = role(self.request.user)
        if r in ("agent", "admin"):
            return qs.distinct()
        if r == "supplier":
            raise PermissionDenied("Suppliers cannot access bookings.")
        return qs.filter(owner=self.request.user).distinct()

    def list(self, request, *args, **kwargs):
        services.expire_stale_records()
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        """Step 5: reserve a quote -> booking (supports group reservations)."""
        ser = ReserveSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        booking = services.reserve_quote(
            request.user, d["quote"], d["traveler_ids"],
            {"name": d["contact_name"], "email": d["contact_email"], "phone": d.get("contact_phone", "")},
            group_name=d.get("group_name", ""), special_requests=d.get("special_requests", ""), request=request,
        )
        return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        if "agent" in request.data and not is_staff_role(request.user):
            raise PermissionDenied("Only agents can reassign bookings.")
        return super().partial_update(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        return self.partial_update(request, *args, **kwargs)

    @extend_schema(request=PaySerializer, responses={201: PaymentSerializer})
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        """Step 6: simulated payment; success triggers step 7 (itinerary confirmation)."""
        booking = self.get_object()
        ser = PaySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        payment = services.simulate_payment(request.user, booking.pk, ser.validated_data["method"],
                                            ser.validated_data["outcome"], ser.validated_data.get("amount"), request=request)
        booking.refresh_from_db()
        code = status.HTTP_201_CREATED if payment.status == Payment.Status.SUCCEEDED else status.HTTP_402_PAYMENT_REQUIRED
        return Response({"payment": PaymentSerializer(payment).data, "booking": BookingSerializer(booking).data}, status=code)

    @extend_schema(request=None, responses=dict)
    @action(detail=True, methods=["get"], url_path="cancellation-quote")
    def cancellation_quote(self, request, pk=None):
        booking = self.get_object()
        if booking.status not in ("reserved", "confirmed"):
            raise ValidationError({"detail": "This booking cannot be cancelled."})
        return Response(services.cancellation_preview(booking))

    @extend_schema(request=CancelSerializer, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = self.get_object()
        ser = CancelSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        booking = services.cancel_booking(request.user, booking.pk, ser.validated_data["reason"], request=request)
        return Response(BookingSerializer(Booking.objects.get(pk=booking.pk)).data)

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAgentOrAdmin])
    def complete(self, request, pk=None):
        booking = self.get_object()
        if booking.status != "confirmed":
            raise ValidationError({"detail": "Only confirmed bookings can be completed."})
        if booking.departure.end_date >= timezone.localdate():
            raise ValidationError({"detail": "The trip has not finished yet."})
        booking.status = Booking.Status.COMPLETED
        booking.save(update_fields=["status", "updated_at"])
        services.audit(request.user, "booking.completed", booking, booking.reference, request=request)
        return Response(BookingSerializer(booking).data)


class PaymentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PaymentSerializer
    filterset_fields = ["status", "method", "kind", "booking"]
    search_fields = ["reference", "booking__reference"]
    ordering_fields = ["created_at", "amount"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Payment.objects.none()
        qs = Payment.objects.select_related("booking")
        if is_staff_role(self.request.user):
            return qs
        return qs.filter(booking__owner=self.request.user)


# ---------------------------------------------------------------------------
# F12 Travel documents
# ---------------------------------------------------------------------------
class TravelDocumentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = TravelDocumentSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "patch", "post", "head", "options"]
    filterset_fields = ["status", "doc_type", "booking", "traveler"]
    search_fields = ["booking__reference", "traveler__last_name", "traveler__first_name", "document_number"]
    ordering_fields = ["updated_at", "status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TravelDocument.objects.none()
        qs = TravelDocument.objects.select_related("booking", "traveler", "reviewed_by")
        if is_staff_role(self.request.user):
            return qs
        return qs.filter(booking__owner=self.request.user)

    def perform_update(self, serializer):
        doc = serializer.instance
        if doc.booking.status == "cancelled":
            raise ValidationError({"detail": "Booking is cancelled."})
        doc = serializer.save(status=TravelDocument.Status.SUBMITTED, reviewer_notes="", reviewed_by=None)
        services.audit(self.request.user, "document.submitted", doc, f"{doc.get_doc_type_display()} for {doc.traveler}", request=self.request)

    @extend_schema(request={"application/json": {"type": "object", "properties": {"decision": {"type": "string", "enum": ["verified", "rejected"]}, "notes": {"type": "string"}}}}, responses=TravelDocumentSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAgentOrAdmin])
    def review(self, request, pk=None):
        doc = self.get_object()
        decision = request.data.get("decision")
        if decision not in ("verified", "rejected"):
            raise ValidationError({"decision": "Choose verified or rejected."})
        notes = (request.data.get("notes") or "").strip()
        if decision == "rejected" and not notes:
            raise ValidationError({"notes": "Explain why the document is rejected."})
        if decision == "verified" and doc.status == TravelDocument.Status.MISSING:
            raise ValidationError({"decision": "Nothing has been submitted yet."})
        doc.status = decision
        doc.reviewer_notes = notes[:255]
        doc.reviewed_by = request.user
        doc.save()
        services.audit(request.user, f"document.{decision}", doc, f"{doc.get_doc_type_display()} for {doc.traveler}", request=request)
        return Response(TravelDocumentSerializer(doc).data)


# ---------------------------------------------------------------------------
# F07 Itinerary builder
# ---------------------------------------------------------------------------
class ItineraryViewSet(AuditedModelViewSet):
    serializer_class = ItinerarySerializer
    filterset_fields = ["status", "package", "booking"]
    search_fields = ["title", "confirmation_code", "package__title", "booking__reference"]
    ordering_fields = ["created_at", "updated_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Itinerary.objects.none()
        qs = Itinerary.objects.select_related("package__destination", "booking__departure").prefetch_related("items__supplier")
        r = role(self.request.user)
        template = self.request.query_params.get("template")
        if template in ("1", "true"):
            qs = qs.filter(booking__isnull=True)
        elif template in ("0", "false"):
            qs = qs.filter(booking__isnull=False)
        if r in ("agent", "admin"):
            return qs
        if r == "supplier":
            sp = getattr(self.request.user, "supplier_profile", None)
            return qs.filter(items__supplier=sp).distinct()
        return qs.filter(Q(booking__owner=self.request.user) | Q(booking__isnull=True, status="published")).distinct()

    def get_permissions(self):
        if self.request.method not in ("GET", "HEAD", "OPTIONS"):
            return [IsAgentOrAdmin()]
        return [IsAuthenticated()]

    def perform_update(self, serializer):
        if serializer.instance.booking_id:
            raise ValidationError({"detail": "Booking itineraries are confirmed copies and cannot be edited."})
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        if instance.booking_id:
            raise ValidationError({"detail": "Booking itineraries cannot be deleted."})
        super().perform_destroy(instance)


class ItineraryItemViewSet(AuditedModelViewSet):
    serializer_class = ItineraryItemSerializer
    filterset_fields = ["itinerary", "day_number", "kind", "supplier"]
    search_fields = ["title", "location"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ItineraryItem.objects.none()
        return ItineraryItem.objects.select_related("itinerary__package", "supplier")

    def get_permissions(self):
        return [IsAgentOrAdmin()]

    def perform_destroy(self, instance):
        if instance.itinerary.booking_id:
            raise ValidationError({"detail": "Confirmed itinerary items cannot be deleted."})
        super().perform_destroy(instance)


# ---------------------------------------------------------------------------
# F08 Suppliers & assignments
# ---------------------------------------------------------------------------
class SupplierViewSet(AuditedModelViewSet):
    serializer_class = SupplierSerializer
    permission_classes = [SupplierDirectoryPermission]
    filterset_fields = ["service_type", "status", "country"]
    search_fields = ["name", "contact_email", "country"]
    ordering_fields = ["name", "created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Supplier.objects.none()
        qs = Supplier.objects.select_related("user").annotate(
            active_assignments=Count("assignments", filter=Q(assignments__status__in=["requested", "confirmed"]))
        )
        if role(self.request.user) == "supplier":
            return qs.filter(user=self.request.user)
        return qs.order_by("name")

    def perform_destroy(self, instance):
        if instance.assignments.exists():
            raise ValidationError({"detail": "Supplier has assignments. Suspend it instead."})
        super().perform_destroy(instance)


class SupplierAssignmentViewSet(AuditedModelViewSet):
    serializer_class = SupplierAssignmentSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = {"status": ["exact"], "supplier": ["exact"], "departure": ["exact"], "departure__start_date": ["gte", "lte"]}
    search_fields = ["supplier__name", "service_description", "departure__package__title"]
    ordering_fields = ["departure__start_date", "created_at", "cost"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SupplierAssignment.objects.none()
        qs = SupplierAssignment.objects.select_related("supplier", "departure__package", "assigned_by")
        r = role(self.request.user)
        if r in ("agent", "admin"):
            return qs
        if r == "supplier":
            return qs.filter(supplier__user=self.request.user)
        raise PermissionDenied("Travelers cannot view supplier assignments.")

    def get_permissions(self):
        if self.action in ("create", "partial_update", "update", "cancel"):
            return [IsAgentOrAdmin()]
        return [IsAuthenticated()]

    def extra_create_kwargs(self):
        return {"assigned_by": self.request.user}

    @extend_schema(request={"application/json": {"type": "object", "properties": {"decision": {"type": "string", "enum": ["confirmed", "declined"]}, "notes": {"type": "string"}}}}, responses=SupplierAssignmentSerializer)
    @action(detail=True, methods=["post"])
    def respond(self, request, pk=None):
        """Supplier confirms or declines an assignment."""
        a = self.get_object()
        if role(request.user) == "supplier" and a.supplier.user_id != request.user.id:
            raise PermissionDenied("This assignment belongs to another supplier.")
        if role(request.user) not in ("supplier", "admin"):
            raise PermissionDenied("Only the supplier can respond to this request.")
        decision = request.data.get("decision")
        if decision not in ("confirmed", "declined"):
            raise ValidationError({"decision": "Choose confirmed or declined."})
        if a.status not in ("requested", "confirmed"):
            raise ValidationError({"decision": f"Assignment is {a.status}."})
        a.status = decision
        a.supplier_notes = (request.data.get("notes") or "")[:255]
        a.save()
        services.audit(request.user, f"assignment.{decision}", a, f"{a.supplier} {decision} {a.service_description}", request=request)
        return Response(SupplierAssignmentSerializer(a).data)

    @extend_schema(request=None, responses=SupplierAssignmentSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        a = self.get_object()
        if a.status == "cancelled":
            raise ValidationError({"detail": "Already cancelled."})
        a.status = SupplierAssignment.Status.CANCELLED
        a.save()
        services.audit(request.user, "assignment.cancelled", a, str(a.service_description), request=request)
        return Response(SupplierAssignmentSerializer(a).data)


# ---------------------------------------------------------------------------
# Reports & audit
# ---------------------------------------------------------------------------
class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related("actor")
    serializer_class = AuditLogSerializer
    permission_classes = [IsAgentOrAdmin]
    filterset_fields = ["action", "entity", "actor"]
    search_fields = ["action", "entity", "summary", "actor__username"]
    ordering_fields = ["created_at"]


class ReportsView(APIView):
    """Dashboard/report data. Travelers see their own figures; suppliers see
    their assignments; agents/admins see the whole business."""

    @extend_schema(responses=dict)
    def get(self, request):
        services.expire_stale_records()
        r = role(request.user)
        today = timezone.localdate()
        if r == "supplier":
            qs = SupplierAssignment.objects.filter(supplier__user=request.user)
            by_status = {row["status"]: row["n"] for row in qs.values("status").annotate(n=Count("id"))}
            return Response({
                "scope": "supplier",
                "assignments_by_status": by_status,
                "upcoming_services": qs.filter(departure__start_date__gte=today).exclude(status__in=["declined", "cancelled"]).count(),
                "confirmed_value": str(qs.filter(status="confirmed").aggregate(s=Sum("cost"))["s"] or 0),
            })

        bookings = Booking.objects.all() if r in ("agent", "admin") else Booking.objects.filter(owner=request.user)
        # Filters: ?from=YYYY-MM-DD&to=YYYY-MM-DD (booking date) and ?destination=<id>
        from datetime import date as _date

        def parse(name):
            raw = request.query_params.get(name)
            if not raw:
                return None
            try:
                return _date.fromisoformat(raw)
            except ValueError:
                raise ValidationError({name: "Use the date format YYYY-MM-DD."})

        date_from, date_to = parse("from"), parse("to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"from": "Start date must be before the end date."})
        if date_from:
            bookings = bookings.filter(created_at__date__gte=date_from)
        if date_to:
            bookings = bookings.filter(created_at__date__lte=date_to)
        dest = request.query_params.get("destination")
        if dest:
            bookings = bookings.filter(departure__package__destination_id=dest)
        payments = Payment.objects.filter(booking__in=bookings, status="succeeded")
        charged = payments.filter(kind="charge").aggregate(s=Sum("amount"))["s"] or Decimal("0")
        refunded = payments.filter(kind="refund").aggregate(s=Sum("amount"))["s"] or Decimal("0")
        by_status = {row["status"]: row["n"] for row in bookings.values("status").annotate(n=Count("id"))}
        chart_to = date_to or today
        chart_from = max(date_from or (chart_to - timedelta(days=29)), chart_to - timedelta(days=91))
        daily = (
            bookings.filter(created_at__date__gte=chart_from, created_at__date__lte=chart_to)
            .values("created_at__date").annotate(n=Count("id"), revenue=Sum("total_amount")).order_by("created_at__date")
        )
        top_dest = (
            bookings.exclude(status="cancelled")
            .values("departure__package__destination__name")
            .annotate(bookings=Count("id"), seats=Sum("seats"), revenue=Sum("total_amount"))
            .order_by("-revenue")[:6]
        )
        data = {
            "scope": "business" if r in ("agent", "admin") else "personal",
            "filters": {"from": date_from, "to": date_to, "destination": dest or None,
                        "chart_from": chart_from, "chart_to": chart_to},
            "totals": {
                "bookings": bookings.count(),
                "confirmed": by_status.get("confirmed", 0),
                "reserved": by_status.get("reserved", 0),
                "cancelled": by_status.get("cancelled", 0),
                "completed": by_status.get("completed", 0),
                "group_bookings": bookings.filter(is_group=True).count(),
                "seats_sold": bookings.filter(status__in=["confirmed", "completed"]).aggregate(s=Sum("seats"))["s"] or 0,
                "revenue_collected": str(charged),
                "refunds_paid": str(refunded),
                "net_revenue": str(charged - refunded),
                "cancellation_fees": str(bookings.filter(status="cancelled").aggregate(s=Sum("cancellation_fee"))["s"] or 0),
                "outstanding_balance": str(
                    (bookings.filter(status="reserved").aggregate(s=Sum("total_amount"))["s"] or 0)
                ),
                "documents_pending_review": TravelDocument.objects.filter(booking__in=bookings, status="submitted").count(),
                "documents_missing": TravelDocument.objects.filter(booking__in=bookings, status__in=["missing", "rejected"]).exclude(booking__status="cancelled").count(),
                "travelers": Traveler.objects.count() if r in ("agent", "admin") else Traveler.objects.filter(owner=request.user).count(),
            },
            "bookings_by_status": by_status,
            "daily_bookings": [{"date": row["created_at__date"], "count": row["n"], "revenue": str(row["revenue"] or 0)} for row in daily],
            "top_destinations": [
                {"destination": row["departure__package__destination__name"], "bookings": row["bookings"], "seats": row["seats"], "revenue": str(row["revenue"] or 0)}
                for row in top_dest
            ],
        }
        if r in ("agent", "admin"):
            upcoming = Departure.objects.filter(start_date__gte=today).exclude(status="cancelled")
            if dest:
                upcoming = upcoming.filter(package__destination_id=dest)
            upcoming = upcoming.select_related("package").prefetch_related("holds").order_by("start_date")[:12]
            data["occupancy"] = [
                {"id": d.id, "package": d.package.title, "code": d.package.code, "start_date": d.start_date, "capacity": d.capacity,
                 "booked": d.seats_booked, "held": d.active_held_seats(), "available": d.available_seats(),
                 "occupancy_percent": round(100 * d.seats_booked / d.capacity) if d.capacity else 0}
                for d in upcoming
            ]
            data["catalog"] = {
                "destinations": Destination.objects.filter(status="active").count(),
                "packages_published": Package.objects.filter(status="published").count(),
                "departures_open": Departure.objects.filter(status="open", start_date__gt=today).count(),
                "active_holds": SeatHold.objects.filter(status="active", expires_at__gt=timezone.now()).count(),
                "quotes_issued": Quote.objects.filter(status="issued").count(),
                "supplier_requests_pending": SupplierAssignment.objects.filter(status="requested").count(),
            }
        return Response(data)
