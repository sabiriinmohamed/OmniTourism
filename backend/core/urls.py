from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

router = DefaultRouter()
router.register("users", views.UserViewSet, basename="user")
router.register("customers", views.CustomerViewSet, basename="customer")
router.register("destinations", views.DestinationViewSet, basename="destination")
router.register("cancellation-policies", views.CancellationPolicyViewSet, basename="cancellation-policy")
router.register("packages", views.PackageViewSet, basename="package")
router.register("departures", views.DepartureViewSet, basename="departure")
router.register("travelers", views.TravelerViewSet, basename="traveler")
router.register("holds", views.SeatHoldViewSet, basename="hold")
router.register("quotes", views.QuoteViewSet, basename="quote")
router.register("bookings", views.BookingViewSet, basename="booking")
router.register("payments", views.PaymentViewSet, basename="payment")
router.register("documents", views.TravelDocumentViewSet, basename="document")
router.register("itineraries", views.ItineraryViewSet, basename="itinerary")
router.register("itinerary-items", views.ItineraryItemViewSet, basename="itinerary-item")
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("supplier-assignments", views.SupplierAssignmentViewSet, basename="supplier-assignment")
router.register("audit-logs", views.AuditLogViewSet, basename="audit-log")

urlpatterns = [
    path("health/", views.health, name="health"),
    path("auth/login/", views.LoginView.as_view(), name="login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/logout/", views.LogoutView.as_view(), name="logout"),
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("me/", views.MeView.as_view(), name="me"),
    path("reports/summary/", views.ReportsView.as_view(), name="reports-summary"),
    path("", include(router.urls)),
]
