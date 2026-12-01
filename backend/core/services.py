"""
Business workflow for OmniTourism. Every state transition lives here, runs in
a transaction with row locks on the Departure (capacity) and writes an audit
record. Views stay thin and call these functions.

Workflow: search destination -> select package -> check seats (hold) ->
quote -> reserve -> simulated payment -> itinerary confirmation.
"""
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import (
    AuditLog,
    Booking,
    Departure,
    Itinerary,
    ItineraryItem,
    Payment,
    Quote,
    SeatHold,
    SupplierAssignment,
    TravelDocument,
    Traveler,
    TravelerBooking,
    make_ref,
)

CENT = Decimal("0.01")


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def client_ip(request):
    if request is None:
        return None
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    return (fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR")) or None


def audit(actor, action, obj, summary="", data=None, request=None):
    AuditLog.objects.create(
        actor=actor if (actor and actor.is_authenticated) else None,
        action=action,
        entity=obj.__class__.__name__,
        entity_id=str(getattr(obj, "pk", "")),
        summary=summary[:255],
        data=data or {},
        ip_address=client_ip(request),
    )


# ---------------------------------------------------------------------------
# Housekeeping: expire stale holds / quotes / unpaid reservations
# ---------------------------------------------------------------------------
def expire_stale_records():
    """Idempotent cleanup; called lazily by the API and by the
    `expire_holds` management command (cron)."""
    now = timezone.now()
    expired_holds = SeatHold.objects.filter(status=SeatHold.Status.ACTIVE, expires_at__lte=now)
    n_holds = expired_holds.update(status=SeatHold.Status.EXPIRED)
    Quote.objects.filter(status=Quote.Status.ISSUED, valid_until__lte=now).update(status=Quote.Status.EXPIRED)
    n_bookings = 0
    for booking_id in Booking.objects.filter(
        status=Booking.Status.RESERVED, payment_due_at__lte=now
    ).values_list("id", flat=True):
        with transaction.atomic():
            booking = Booking.objects.select_for_update(of=("self",)).get(pk=booking_id)
            if booking.status != Booking.Status.RESERVED:
                continue
            dep = Departure.objects.select_for_update(of=("self",)).get(pk=booking.departure_id)
            dep.seats_booked = max(0, dep.seats_booked - booking.seats)
            dep.save(update_fields=["seats_booked", "updated_at"])
            booking.status = Booking.Status.CANCELLED
            booking.cancelled_at = now
            booking.cancellation_reason = "Automatically cancelled: payment deadline passed."
            booking.save()
            audit(None, "booking.auto_cancelled", booking, f"{booking.reference} payment deadline passed")
            n_bookings += 1
    return {"holds_expired": n_holds, "bookings_auto_cancelled": n_bookings}


# ---------------------------------------------------------------------------
# Step 3: check seats & hold inventory
# ---------------------------------------------------------------------------
def _assert_bookable(dep):
    if dep.status != Departure.Status.OPEN:
        raise ValidationError({"departure": f"This departure is {dep.get_status_display().lower()} and cannot be booked."})
    if dep.package.status != dep.package.Status.PUBLISHED:
        raise ValidationError({"departure": "This package is not published."})
    if dep.start_date <= timezone.localdate():
        raise ValidationError({"departure": "This departure has already started."})


def resolve_customer(actor, on_behalf_of):
    """Agents/admins may book for a traveler account; everyone else books for themselves."""
    if on_behalf_of in (None, "", actor.id, str(actor.id)):
        return actor
    if not actor.is_agent_or_admin:
        raise PermissionDenied("Only travel agents can book on behalf of another traveler.")
    from .models import User

    try:
        customer = User.objects.get(pk=int(on_behalf_of), is_active=True)
    except (User.DoesNotExist, TypeError, ValueError):
        raise ValidationError({"on_behalf_of": "Customer account not found."})
    if customer.role != User.Role.TRAVELER:
        raise ValidationError({"on_behalf_of": "Bookings can only be made for traveler accounts."})
    return customer


@transaction.atomic
def create_hold(user, departure_id, seats, request=None, on_behalf_of=None):
    expire_stale_records()
    customer = resolve_customer(user, on_behalf_of)
    try:
        seats = int(seats)
    except (TypeError, ValueError):
        raise ValidationError({"seats": "Enter a whole number of seats."})
    if seats < 1:
        raise ValidationError({"seats": "At least 1 seat is required."})
    if seats > 40:
        raise ValidationError({"seats": "Maximum 40 seats per reservation. Contact an agent for larger groups."})
    dep = Departure.objects.select_for_update(of=("self",)).select_related("package").filter(pk=departure_id).first()
    if dep is None:
        raise ValidationError({"departure": "Departure not found."})
    _assert_bookable(dep)
    # A user keeps at most one live hold per departure: release the old one.
    SeatHold.objects.filter(owner=customer, departure=dep, status=SeatHold.Status.ACTIVE).update(status=SeatHold.Status.RELEASED)
    available = dep.available_seats()
    if seats > available:
        raise ValidationError({"seats": f"Only {available} seat(s) available on {dep.start_date:%d %b %Y}."})
    hold = SeatHold.objects.create(
        departure=dep,
        owner=customer,
        seats=seats,
        expires_at=timezone.now() + timedelta(minutes=settings.SEAT_HOLD_MINUTES),
    )
    who = "" if customer == user else f" for {customer.username}"
    audit(user, "hold.created", hold, f"Held {seats} seat(s) on {dep}{who}", {"departure": dep.pk, "seats": seats, "customer": customer.pk}, request)
    return hold


@transaction.atomic
def release_hold(user, hold, request=None):
    if hold.status != SeatHold.Status.ACTIVE:
        raise ValidationError({"detail": "This hold is no longer active."})
    hold.status = SeatHold.Status.RELEASED
    hold.save(update_fields=["status", "updated_at"])
    Quote.objects.filter(hold=hold, status=Quote.Status.ISSUED).update(status=Quote.Status.CANCELLED)
    audit(user, "hold.released", hold, f"Released hold #{hold.pk}", request=request)
    return hold


# ---------------------------------------------------------------------------
# Step 4: quote
# ---------------------------------------------------------------------------
def price_breakdown(unit_price, seats):
    unit_price = money(unit_price)
    subtotal = money(unit_price * seats)
    discount_percent = Decimal(settings.GROUP_DISCOUNT_PERCENT) if seats >= settings.GROUP_MIN_SEATS else Decimal("0")
    discount_amount = money(subtotal * discount_percent / 100)
    tax_amount = money((subtotal - discount_amount) * Decimal(settings.TAX_PERCENT) / 100)
    total = money(subtotal - discount_amount + tax_amount)
    return {
        "unit_price": unit_price,
        "subtotal": subtotal,
        "discount_percent": discount_percent,
        "discount_amount": discount_amount,
        "tax_amount": tax_amount,
        "total": total,
    }


@transaction.atomic
def create_quote(user, hold_id, notes="", request=None):
    expire_stale_records()
    hold = SeatHold.objects.select_for_update(of=("self",)).select_related("departure__package").filter(pk=hold_id).first()
    if hold is None:
        raise ValidationError({"hold": "Seat hold not found."})
    if hold.owner_id != user.id and not user.is_agent_or_admin:
        raise PermissionDenied("You can only quote your own seat holds.")
    if not hold.is_live:
        raise ValidationError({"hold": "This seat hold has expired. Please check seats again."})
    existing = Quote.objects.filter(hold=hold).first()
    if existing and existing.status == Quote.Status.ISSUED:
        return existing
    dep = hold.departure
    pb = price_breakdown(dep.unit_price, hold.seats)
    quote = Quote.objects.create(
        owner=hold.owner,
        departure=dep,
        hold=hold,
        seats=hold.seats,
        valid_until=hold.expires_at,
        notes=notes[:255],
        **pb,
    )
    audit(user, "quote.issued", quote, f"Quote {quote.reference} total {quote.total}", {"total": str(quote.total)}, request)
    return quote


# ---------------------------------------------------------------------------
# Step 5: reserve (booking request / group reservation)
# ---------------------------------------------------------------------------
@transaction.atomic
def reserve_quote(user, quote_id, traveler_ids, contact, group_name="", special_requests="", request=None):
    expire_stale_records()
    quote = Quote.objects.select_for_update(of=("self",)).select_related("hold", "departure__package__destination").filter(pk=quote_id).first()
    if quote is None:
        raise ValidationError({"quote": "Quote not found."})
    if quote.owner_id != user.id and not user.is_agent_or_admin:
        raise PermissionDenied("You can only reserve your own quotes.")
    if quote.status != Quote.Status.ISSUED:
        raise ValidationError({"quote": f"Quote is {quote.get_status_display().lower()} and cannot be reserved."})
    hold = quote.hold
    if hold is None or not hold.is_live:
        quote.status = Quote.Status.EXPIRED
        quote.save(update_fields=["status", "updated_at"])
        raise ValidationError({"quote": "The seat hold for this quote has expired. Please check seats again."})

    # Validate travelers: count must match seats, must belong to the quote owner.
    traveler_ids = list(dict.fromkeys(int(t) for t in (traveler_ids or [])))
    if len(traveler_ids) != quote.seats:
        raise ValidationError({"traveler_ids": f"Select exactly {quote.seats} traveler(s) — one per seat ({len(traveler_ids)} selected)."})
    travelers = list(Traveler.objects.filter(pk__in=traveler_ids, owner=quote.owner))
    if len(travelers) != len(traveler_ids):
        raise ValidationError({"traveler_ids": "One or more travelers were not found in this account."})

    is_group = quote.seats >= settings.GROUP_MIN_SEATS
    if is_group and not group_name.strip():
        raise ValidationError({"group_name": f"Group name is required for reservations of {settings.GROUP_MIN_SEATS}+ seats."})

    dep = Departure.objects.select_for_update(of=("self",)).get(pk=quote.departure_id)
    _assert_bookable(dep)
    # Enforce capacity: booked + other live holds + this hold must fit.
    if dep.seats_booked + dep.active_held_seats(exclude_hold_id=hold.pk) + quote.seats > dep.capacity:
        raise ValidationError({"seats": "Not enough capacity left on this departure."})
    dep.seats_booked += quote.seats
    dep.save(update_fields=["seats_booked", "updated_at"])
    hold.status = SeatHold.Status.CONVERTED
    hold.save(update_fields=["status", "updated_at"])
    quote.status = Quote.Status.ACCEPTED
    quote.save(update_fields=["status", "updated_at"])

    booking = Booking.objects.create(
        owner=quote.owner,
        agent=user if user.is_agent_or_admin and user.id != quote.owner_id else None,
        quote=quote,
        departure=dep,
        seats=quote.seats,
        is_group=is_group,
        group_name=group_name.strip(),
        contact_name=contact.get("name", "").strip(),
        contact_email=contact.get("email", "").strip(),
        contact_phone=contact.get("phone", "").strip(),
        special_requests=special_requests,
        total_amount=quote.total,
        payment_due_at=timezone.now() + timedelta(hours=settings.PAYMENT_DEADLINE_HOURS),
    )
    order = {tid: i for i, tid in enumerate(traveler_ids)}
    travelers.sort(key=lambda t: order[t.id])
    for i, traveler in enumerate(travelers):
        TravelerBooking.objects.create(booking=booking, traveler=traveler, is_lead=(i == 0))
    _create_document_checklist(booking, travelers)
    audit(user, "booking.reserved", booking, f"{booking.reference} reserved {booking.seats} seat(s) on {dep}",
          {"quote": quote.reference, "total": str(booking.total_amount)}, request)
    return booking


def _create_document_checklist(booking, travelers):
    dest = booking.departure.package.destination
    doc_types = dest.required_documents or ["passport"]
    valid = {c for c, _ in TravelDocument.DocType.choices}
    for traveler in travelers:
        for doc_type in doc_types:
            if doc_type not in valid:
                continue
            doc, _ = TravelDocument.objects.get_or_create(booking=booking, traveler=traveler, doc_type=doc_type)
            if doc_type == "passport" and traveler.passport_number and doc.status == TravelDocument.Status.MISSING:
                doc.document_number = traveler.passport_number
                doc.expiry_date = traveler.passport_expiry
                doc.status = TravelDocument.Status.SUBMITTED
                doc.save()


# ---------------------------------------------------------------------------
# Step 6: simulated payment  ->  Step 7: itinerary confirmation
# ---------------------------------------------------------------------------
@transaction.atomic
def simulate_payment(user, booking_id, method, outcome="success", amount=None, request=None):
    expire_stale_records()
    booking = Booking.objects.select_for_update(of=("self",)).filter(pk=booking_id).first()
    if booking is None:
        raise ValidationError({"booking": "Booking not found."})
    if booking.owner_id != user.id and not user.is_agent_or_admin:
        raise PermissionDenied("You can only pay for your own bookings.")
    if booking.status != Booking.Status.RESERVED:
        raise ValidationError({"booking": f"Booking is {booking.get_status_display().lower()}; payment is not accepted."})
    if method not in Payment.Method.values:
        raise ValidationError({"method": "Choose a valid payment method."})
    amount = money(amount) if amount not in (None, "") else booking.balance_due
    if amount != booking.balance_due:
        raise ValidationError({"amount": f"Payment must equal the balance due ({booking.balance_due})."})

    payment = Payment.objects.create(booking=booking, method=method, amount=amount, created_by=user)
    if outcome == "fail":
        payment.status = Payment.Status.FAILED
        payment.failure_reason = "Simulated decline from payment provider."
        payment.save()
        audit(user, "payment.failed", payment, f"{payment.reference} declined for {booking.reference}", request=request)
        return payment

    payment.status = Payment.Status.SUCCEEDED
    payment.save()
    booking.amount_paid = money(booking.amount_paid + amount)
    booking.payment_status = Booking.PaymentStatus.PAID
    booking.status = Booking.Status.CONFIRMED
    booking.confirmed_at = timezone.now()
    booking.save()
    audit(user, "payment.succeeded", payment, f"{payment.reference} paid {amount} for {booking.reference}", request=request)
    confirm_itinerary(user, booking, request=request)
    return payment


def confirm_itinerary(user, booking, request=None):
    """Step 7: copy the package template itinerary onto the booking with real
    dates and a confirmation code."""
    package = booking.departure.package
    itinerary, created = Itinerary.objects.get_or_create(
        booking=booking,
        defaults={"package": package, "title": f"{package.title} — {booking.reference}"},
    )
    if created:
        template = (
            package.itineraries.filter(booking__isnull=True, status=Itinerary.Status.PUBLISHED).order_by("-updated_at").first()
            or package.itineraries.filter(booking__isnull=True).order_by("-updated_at").first()
        )
        if template:
            for item in template.items.all():
                ItineraryItem.objects.create(
                    itinerary=itinerary,
                    day_number=item.day_number,
                    start_time=item.start_time,
                    kind=item.kind,
                    title=item.title,
                    location=item.location,
                    description=item.description,
                    supplier=item.supplier,
                )
        else:
            for day in range(1, package.duration_days + 1):
                ItineraryItem.objects.create(itinerary=itinerary, day_number=day, title=f"Day {day} in {package.destination.name}")
    itinerary.status = Itinerary.Status.CONFIRMED
    itinerary.confirmation_code = itinerary.confirmation_code or make_ref("ITN")
    itinerary.confirmed_at = timezone.now()
    itinerary.save()
    audit(user, "itinerary.confirmed", itinerary, f"{itinerary.confirmation_code} for {booking.reference}", request=request)
    return itinerary


# ---------------------------------------------------------------------------
# F11 Cancellation handling (published policy)
# ---------------------------------------------------------------------------
def cancellation_preview(booking, today=None):
    today = today or timezone.localdate()
    days_before = (booking.departure.start_date - today).days
    policy = booking.departure.package.cancellation_policy
    if booking.status == Booking.Status.RESERVED:
        # Nothing paid yet: releasing an unpaid reservation is free.
        fee_percent = Decimal("0")
    else:
        fee_percent = policy.fee_percent_for(days_before)
    fee = money(booking.total_amount * fee_percent / 100)
    fee = min(fee, booking.amount_paid) if booking.status != Booking.Status.RESERVED else Decimal("0.00")
    refund = money(max(Decimal("0"), booking.amount_paid - fee))
    return {
        "booking": booking.reference,
        "policy": policy.name,
        "policy_tiers": policy.tiers,
        "days_before_departure": days_before,
        "fee_percent": fee_percent,
        "cancellation_fee": fee,
        "amount_paid": booking.amount_paid,
        "refund_amount": refund,
    }


@transaction.atomic
def cancel_booking(user, booking_id, reason, request=None):
    booking = Booking.objects.select_for_update(of=("self",)).select_related("departure__package__cancellation_policy").filter(pk=booking_id).first()
    if booking is None:
        raise ValidationError({"booking": "Booking not found."})
    if booking.owner_id != user.id and not user.is_agent_or_admin:
        raise PermissionDenied("You can only cancel your own bookings.")
    if booking.status not in (Booking.Status.RESERVED, Booking.Status.CONFIRMED):
        raise ValidationError({"booking": f"A {booking.get_status_display().lower()} booking cannot be cancelled."})
    if not (reason or "").strip():
        raise ValidationError({"reason": "Please give a cancellation reason."})
    preview = cancellation_preview(booking)
    dep = Departure.objects.select_for_update(of=("self",)).get(pk=booking.departure_id)
    dep.seats_booked = max(0, dep.seats_booked - booking.seats)
    dep.save(update_fields=["seats_booked", "updated_at"])

    booking.cancellation_fee = preview["cancellation_fee"]
    booking.refund_amount = preview["refund_amount"]
    booking.cancellation_reason = reason.strip()
    booking.cancelled_at = timezone.now()
    if booking.amount_paid > 0:
        booking.payment_status = (
            Booking.PaymentStatus.REFUNDED if booking.cancellation_fee == 0 else Booking.PaymentStatus.PARTIALLY_REFUNDED
        )
        if booking.refund_amount > 0:
            Payment.objects.create(
                booking=booking,
                kind=Payment.Kind.REFUND,
                method=booking.payments.filter(kind=Payment.Kind.CHARGE, status=Payment.Status.SUCCEEDED).values_list("method", flat=True).first()
                or Payment.Method.CARD,
                amount=booking.refund_amount,
                status=Payment.Status.SUCCEEDED,
                created_by=user,
            )
        if booking.cancellation_fee == booking.amount_paid and booking.amount_paid > 0:
            booking.payment_status = Booking.PaymentStatus.PAID  # fee retained in full
    booking.status = Booking.Status.CANCELLED
    booking.save()
    Itinerary.objects.filter(booking=booking).update(status=Itinerary.Status.CANCELLED)
    audit(user, "booking.cancelled", booking,
          f"{booking.reference} cancelled; fee {booking.cancellation_fee}, refund {booking.refund_amount}",
          {k: str(v) for k, v in preview.items() if k != "policy_tiers"}, request)
    return booking


# ---------------------------------------------------------------------------
# Departure / supplier transitions
# ---------------------------------------------------------------------------
@transaction.atomic
def cancel_departure(user, departure, request=None):
    """Operator cancels a departure: all live bookings are cancelled with a
    full refund (operator-initiated, no fee) and supplier requests cancelled."""
    dep = Departure.objects.select_for_update(of=("self",)).get(pk=departure.pk)
    for booking in dep.bookings.filter(status__in=[Booking.Status.RESERVED, Booking.Status.CONFIRMED]):
        if booking.amount_paid > 0:
            Payment.objects.create(booking=booking, kind=Payment.Kind.REFUND, method=Payment.Method.CARD,
                                   amount=booking.amount_paid, status=Payment.Status.SUCCEEDED, created_by=user)
            booking.refund_amount = booking.amount_paid
            booking.payment_status = Booking.PaymentStatus.REFUNDED
        booking.status = Booking.Status.CANCELLED
        booking.cancelled_at = timezone.now()
        booking.cancellation_reason = "Departure cancelled by operator (full refund)."
        booking.save()
        Itinerary.objects.filter(booking=booking).update(status=Itinerary.Status.CANCELLED)
    dep.seats_booked = 0
    dep.status = Departure.Status.CANCELLED
    dep.save()
    SeatHold.objects.filter(departure=dep, status=SeatHold.Status.ACTIVE).update(status=SeatHold.Status.RELEASED)
    dep.supplier_assignments.exclude(status=SupplierAssignment.Status.DECLINED).update(status=SupplierAssignment.Status.CANCELLED)
    audit(user, "departure.cancelled", dep, f"{dep} cancelled", request=request)
    return dep
