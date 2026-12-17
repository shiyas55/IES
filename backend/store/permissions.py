"""Role-based permissions for IES School Store & Billing."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from attendance.models import UserProfile
from attendance.permissions import get_user_role, is_super_admin


class StoreDashboardOrReportsPermission(BasePermission):
    """ADMIN, STOREKEEPER, ACCOUNTANT, PRINCIPAL can view store dashboard/reports (not TEACHER/OFFICIAL)."""

    def has_permission(self, request, view) -> bool:
        role = get_user_role(request.user)
        return role in {
            UserProfile.ROLE_ADMIN,
            UserProfile.ROLE_STOREKEEPER,
            UserProfile.ROLE_ACCOUNTANT,
            UserProfile.ROLE_PRINCIPAL,
        }


class StoreCatalogPermission(BasePermission):
    """Viewable by store roles & TEACHER; writable ONLY by Super Admin."""

    def has_permission(self, request, view) -> bool:
        role = get_user_role(request.user)
        if role not in {
            UserProfile.ROLE_ADMIN,
            UserProfile.ROLE_STOREKEEPER,
            UserProfile.ROLE_ACCOUNTANT,
            UserProfile.ROLE_PRINCIPAL,
            UserProfile.ROLE_TEACHER,
        }:
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_super_admin(request.user)


class StoreBillingPermission(BasePermission):
    """Create bills & view sales: Super Admin, STOREKEEPER, TEACHER (class-scoped); ACCOUNTANT/PRINCIPAL read-only."""

    def has_permission(self, request, view) -> bool:
        role = get_user_role(request.user)
        if role not in {
            UserProfile.ROLE_ADMIN,
            UserProfile.ROLE_STOREKEEPER,
            UserProfile.ROLE_ACCOUNTANT,
            UserProfile.ROLE_PRINCIPAL,
            UserProfile.ROLE_TEACHER,
        }:
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_super_admin(request.user) or role in {
            UserProfile.ROLE_STOREKEEPER,
            UserProfile.ROLE_TEACHER,
        }


class StorePaymentCollectionPermission(BasePermission):
    """Collect pending payments: Super Admin, STOREKEEPER, ACCOUNTANT."""

    def has_permission(self, request, view) -> bool:
        role = get_user_role(request.user)
        if request.method in SAFE_METHODS:
            return role in {
                UserProfile.ROLE_ADMIN,
                UserProfile.ROLE_STOREKEEPER,
                UserProfile.ROLE_ACCOUNTANT,
                UserProfile.ROLE_PRINCIPAL,
            }
        return is_super_admin(request.user) or role in {
            UserProfile.ROLE_STOREKEEPER,
            UserProfile.ROLE_ACCOUNTANT,
        }


class StoreAdminOnlyPermission(BasePermission):
    """Stock adjustments, returns/cancellations, suppliers, settings: Super Admin ONLY for writes."""

    def has_permission(self, request, view) -> bool:
        role = get_user_role(request.user)
        if request.method in SAFE_METHODS:
            return role in {
                UserProfile.ROLE_ADMIN,
                UserProfile.ROLE_STOREKEEPER,
                UserProfile.ROLE_ACCOUNTANT,
                UserProfile.ROLE_PRINCIPAL,
            }
        return is_super_admin(request.user)
