from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed


class TenantAwareJWTAuthentication(JWTAuthentication):
    """Validate that authenticated JWT users are active and belong to an active tenant."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if not user.is_active:
            raise AuthenticationFailed("User account is deactivated.", code="user_inactive")
        if not user.tenant_id or not user.tenant.is_active:
            raise AuthenticationFailed("Tenant account is missing or inactive.", code="tenant_inactive")
        return user


class TenantAwareJWTAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "apps.accounts.authentication.TenantAwareJWTAuthentication"
    name = "bearerAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
