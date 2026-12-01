"""Acceptance tests mapped to section 12 of the OmniTourism brief.

Run:  python manage.py test core
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from core.models import Booking, Departure, Itinerary, Package, SeatHold, TravelDocument, Traveler

User = get_user_model()
PW = "Omni@2026!"


class BaseAPITest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def client_for(self, username):
        c = APIClient()
        r = c.post("/api/v1/auth/login/", {"username": username, "password": PW}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        c.refresh_token = r.data["refresh"]
        return c

    def fresh_departure(self, capacity=10):
        pkg = Package.objects.get(code="MOG-LID4")
        return Departure.objects.create(package=pkg, start_date=timezone.localdate() + timedelta(days=60), capacity=capacity)


class AuthTests(BaseAPITest):
    def test_login_me_refresh_logout(self):
        c = self.client_for("traveler")
        me = c.get("/api/v1/me/")
        self.assertEqual(me.data["role"], "traveler")
        r = c.post("/api/v1/auth/refresh/", {"refresh": c.refresh_token}, format="json")
        self.assertEqual(r.status_code, 200)
        r = c.post("/api/v1/auth/logout/", {"refresh": r.data["refresh"]}, format="json")
        self.assertEqual(r.status_code, 205)

    def test_bad_password_and_anonymous(self):
        r = APIClient().post("/api/v1/auth/login/", {"username": "traveler", "password": "nope"}, format="json")
        self.assertEqual(r.status_code, 401)
        r = APIClient().get("/api/v1/bookings/")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.data["error"]["code"], "not_authenticated")

    def test_login_with_email(self):
        r = APIClient().post("/api/v1/auth/login/", {"username": "TRAVELER@omnitourism.test", "password": PW}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["user"]["username"], "traveler")

    def test_passwords_are_hashed(self):
        self.assertTrue(User.objects.get(username="traveler").password.startswith("pbkdf2_"))

    def test_register_creates_traveler(self):
        r = APIClient().post("/api/v1/auth/register/", {"username": "newbie", "email": "n@x.test", "first_name": "N",
                                                         "last_name": "B", "password": "Sunny-Trip-77"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(User.objects.get(username="newbie").role, "traveler")

    def test_health(self):
        r = APIClient().get("/api/v1/health/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["database"], "ok")


class WorkflowTests(BaseAPITest):
    """Search destination -> package -> check seats -> quote -> reserve -> pay -> itinerary."""

    def test_full_workflow(self):
        c = self.client_for("traveler")
        # 1 search
        r = c.get("/api/v1/destinations/", {"search": "mogadishu"})
        self.assertEqual(r.data["count"], 1)
        dest_id = r.data["results"][0]["id"]
        # 2 select package
        r = c.get("/api/v1/packages/", {"destination": dest_id})
        pkg = r.data["results"][0]
        detail = c.get(f"/api/v1/packages/{pkg['id']}/").data
        dep = detail["departures"][0]
        self.assertTrue(detail["itinerary"]["items"])
        # 3 check seats + hold
        r = c.get(f"/api/v1/departures/{dep['id']}/availability/", {"seats": 2})
        self.assertTrue(r.data["can_book"])
        before = r.data["available_seats"]
        r = c.post("/api/v1/holds/", {"departure": dep["id"], "seats": 2}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        hold_id = r.data["id"]
        self.assertEqual(c.get(f"/api/v1/departures/{dep['id']}/availability/").data["available_seats"], before - 2)
        # 4 quote
        r = c.post("/api/v1/quotes/", {"hold": hold_id}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        quote = r.data
        self.assertEqual(Decimal(quote["subtotal"]), Decimal(dep["unit_price"]) * 2)
        # 5 reserve
        travelers = list(Traveler.objects.filter(owner__username="traveler").values_list("id", flat=True)[:2])
        r = c.post("/api/v1/bookings/", {"quote": quote["id"], "traveler_ids": travelers, "contact_name": "Hodan Yusuf",
                                          "contact_email": "hodan@mail.test"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        booking = r.data
        self.assertEqual(booking["status"], "reserved")
        self.assertGreater(booking["documents_summary"]["total"], 0)
        self.assertEqual(SeatHold.objects.get(pk=hold_id).status, "converted")
        # 6 failed then successful payment
        r = c.post(f"/api/v1/bookings/{booking['id']}/pay/", {"method": "card", "outcome": "fail"}, format="json")
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.data["booking"]["status"], "reserved")
        r = c.post(f"/api/v1/bookings/{booking['id']}/pay/", {"method": "card"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data["booking"]["status"], "confirmed")
        # 7 itinerary confirmed with real items
        it = Itinerary.objects.get(booking_id=booking["id"])
        self.assertEqual(it.status, "confirmed")
        self.assertTrue(it.confirmation_code.startswith("ITN-"))
        self.assertGreater(it.items.count(), 0)
        # persisted state visible on other screens (refresh)
        r = c.get(f"/api/v1/bookings/{booking['id']}/")
        self.assertEqual(r.data["itinerary_code"], it.confirmation_code)
        report = c.get("/api/v1/reports/summary/").data
        self.assertGreaterEqual(report["totals"]["confirmed"], 1)

    def test_capacity_enforced_and_hold_expiry(self):
        dep = self.fresh_departure(capacity=3)
        a, b = self.client_for("traveler"), self.client_for("traveler2")
        self.assertEqual(a.post("/api/v1/holds/", {"departure": dep.id, "seats": 2}, format="json").status_code, 201)
        r = b.post("/api/v1/holds/", {"departure": dep.id, "seats": 2}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("seats", r.data["error"]["fields"])
        # expire A's hold -> seats come back
        SeatHold.objects.filter(departure=dep).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(b.post("/api/v1/holds/", {"departure": dep.id, "seats": 2}, format="json").status_code, 201)
        self.assertEqual(SeatHold.objects.filter(departure=dep, status="expired").count(), 1)

    def test_expired_hold_cannot_be_quoted(self):
        dep = self.fresh_departure()
        c = self.client_for("traveler")
        hold = c.post("/api/v1/holds/", {"departure": dep.id, "seats": 1}, format="json").data
        SeatHold.objects.filter(pk=hold["id"]).update(expires_at=timezone.now() - timedelta(minutes=1))
        r = c.post("/api/v1/quotes/", {"hold": hold["id"]}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_group_reservation_discount_and_group_name(self):
        dep = self.fresh_departure(capacity=20)
        c = self.client_for("agent")
        hold = c.post("/api/v1/holds/", {"departure": dep.id, "seats": 6}, format="json").data
        quote = c.post("/api/v1/quotes/", {"hold": hold["id"]}, format="json").data
        self.assertEqual(Decimal(quote["discount_percent"]), Decimal("10"))
        ids = list(Traveler.objects.filter(owner__username="agent").values_list("id", flat=True)[:6])
        payload = {"quote": quote["id"], "traveler_ids": ids, "contact_name": "A", "contact_email": "a@x.test"}
        r = c.post("/api/v1/bookings/", payload, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("group_name", r.data["error"]["fields"])
        payload["group_name"] = "Test Group"
        r = c.post("/api/v1/bookings/", payload, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.data["is_group"])

    def test_agent_books_on_behalf_of_traveler(self):
        dep = self.fresh_departure()
        agent = self.client_for("agent")
        cust = User.objects.get(username="traveler2")
        r = agent.post("/api/v1/holds/", {"departure": dep.id, "seats": 1, "on_behalf_of": cust.id}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        q = agent.post("/api/v1/quotes/", {"hold": r.data["id"]}, format="json").data
        self.assertEqual(q["owner_username"], "traveler2")
        t = Traveler.objects.filter(owner=cust).first()
        b = agent.post("/api/v1/bookings/", {"quote": q["id"], "traveler_ids": [t.id], "contact_name": "Brian",
                                              "contact_email": "b@x.test"}, format="json")
        self.assertEqual(b.status_code, 201, b.content)
        self.assertEqual(b.data["owner_username"], "traveler2")
        self.assertEqual(b.data["agent_username"], "agent")
        mine = self.client_for("traveler2").get(f"/api/v1/bookings/{b.data['id']}/")
        self.assertEqual(mine.status_code, 200)
        # travelers cannot book for someone else; agents only for traveler accounts
        r = self.client_for("traveler").post("/api/v1/holds/", {"departure": dep.id, "seats": 1, "on_behalf_of": cust.id}, format="json")
        self.assertEqual(r.status_code, 403)
        sup = User.objects.get(username="supplier")
        r = agent.post("/api/v1/holds/", {"departure": dep.id, "seats": 1, "on_behalf_of": sup.id}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client_for("traveler").get("/api/v1/customers/").status_code, 403)

    def test_cancellation_fee_follows_published_policy(self):
        c = self.client_for("traveler")
        pkg = Package.objects.get(code="MAR-SAF5")  # Standard: 30d 0%, 14d 25%, 7d 50%, 0d 100%
        dep = Departure.objects.create(package=pkg, start_date=timezone.localdate() + timedelta(days=9), capacity=10)
        hold = c.post("/api/v1/holds/", {"departure": dep.id, "seats": 1}, format="json").data
        quote = c.post("/api/v1/quotes/", {"hold": hold["id"]}, format="json").data
        t = Traveler.objects.filter(owner__username="traveler").first()
        b = c.post("/api/v1/bookings/", {"quote": quote["id"], "traveler_ids": [t.id], "contact_name": "H",
                                          "contact_email": "h@x.test"}, format="json").data
        c.post(f"/api/v1/bookings/{b['id']}/pay/", {"method": "mobile_money"}, format="json")
        preview = c.get(f"/api/v1/bookings/{b['id']}/cancellation-quote/").data
        self.assertEqual(Decimal(preview["fee_percent"]), Decimal("50"))
        r = c.post(f"/api/v1/bookings/{b['id']}/cancel/", {"reason": "Sick"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Decimal(r.data["cancellation_fee"]), (Decimal(quote["total"]) / 2).quantize(Decimal("0.01")))
        dep.refresh_from_db()
        self.assertEqual(dep.seats_booked, 0)
        self.assertEqual(Itinerary.objects.get(booking_id=b["id"]).status, "cancelled")

    def test_unpaid_reservation_auto_cancels(self):
        c = self.client_for("traveler")
        b = Booking.objects.filter(owner__username="traveler", status="reserved").first()
        Booking.objects.filter(pk=b.pk).update(payment_due_at=timezone.now() - timedelta(minutes=1))
        booked_before = b.departure.seats_booked
        c.get("/api/v1/bookings/")
        b.refresh_from_db()
        self.assertEqual(b.status, "cancelled")
        b.departure.refresh_from_db()
        self.assertEqual(b.departure.seats_booked, booked_before - b.seats)


class ValidationAndPermissionTests(BaseAPITest):
    def test_field_level_validation(self):
        c = self.client_for("traveler")
        r = c.post("/api/v1/travelers/", {"first_name": "", "last_name": "X", "email": "bad"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["error"]["code"], "validation_error")
        self.assertIn("first_name", r.data["error"]["fields"])
        self.assertIn("email", r.data["error"]["fields"])

    def test_traveler_cannot_change_catalog(self):
        c = self.client_for("traveler")
        r = c.post("/api/v1/destinations/", {"name": "Hack", "country": "X"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["error"]["code"], "permission_denied")

    def test_tenant_isolation(self):
        other = Booking.objects.filter(owner__username="traveler2").first()
        c = self.client_for("traveler")
        self.assertEqual(c.get(f"/api/v1/bookings/{other.id}/").status_code, 404)
        self.assertEqual(c.post(f"/api/v1/bookings/{other.id}/cancel/", {"reason": "x"}, format="json").status_code, 404)
        ids = {b["id"] for b in c.get("/api/v1/bookings/", {"page_size": 100}).data["results"]}
        self.assertNotIn(other.id, ids)
        t2 = Traveler.objects.filter(owner__username="traveler2").first()
        self.assertEqual(c.get(f"/api/v1/travelers/{t2.id}/").status_code, 404)

    def test_supplier_scope(self):
        c = self.client_for("supplier")
        self.assertEqual(c.get("/api/v1/bookings/").status_code, 403)
        rows = c.get("/api/v1/supplier-assignments/").data["results"]
        self.assertTrue(rows)
        self.assertTrue(all(r["supplier_name"] == "Savannah Lodges Ltd" for r in rows))
        other = self.client_for("supplier2").get("/api/v1/supplier-assignments/").data["results"][0]
        r = c.post(f"/api/v1/supplier-assignments/{other['id']}/respond/", {"decision": "confirmed"}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_agent_verifies_documents_traveler_cannot(self):
        doc = TravelDocument.objects.filter(status="submitted", booking__owner__username="traveler").first()
        r = self.client_for("traveler").post(f"/api/v1/documents/{doc.id}/review/", {"decision": "verified"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.client_for("agent").post(f"/api/v1/documents/{doc.id}/review/", {"decision": "verified"}, format="json")
        self.assertEqual(r.status_code, 200)

    def test_search_filter_pagination(self):
        c = self.client_for("agent")
        r = c.get("/api/v1/departures/", {"page_size": 5})
        self.assertEqual(len(r.data["results"]), 5)
        self.assertIsNotNone(r.data["next"])
        r = c.get("/api/v1/packages/", {"category": "Safari"})
        self.assertTrue(all(p["category"] == "Safari" for p in r.data["results"]))

    def test_report_reflects_new_records(self):
        c = self.client_for("agent")
        before = c.get("/api/v1/reports/summary/").data["catalog"]["destinations"]
        r = c.post("/api/v1/destinations/", {"name": "Lamu", "country": "Kenya", "required_documents": ["passport"]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(c.get("/api/v1/reports/summary/").data["catalog"]["destinations"], before + 1)

    def test_report_filters(self):
        c = self.client_for("agent")
        allr = c.get("/api/v1/reports/summary/").data["totals"]["bookings"]
        future = (timezone.localdate() + timedelta(days=5)).isoformat()
        self.assertEqual(c.get("/api/v1/reports/summary/", {"from": future}).data["totals"]["bookings"], 0)
        dest = Package.objects.get(code="MAR-SAF5").destination_id
        mara = c.get("/api/v1/reports/summary/", {"destination": dest}).data["totals"]["bookings"]
        self.assertTrue(0 < mara < allr)
        r = c.get("/api/v1/reports/summary/", {"from": "bad-date"})
        self.assertEqual(r.status_code, 400)

    def test_quotes_and_payments_lists_are_scoped(self):
        c = self.client_for("traveler")
        quotes = c.get("/api/v1/quotes/", {"page_size": 100}).data["results"]
        self.assertTrue(quotes and all(q["owner_username"] == "traveler" for q in quotes))
        pays = c.get("/api/v1/payments/", {"page_size": 100}).data["results"]
        own = set(Booking.objects.filter(owner__username="traveler").values_list("id", flat=True))
        self.assertTrue(pays and all(p["booking"] in own for p in pays))
        docs = c.get("/api/v1/documents/", {"status": "missing", "page_size": 100}).data["results"]
        self.assertTrue(all(d["status"] == "missing" and d["booking"] in own for d in docs))

    def test_deactivating_destination_unpublishes_packages(self):
        c = self.client_for("agent")
        d = Package.objects.get(code="LAM-OLD4").destination
        r = c.patch(f"/api/v1/destinations/{d.id}/", {"status": "inactive"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Package.objects.get(code="LAM-OLD4").status, "draft")

    def test_capacity_cannot_drop_below_booked(self):
        dep = Departure.objects.filter(seats_booked__gt=0).first()
        r = self.client_for("agent").patch(f"/api/v1/departures/{dep.id}/", {"capacity": dep.seats_booked - 1}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("capacity", r.data["error"]["fields"])
