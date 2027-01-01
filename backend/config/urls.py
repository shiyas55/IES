"""URL routing for Irshad English School Smart Attendance Automation."""

from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path, re_path
from django.views.static import serve


def spa_index(request):
    index_file = settings.FRONTEND_DIST_DIR / "index.html"
    if index_file.exists():
        resp = HttpResponse(index_file.read_text(encoding="utf-8"), content_type="text/html")
        resp["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return resp
    return HttpResponse(
        "<h2>Irshad English School Attendance API is running.</h2>"
        "<p>Frontend build not found at frontend/dist/index.html. "
        "Run <code>npm run build</code> in <code>frontend/</code> or start the Vite dev server.</p>",
        content_type="text/html",
    )


urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/students/", include("students.urls")),
    path("api/store/", include("store.urls")),
    path("api/campus/", include("campus.urls")),
    path("api/", include("attendance.urls")),
]

if settings.FRONTEND_DIST_DIR.exists():
    urlpatterns += [
        re_path(
            r"^assets/(?P<path>.*)$",
            serve,
            {"document_root": str(settings.FRONTEND_DIST_DIR / "assets")},
        ),
        re_path(
            r"^icons/(?P<path>.*)$",
            serve,
            {"document_root": str(settings.FRONTEND_DIST_DIR / "icons")},
        ),
        path(
            "manifest.webmanifest",
            serve,
            {"path": "manifest.webmanifest", "document_root": str(settings.FRONTEND_DIST_DIR)},
        ),
        path(
            "teacher-manifest.webmanifest",
            serve,
            {"path": "teacher-manifest.webmanifest", "document_root": str(settings.FRONTEND_DIST_DIR)},
        ),
        path(
            "sw.js",
            serve,
            {"path": "sw.js", "document_root": str(settings.FRONTEND_DIST_DIR)},
        ),
        path(
            "favicon.ico",
            serve,
            {"path": "favicon.ico", "document_root": str(settings.FRONTEND_DIST_DIR)},
        ),
    ]

urlpatterns += [
    re_path(
        r"^(?!api/|django-admin/|assets/|icons/|manifest\.webmanifest$|sw\.js$|favicon\.ico$).*$",
        spa_index,
    ),
]
