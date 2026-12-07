from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import InviteToken, User
from apps.audit.services import record_audit_log
from apps.tenants.models import Tenant
from apps.tenants.serializers import TenantSerializer


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "full_name", "role", "is_active", "tenant_id", "created_at")
        read_only_fields = ("id", "email", "role", "is_active", "tenant_id", "created_at")


class MeUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("full_name",)


class CompanySignupSerializer(serializers.Serializer):
    company_name = serializers.CharField(max_length=150)
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    @transaction.atomic
    def create(self, validated_data):
        tenant = Tenant.objects.create(name=validated_data["company_name"].strip())
        user = User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            full_name=validated_data["full_name"].strip(),
            tenant=tenant,
            role=User.Role.ADMIN,
            is_active=True,
        )
        record_audit_log(
            tenant=tenant,
            actor=user,
            action="COMPANY_SIGNED_UP",
            target_type="Tenant",
            target_id=tenant.id,
            metadata={"admin_email": user.email},
        )
        return tenant, user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs["email"].strip().lower()
        password = attrs["password"]
        user = authenticate(request=self.context.get("request"), username=email, password=password)
        if not user:
            raise serializers.ValidationError("Invalid email or password.")
        if not user.is_active:
            raise serializers.ValidationError("Your account has been deactivated.")
        if not user.tenant_id or not user.tenant.is_active:
            raise serializers.ValidationError("Your company account is inactive.")
        attrs["user"] = user
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class InviteCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=User.Role.choices, default=User.Role.STAFF)

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email is already registered.")
        return normalized


class InviteTokenSerializer(serializers.ModelSerializer):
    invited_by_email = serializers.CharField(source="invited_by.email", read_only=True)
    is_valid = serializers.BooleanField(read_only=True)

    class Meta:
        model = InviteToken
        fields = (
            "id",
            "email",
            "role",
            "token",
            "invited_by_email",
            "expires_at",
            "accepted_at",
            "is_valid",
            "created_at",
        )
        read_only_fields = fields


class InviteAcceptSerializer(serializers.Serializer):
    token = serializers.CharField()
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    @transaction.atomic
    def create(self, validated_data):
        try:
            invite = InviteToken.objects.select_for_update().select_related("tenant").get(
                token=validated_data["token"]
            )
        except InviteToken.DoesNotExist as exc:
            raise serializers.ValidationError({"token": "Invalid or expired invite token."}) from exc

        if invite.accepted_at is not None:
            raise serializers.ValidationError({"token": "This invite token has already been used."})
        if invite.expires_at <= timezone.now():
            raise serializers.ValidationError({"token": "This invite token has expired."})
        if not invite.tenant.is_active:
            raise serializers.ValidationError({"token": "This company is no longer active."})
        if User.objects.filter(email__iexact=invite.email).exists():
            raise serializers.ValidationError(
                {"email": "A user with this email already exists in the system."}
            )

        user = User.objects.create_user(
            email=invite.email,
            password=validated_data["password"],
            full_name=validated_data["full_name"].strip(),
            tenant=invite.tenant,
            role=invite.role,
            is_active=True,
        )
        invite.accepted_at = timezone.now()
        invite.save(update_fields=["accepted_at", "updated_at"])

        record_audit_log(
            tenant=invite.tenant,
            actor=user,
            action="USER_INVITE_ACCEPTED",
            target_type="User",
            target_id=user.id,
            metadata={"email": user.email, "role": user.role, "invite_id": str(invite.id)},
        )
        return user


class AdminUserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("full_name", "role", "is_active")

    def validate(self, attrs):
        instance: User = self.instance
        new_role = attrs.get("role", instance.role)
        new_active = attrs.get("is_active", instance.is_active)

        was_active_admin = instance.role == User.Role.ADMIN and instance.is_active
        will_remain_active_admin = new_role == User.Role.ADMIN and new_active

        if was_active_admin and not will_remain_active_admin:
            other_active_admins = (
                User.objects.filter(
                    tenant_id=instance.tenant_id,
                    role=User.Role.ADMIN,
                    is_active=True,
                )
                .exclude(pk=instance.pk)
                .exists()
            )
            if not other_active_admins:
                raise serializers.ValidationError(
                    "Cannot demote or deactivate the last active Admin of the company."
                )
        return attrs


def build_auth_response_payload(user: User) -> dict:
    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": UserSerializer(user).data,
        "tenant": TenantSerializer(user.tenant).data,
    }
