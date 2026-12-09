from django.contrib import admin
from django.conf import settings
from django.http import Http404, HttpResponse
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.views import TokenRefreshView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from tracker import views, auth
from tracker.demo import DemoReplay
from tracker import schema  # attach explicit OpenAPI schemas before the router is built

router = DefaultRouter()
router.register("lifts", views.LiftViewSet, basename="lift")
router.register("workouts", views.WorkoutViewSet, basename="workout")
router.register("jobs", views.JobViewSet, basename="job")
router.register("forecasts", views.ForecastViewSet, basename="forecast")

def web_app(request):
    index = settings.WEB_DIST / "index.html"
    if not index.is_file():
        raise Http404("Web app has not been built.")
    response = HttpResponse(index.read_bytes(), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-store"
    return response

api = [
    path("demo/replay/", DemoReplay.as_view()),
    path("auth/register/", auth.AuthView.as_view(action="register")),
    path("auth/login/", auth.AuthView.as_view(action="login")),
    path("auth/recover/", auth.AuthView.as_view(action="recover")),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("auth/logout/", auth.LogoutView.as_view()),
    path("auth/recovery-key/", auth.RecoveryKeyView.as_view()),
    path("me/", views.ProfileView.as_view()),
    path("operations/<uuid:operation_id>/undo/", views.UndoView.as_view()),
    path("uploads/", views.UploadView.as_view()),
    path("uploads/<uuid:upload_id>/inspect/", views.UploadInspectView.as_view()),
    path("imports/preview/", views.PreviewView.as_view()),
    path("imports/<uuid:preview_id>/commit/", views.CommitView.as_view()),
    path("imports/<uuid:preview_id>/errors/", views.PreviewErrorsView.as_view()),
    path("exports/<str:kind>/", views.ExportView.as_view()),
    path("", include(router.urls)),
]
urlpatterns = [path("", web_app), path("health/", views.health), path("api/v1/", include(api)),
    path("api/schema/", SpectacularAPIView.as_view(permission_classes=[AllowAny], authentication_classes=[]), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[AllowAny], authentication_classes=[]), name="swagger-ui")]
if settings.ENABLE_ADMIN:
    urlpatterns.append(path("admin/", admin.site.urls))
