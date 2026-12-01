"""Server-side role-based access control."""
from rest_framework.permissions import SAFE_METHODS, BasePermission


def role(user):
    if not user or not user.is_authenticated:
        return None
    return "admin" if user.is_superuser else user.role


class IsAdmin(BasePermission):
    message = "Only administrators can perform this action."

    def has_permission(self, request, view):
        return role(request.user) == "admin"


class IsAgentOrAdmin(BasePermission):
    message = "Only travel agents or administrators can perform this action."

    def has_permission(self, request, view):
        return role(request.user) in ("agent", "admin")


class CatalogPermission(BasePermission):
    """Everyone signed in may read the catalog; agents/admins may write."""

    message = "Only travel agents or administrators can change the catalog."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return role(request.user) in ("agent", "admin")


class SupplierDirectoryPermission(BasePermission):
    """Agents/admins read suppliers; only admins create/edit them."""

    message = "You do not have permission to manage suppliers."

    def has_permission(self, request, view):
        r = role(request.user)
        if request.method in SAFE_METHODS:
            return r in ("agent", "admin", "supplier")
        return r == "admin"
