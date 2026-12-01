"""Seed realistic, fictional demo data.

    python manage.py seed_demo            # idempotent: adds missing data
    python manage.py seed_demo --reset    # wipe business data first

All people, passports and payments are fictional.
"""
import os
from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core import services
from core.photos import DESTINATION_PHOTOS, photo_for_package
from core.models import (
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
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "Omni@2026!")

USERS = [
    ("admin", "admin", "Amina", "Warsame", "admin@omnitourism.test"),
    ("agent", "agent", "Daniel", "Otieno", "agent@omnitourism.test"),
    ("agent2", "agent", "Fatuma", "Ali", "agent2@omnitourism.test"),
    ("traveler", "traveler", "Hodan", "Yusuf", "traveler@omnitourism.test"),
    ("traveler2", "traveler", "Brian", "Kamau", "traveler2@omnitourism.test"),
    ("supplier", "supplier", "Savannah", "Lodges", "supplier@omnitourism.test"),
    ("supplier2", "supplier", "Coastal", "Transfers", "supplier2@omnitourism.test"),
]

POLICIES = [
    ("Standard", "Free cancellation up to 30 days before departure.",
     [{"min_days": 30, "fee_percent": 0}, {"min_days": 14, "fee_percent": 25}, {"min_days": 7, "fee_percent": 50}, {"min_days": 0, "fee_percent": 100}]),
    ("Flexible", "Free cancellation up to 7 days before departure.",
     [{"min_days": 7, "fee_percent": 0}, {"min_days": 2, "fee_percent": 20}, {"min_days": 0, "fee_percent": 50}]),
    ("Non-refundable promo", "Discounted fares; 90% fee at any time.",
     [{"min_days": 0, "fee_percent": 90}]),
]

DESTINATIONS = [
    ("Mogadishu", "Somalia", "Banaadir", "Lido Beach, the old Hamar Weyne quarter and Indian Ocean seafood.", ["passport", "visa", "insurance"]),
    ("Hargeisa & Laas Geel", "Somalia", "Somaliland", "Neolithic rock art at Laas Geel and Hargeisa's busy markets.", ["passport", "visa", "permit"]),
    ("Berbera", "Somalia", "Somaliland", "Gulf of Aden coastline, coral reefs and the historic old port.", ["passport", "visa"]),
    ("Maasai Mara", "Kenya", "Rift Valley", "World-famous savannah reserve and the Great Migration.", ["passport", "visa", "insurance", "permit"]),
    ("Diani Beach", "Kenya", "Coast", "White-sand Indian Ocean coast south of Mombasa.", ["passport", "insurance"]),
    ("Amboseli", "Kenya", "Kajiado", "Big elephant herds with Kilimanjaro on the horizon.", ["passport", "visa", "permit"]),
    ("Lamu Island", "Kenya", "Coast", "Car-free Swahili old town, dhow sailing and quiet beaches.", ["passport", "visa"]),
    ("New York City", "USA", "New York", "Manhattan skyline, Central Park, museums and Broadway.", ["passport", "visa", "insurance"]),
    ("Grand Canyon", "USA", "Arizona", "Rim viewpoints, desert sunsets and historic Route 66.", ["passport", "visa", "insurance", "permit"]),
    ("Orlando", "USA", "Florida", "Theme parks, family resorts and Atlantic beaches nearby.", ["passport", "visa"]),
]

