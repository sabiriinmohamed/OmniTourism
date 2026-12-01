from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from . import models


@admin.register(models.User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "is_active", "last_login")
    list_filter = ("role", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (("OmniTourism", {"fields": ("role", "phone")}),)


class ItineraryItemInline(admin.TabularInline):
    model = models.ItineraryItem
    extra = 0


class TravelerBookingInline(admin.TabularInline):
    model = models.TravelerBooking
    extra = 0


@admin.register(models.Itinerary)
class ItineraryAdmin(admin.ModelAdmin):
    list_display = ("title", "package", "booking", "status", "confirmation_code")
    list_filter = ("status",)
    inlines = [ItineraryItemInline]


@admin.register(models.Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("reference", "owner", "departure", "seats", "status", "payment_status", "total_amount")
    list_filter = ("status", "payment_status", "is_group")
    search_fields = ("reference", "contact_name", "contact_email")
    inlines = [TravelerBookingInline]


@admin.register(models.AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "entity", "entity_id", "summary")
    list_filter = ("action", "entity")
    readonly_fields = [f.name for f in models.AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


for m in (models.Destination, models.CancellationPolicy, models.Package, models.Departure, models.SeatHold,
          models.Traveler, models.Quote, models.Payment, models.Supplier, models.SupplierAssignment, models.TravelDocument):
    admin.site.register(m)
