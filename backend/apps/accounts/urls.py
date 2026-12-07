from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import (
    AcceptInviteView,
    CompanySignupView,
    LoginView,
    LogoutView,
    MeView,
    ThrottledTokenRefreshView,
    UserManagementViewSet,
)

router = DefaultRouter()
router.register("users", UserManagementViewSet, basename="user")

urlpatterns = [
    path("auth/signup/", CompanySignupView.as_view(), name="auth-signup"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/token/refresh/", ThrottledTokenRefreshView.as_view(), name="auth-token-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("auth/invites/accept/", AcceptInviteView.as_view(), name="auth-invite-accept"),
    path("", include(router.urls)),
]
