"""Role-based permissions for school administrators, principals, and viewers."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from attendance.models import UserProfile


def get_user_role(user) -> str:
    if not user or not user.is_authenticated:
        return ""
    if user.is_superuser:
        return UserProfile.ROLE_ADMIN
    profile = getattr(user, "profile", None)
    return profile.role if profile else UserProfile.ROLE_VIEWER


class IsAdminRole(BasePermission):
    """Allow full access only to ADMIN users or superusers."""

    def has_permission(self, request, view) -> bool:
        return get_user_role(request.user) == UserProfile.ROLE_ADMIN


class IsAdminOrPrincipalReadOnly(BasePermission):
    """Allow authenticated users to read, and ADMIN/PRINCIPAL to trigger actions or ADMIN to write."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return get_user_role(request.user) == UserProfile.ROLE_ADMIN


class IsNotReportViewer(BasePermission):
    """Allow authenticated non-report-only users; block REPORT_VIEWER from non-report views."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        return get_user_role(request.user) != UserProfile.ROLE_REPORT_VIEWER


class IsAdminOrNonReportReadOnly(BasePermission):
    """Like IsAdminOrPrincipalReadOnly, but blocks REPORT_VIEWER even on SAFE_METHODS."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        role = get_user_role(request.user)
        if role == UserProfile.ROLE_REPORT_VIEWER:
            return False
        if request.method in SAFE_METHODS:
            return True
        return role == UserProfile.ROLE_ADMIN