PACKAGES = [
    ("MOG-LID4", 0, "Mogadishu Lido & Old Town", 4, "780.00", "Beach", "Flexible",
     "Lido Beach evenings, Hamar Weyne walking tour and a seafood dinner by the ocean.", "Hotel, breakfast, guided city tour, airport transfers"),
    ("SOM-HER3", 1, "Laas Geel Heritage Trail", 3, "540.00", "Culture", "Standard",
     "Guided visit to the Laas Geel rock-art caves and Hargeisa markets.", "Guesthouse, guide, transport, site permits"),
    ("BER-RED5", 2, "Berbera Coast & Reef", 5, "920.00", "Adventure", "Standard",
     "Snorkeling on untouched reefs, the old port and beach camping.", "Hotel, half board, boat trips, snorkel gear"),
    ("MAR-SAF5", 3, "Maasai Mara Classic Safari", 5, "1450.00", "Safari", "Standard",
     "Game drives twice daily, tented camp and a Maasai village visit.", "Lodging, all meals, park fees, 4x4 game drives, airport transfers"),
    ("MAR-MIG7", 3, "Great Migration Photo Safari", 7, "2390.00", "Safari", "Standard",
     "Timed for the river crossings with a professional photo guide.", "Luxury camp, meals, photo guide, balloon flight"),
    ("DIA-REL4", 4, "Diani Reef Retreat", 4, "620.00", "Beach", "Flexible",
     "Snorkeling at Kisite marine park and beach downtime.", "Resort, half board, dhow trip"),
    ("AMB-ELE3", 5, "Amboseli Elephants & Kilimanjaro", 3, "890.00", "Safari", "Non-refundable promo",
     "Sunrise game drives among elephant herds below Kilimanjaro.", "Lodge, all meals, park fees, game drives"),
    ("LAM-OLD4", 6, "Lamu Old Town & Dhow Sailing", 4, "710.00", "Culture", "Flexible",
     "Swahili architecture, a sunset dhow cruise and Shela beach.", "Guesthouse, breakfast, dhow cruise, guide"),
    ("NYC-CIT5", 7, "New York City Highlights", 5, "1650.00", "City", "Standard",
     "Statue of Liberty, Central Park, a museum day and a Broadway evening.", "Midtown hotel, breakfast, city pass, airport transfers"),
    ("GCN-ADV4", 8, "Grand Canyon & Route 66", 4, "1380.00", "Adventure", "Standard",
     "South Rim viewpoints, a guided rim hike and a drive along Route 66.", "Lodges, breakfast, park entry, guide, transport"),
    ("ORL-FAM6", 9, "Orlando Family Parks", 6, "1520.00", "City", "Flexible",
     "Three theme-park days plus a beach day on the Atlantic coast.", "Resort, park tickets, shuttle, breakfast"),
]

SUPPLIERS = [
    ("Savannah Lodges Ltd", "hotel", "bookings@savannahlodges.test", "Kenya", "supplier"),
    ("Coastal Transfers", "transport", "ops@coastaltransfers.test", "Kenya", "supplier2"),
    ("Mara Guides Collective", "guide", "hello@maraguides.test", "Kenya", None),
    ("Banaadir Tours & Transport", "transport", "info@banaadirtours.test", "Somalia", None),
    ("Horn Sky Charters", "airline", "groups@hornsky.test", "Somalia", None),
    ("Liberty City Guides", "guide", "hello@libertyguides.test", "USA", None),
]

TRAVELERS = [
    # owner, first, last, email, nationality, passport
    ("traveler", "Hodan", "Yusuf", "hodan.yusuf@mail.test", "Somali", "P1234567"),
    ("traveler", "Abdi", "Yusuf", "abdi.yusuf@mail.test", "Somali", "P2345678"),
    ("traveler", "Leyla", "Yusuf", "leyla.yusuf@mail.test", "Somali", ""),
    ("traveler2", "Brian", "Kamau", "brian.kamau@mail.test", "Kenyan", "AK998877"),
    ("traveler2", "Grace", "Wanjiru", "grace.wanjiru@mail.test", "Kenyan", "AK554433"),
    ("agent", "Michael", "Johnson", "michael.johnson@mail.test", "American", "US7766554"),
    ("agent", "Emily", "Johnson", "emily.johnson@mail.test", "American", "US7766555"),
    ("agent", "Ahmed", "Farah", "ahmed.farah@mail.test", "Somali", "P5566778"),
    ("agent", "Sahra", "Farah", "sahra.farah@mail.test", "Somali", "P5566779"),
    ("agent", "Ilhan", "Farah", "ilhan.farah@mail.test", "Somali", "P5566780"),
    ("agent", "Mohamed", "Farah", "mohamed.farah@mail.test", "Somali", "P5566781"),
    ("agent", "Wanjiku", "Mwangi", "wanjiku.mwangi@mail.test", "Kenyan", "AK1122334"),
]


