from django.contrib import admin

from attendance.models import (
    AttendancePolicy,
    AttendanceRecord,
    AuditLog,
    Department,
    Device,
    Employee,
    Holiday,
    LeaveRecord,
    RawPunchLog,
    Shift,
    SyncLog,
    UserProfile,
    WhatsAppConfig,
    WhatsAppDeliveryLog,
)

admin.site.register(UserProfile)
admin.site.register(Department)
admin.site.register(Shift)
admin.site.register(Device)
admin.site.register(Employee)
admin.site.register(RawPunchLog)
admin.site.register(AttendanceRecord)
admin.site.register(AttendancePolicy)
admin.site.register(Holiday)
admin.site.register(LeaveRecord)
admin.site.register(SyncLog)
admin.site.register(AuditLog)
admin.site.register(WhatsAppConfig)
admin.site.register(WhatsAppDeliveryLog)
