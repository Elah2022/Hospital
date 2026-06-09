from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'operating-rooms', views.OperatingRoomViewSet, basename='operating-room')
router.register(r'surgeries', views.SurgeryViewSet, basename='surgery')
router.register(r'team-members', views.SurgeryTeamMemberViewSet, basename='surgery-team-member')
router.register(r'checklist', views.SurgeryChecklistViewSet, basename='surgery-checklist')

urlpatterns = [
    path('', include(router.urls)),
]