class Command(BaseCommand):
    help = "Seed fictional demo data for OmniTourism"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing business data first")

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["reset"]:
            for m in (AuditLog, TravelDocument, Payment, TravelerBooking, ItineraryItem, Itinerary, Booking, Quote, SeatHold,
                      SupplierAssignment, Departure, Package, Destination, CancellationPolicy, Traveler, Supplier):
                m.objects.all().delete()
            User.objects.filter(username__in=[u[0] for u in USERS]).delete()

        today = timezone.localdate()
        users = {}
        for username, role, first, last, email in USERS:
            u, created = User.objects.get_or_create(username=username, defaults={
                "role": role, "first_name": first, "last_name": last, "email": email,
                "is_staff": role == "admin", "is_superuser": role == "admin"})
            if created:
                u.set_password(DEMO_PASSWORD)
                u.save()
            users[username] = u
        admin = users["admin"]

        policies = {}
        for name, desc, tiers in POLICIES:
            policies[name], _ = CancellationPolicy.objects.get_or_create(name=name, defaults={"description": desc, "tiers": tiers})

        dests = []
        for name, country, region, desc, docs in DESTINATIONS:
            d, _ = Destination.objects.get_or_create(name=name, country=country, defaults={
                "region": region, "description": desc, "required_documents": docs, "created_by": admin,
                "image_url": DESTINATION_PHOTOS.get(name, "")})
            dests.append(d)
        Destination.objects.get_or_create(name="Las Khorey", country="Somalia", defaults={
            "region": "Sanaag", "description": "Seasonal coastal trips; not offered this season.", "status": "inactive", "required_documents": ["passport", "visa"]})

        suppliers = {}
        for name, stype, email, country, uname in SUPPLIERS:
            s, _ = Supplier.objects.get_or_create(name=name, defaults={
                "service_type": stype, "contact_email": email, "country": country, "user": users.get(uname) if uname else None})
            suppliers[name] = s

        packages = []
        for code, di, title, days, price, cat, pol, summary, incl in PACKAGES:
            p, _ = Package.objects.get_or_create(code=code, defaults={
                "destination": dests[di], "title": title, "duration_days": days, "base_price": Decimal(price),
                "category": cat, "cancellation_policy": policies[pol], "summary": summary, "inclusions": incl,
                "status": "published", "created_by": users["agent"],
                "image_url": photo_for_package(code, dests[di].name)})
            packages.append(p)
        Package.objects.get_or_create(code="NYC-HUD3", defaults={
            "destination": dests[7], "title": "Hudson Valley Weekend (coming soon)", "duration_days": 3,
            "base_price": Decimal("890.00"), "category": "Road trip", "cancellation_policy": policies["Standard"], "status": "draft",
            "image_url": DESTINATION_PHOTOS["New York City"]})

        # Departures: 4 per package across the next ~4 months
        offsets = [10, 24, 45, 80]
        for i, p in enumerate(packages):
            for j, off in enumerate(offsets):
                Departure.objects.get_or_create(package=p, start_date=today + timedelta(days=off + i), defaults={
                    "capacity": [16, 20, 12, 24][j], "price_override": (p.base_price * Decimal("1.15")).quantize(Decimal("1")) if j == 3 else None})

        # Itinerary templates
        plans = {
            "MOG-LID4": [(1, "14:00", "transfer", "Airport pickup to Lido hotel", "Mogadishu", "Banaadir Tours & Transport"),
                         (2, "09:00", "activity", "Hamar Weyne old town walking tour", "Hamar Weyne", "Banaadir Tours & Transport"),
                         (3, None, "accommodation", "Free day on Lido Beach", "Lido Beach", None),
                         (3, "19:00", "meal", "Seafood dinner by the ocean", "Lido Beach", None),
                         (4, "10:00", "transfer", "Departure transfer", "Aden Adde Airport", "Banaadir Tours & Transport")],
            "MAR-SAF5": [(1, "08:00", "flight", "Fly Nairobi to Mara airstrip", "Keekorok", "Horn Sky Charters"),
                         (1, "16:00", "activity", "Afternoon game drive", "Central Mara", "Mara Guides Collective"),
                         (2, "06:00", "activity", "Full-day game drive with bush lunch", "Mara River", "Mara Guides Collective"),
                         (3, "10:00", "activity", "Maasai village visit", "Talek", None),
                         (4, "06:30", "activity", "Sunrise drive and sundowner", "Olare Motorogi", "Mara Guides Collective"),
                         (5, "11:00", "flight", "Return flight to Nairobi", "Keekorok", "Horn Sky Charters")],
            "DIA-REL4": [(1, "13:00", "transfer", "Mombasa airport transfer", "Diani", "Coastal Transfers"),
                         (2, "08:00", "activity", "Kisite marine park dhow and snorkel", "Shimoni", None),
                         (3, None, "accommodation", "Beach and spa day", "Diani", None),
                         (4, "10:00", "transfer", "Return transfer", "Mombasa", "Coastal Transfers")],
            "NYC-CIT5": [(1, "15:00", "transfer", "JFK airport transfer to Midtown", "Manhattan", None),
                         (2, "09:00", "activity", "Statue of Liberty and Ellis Island", "Battery Park", "Liberty City Guides"),
                         (3, "10:00", "activity", "Central Park and the Met museum", "Upper East Side", "Liberty City Guides"),
                         (4, "19:30", "activity", "Broadway show", "Theater District", None),
                         (5, "11:00", "transfer", "Departure transfer", "JFK Airport", None)],
        }
        for p in packages:
            tpl, created = Itinerary.objects.get_or_create(package=p, booking=None, defaults={"title": f"{p.title} — standard plan", "status": "published"})
            if created:
                rows = plans.get(p.code) or [(d, "09:00", "activity", f"Day {d}: explore {p.destination.name}", p.destination.name, None) for d in range(1, p.duration_days + 1)]
                for day, t, kind, title, loc, sup in rows:
                    ItineraryItem.objects.create(itinerary=tpl, day_number=day, start_time=time.fromisoformat(t) if t else None,
                                                 kind=kind, title=title, location=loc, supplier=suppliers.get(sup) if sup else None)

        # Supplier assignments on the next Mara + Diani departures
        mara_dep = Package.objects.get(code="MAR-SAF5").departures.order_by("start_date").first()
        diani_dep = Package.objects.get(code="DIA-REL4").departures.order_by("start_date").first()
        for dep, sup, desc, cost, st in [
            (mara_dep, "Savannah Lodges Ltd", "Tented camp – 8 rooms x 4 nights", "3200.00", "confirmed"),
            (mara_dep, "Mara Guides Collective", "2 safari vehicles + guides", "1800.00", "requested"),
            (mara_dep, "Horn Sky Charters", "Charter seats Nairobi–Mara return", "2400.00", "requested"),
            (diani_dep, "Coastal Transfers", "Airport transfers both ways", "450.00", "requested"),
        ]:
            SupplierAssignment.objects.get_or_create(departure=dep, supplier=suppliers[sup], service_description=desc, defaults={
                "cost": Decimal(cost), "status": st, "assigned_by": users["agent"], "service_date": dep.start_date})

        travelers = {}
        for owner, first, last, email, nat, pp in TRAVELERS:
            t, _ = Traveler.objects.get_or_create(owner=users[owner], email=email, defaults={
                "first_name": first, "last_name": last, "nationality": nat, "passport_number": pp,
                "passport_expiry": today + timedelta(days=900) if pp else None, "phone": "+254 700 000 000",
                "date_of_birth": today - timedelta(days=365 * 34)})
            travelers[email] = t

        if not Booking.objects.exists():
            self._seed_bookings(users, packages, travelers)
        self.stdout.write(self.style.SUCCESS(
            f"Seeded: {Destination.objects.count()} destinations, {Package.objects.count()} packages, "
            f"{Departure.objects.count()} departures, {Booking.objects.count()} bookings. Demo password: {DEMO_PASSWORD}"))

    def _book(self, user, dep, emails, travelers, pay=None, group=""):
        hold = services.create_hold(user, dep.id, len(emails))
        quote = services.create_quote(user, hold.id)
        owner = quote.owner
        b = services.reserve_quote(user, quote.id, [travelers[e].id for e in emails],
                                   {"name": owner.get_full_name() or owner.username, "email": owner.email, "phone": "+254 700 111 222"},
                                   group_name=group)
        if pay:
            services.simulate_payment(user, b.id, pay)
        return b

    def _seed_bookings(self, users, packages, travelers):
        t1, t2, ag = users["traveler"], users["traveler2"], users["agent"]
        by = {p.code: p for p in packages}
        d = lambda code, i: by[code].departures.order_by("start_date")[i]  # noqa: E731
        b1 = self._book(t1, d("MAR-SAF5", 0), ["hodan.yusuf@mail.test", "abdi.yusuf@mail.test"], travelers, pay="mobile_money")
        TravelDocument.objects.filter(booking=b1, doc_type="passport").update(status="verified", reviewed_by=ag)
        self._book(t1, d("MOG-LID4", 1), ["hodan.yusuf@mail.test"], travelers)  # reserved, awaiting payment
        b3 = self._book(t2, d("DIA-REL4", 0), ["brian.kamau@mail.test", "grace.wanjiru@mail.test"], travelers, pay="card")
        services.cancel_booking(t2, b3.id, "Change of travel dates")
        self._book(ag, d("NYC-CIT5", 1), ["michael.johnson@mail.test", "emily.johnson@mail.test"], travelers, pay="bank_transfer")
        self._book(ag, d("GCN-ADV4", 2), ["ahmed.farah@mail.test", "sahra.farah@mail.test", "ilhan.farah@mail.test",
                                          "mohamed.farah@mail.test", "wanjiku.mwangi@mail.test", "michael.johnson@mail.test"],
                   travelers, pay="card", group="Farah Family & Friends")
        self._book(t2, d("MAR-SAF5", 1), ["brian.kamau@mail.test"], travelers, pay="card")
