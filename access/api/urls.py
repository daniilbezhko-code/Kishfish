from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("departments", views.DepartmentViewSet, basename="department")
router.register("employees", views.EmployeeViewSet, basename="employee")
router.register("resources", views.ResourceViewSet, basename="resource")
router.register("grants", views.GrantViewSet, basename="grant")
router.register("audit", views.AuditViewSet, basename="audit")

urlpatterns = [
    path("access/check/", views.AccessCheckView.as_view(), name="access-check"),
    *router.urls,
]
