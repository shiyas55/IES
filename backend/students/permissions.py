"""Role-based permissions for Central Student Database and Student Attendance."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from attendance.models import UserProfile
from attendance.permissions import get_user_role, is_super_admin


class CanAccessStudentsBilling(BasePermission):
    """Read-only for authorized roles; student edits strictly restricted to Super Admin."""

    def has_permission(self, request, view) -> bool:
        role = get_user_role(request.user)
        if not role or role in {UserProfile.ROLE_REPORT_VIEWER, UserProfile.ROLE_OFFICIAL}:
            return False
        if request.method in SAFE_METHODS:
            return role in {
                UserProfile.ROLE_ADMIN,
                UserProfile.ROLE_PRINCIPAL,
                UserProfile.ROLE_STOREKEEPER,
                UserProfile.ROLE_ACCOUNTANT,
                UserProfile.ROLE_TEACHER,
                UserProfile.ROLE_VIEWER,
            }
        return is_super_admin(request.user)


class IsStudentAdmin(BasePermission):
    """Strictly Super Admin ONLY for student creation, CSV import, promotion, and edits."""

    def has_permission(self, request, view) -> bool:
        return is_super_admin(request.user)


class CanMarkStudentAttendance(BasePermission):
    """Allow ADMIN, PRINCIPAL, TEACHER to view; Super Admin and assigned TEACHER to mark attendance."""

    def has_permission(self, request, view) -> bool:
        role = get_user_role(request.user)
        if not role or role in {UserProfile.ROLE_REPORT_VIEWER, UserProfile.ROLE_OFFICIAL}:
            return False
        if request.method in SAFE_METHODS:
            return role in {
                UserProfile.ROLE_ADMIN,
                UserProfile.ROLE_PRINCIPAL,
                UserProfile.ROLE_TEACHER,
                UserProfile.ROLE_VIEWER,
            }
        return is_super_admin(request.user) or role == UserProfile.ROLE_TEACHER
