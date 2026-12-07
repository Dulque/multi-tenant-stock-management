import logging

import django_filters
from django.db import transaction
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.models import InviteToken, User
from apps.accounts.serializers import (
    AdminUserUpdateSerializer,
    CompanySignupSerializer,
    InviteAcceptSerializer,
    InviteCreateSerializer,
    InviteTokenSerializer,
    LoginSerializer,
    LogoutSerializer,
    MeUpdateSerializer,
    UserSerializer,
    build_auth_response_payload,
)
from apps.audit.services import record_audit_log
from apps.core.mixins import TenantScopedViewSetMixin
from apps.core.permissions import IsSameTenantActiveUser, IsTenantAdmin
from apps.tenants.serializers import TenantSerializer

logger = logging.getLogger(__name__)


class CompanySignupView(APIView):
    permission_classes = (AllowAny,)
    throttle_scope = "auth"
    serializer_class = CompanySignupSerializer

    @extend_schema(request=CompanySignupSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = CompanySignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _, user = serializer.save()
        return Response(build_auth_response_payload(user), status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = (AllowAny,)
    throttle_scope = "auth"
    serializer_class = LoginSerializer

    @extend_schema(request=LoginSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        return Response(build_auth_response_payload(user), status=status.HTTP_200_OK)


class ThrottledTokenRefreshView(TokenRefreshView):
    permission_classes = (AllowAny,)
    throttle_scope = "auth"


class LogoutView(APIView):
    permission_classes = (IsSameTenantActiveUser,)
    serializer_class = LogoutSerializer

    @extend_schema(request=LogoutSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            token.blacklist()
        except TokenError:
            return Response({"detail": "Invalid or expired refresh token."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Logged out successfully."}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = (IsSameTenantActiveUser,)
    serializer_class = MeUpdateSerializer

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response(
            {
                "user": UserSerializer(request.user).data,
                "tenant": TenantSerializer(request.user.tenant).data,
            }
        )

    @extend_schema(request=MeUpdateSerializer, responses={200: OpenApiTypes.OBJECT})
    def patch(self, request):
        serializer = MeUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {
                "user": UserSerializer(request.user).data,
                "tenant": TenantSerializer(request.user.tenant).data,
            }
        )


class AcceptInviteView(APIView):
    permission_classes = (AllowAny,)
    throttle_scope = "auth"
    serializer_class = InviteAcceptSerializer

    @extend_schema(request=InviteAcceptSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = InviteAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(build_auth_response_payload(user), status=status.HTTP_201_CREATED)


class UserFilter(django_filters.FilterSet):
    role = django_filters.ChoiceFilter(choices=User.Role.choices)
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = User
        fields = ("role", "is_active")


class UserManagementViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = User.objects.all()
    permission_classes = (IsTenantAdmin,)
    filterset_class = UserFilter
    search_fields = ("email", "full_name")
    ordering_fields = ("created_at", "email", "role")
    ordering = ("created_at",)
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_serializer_class(self):
        if self.action in ("partial_update", "update"):
            return AdminUserUpdateSerializer
        return UserSerializer

    @transaction.atomic
    def perform_update(self, serializer):
        instance: User = self.get_object()
        before = {"role": instance.role, "is_active": instance.is_active, "full_name": instance.full_name}
        updated = serializer.save()

        if before["role"] != updated.role:
            record_audit_log(
                tenant=self.request.user.tenant,
                actor=self.request.user,
                action="USER_ROLE_CHANGED",
                target_type="User",
                target_id=updated.id,
                metadata={"email": updated.email, "from_role": before["role"], "to_role": updated.role},
            )
        if before["is_active"] != updated.is_active:
            record_audit_log(
                tenant=self.request.user.tenant,
                actor=self.request.user,
                action="USER_STATUS_CHANGED",
                target_type="User",
                target_id=updated.id,
                metadata={
                    "email": updated.email,
                    "from_active": before["is_active"],
                    "to_active": updated.is_active,
                },
            )

    @action(detail=False, methods=["post"], url_path="invite")
    @transaction.atomic
    def invite(self, request):
        serializer = InviteCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        invite = InviteToken.objects.create(
            tenant=request.user.tenant,
            email=serializer.validated_data["email"],
            role=serializer.validated_data["role"],
            invited_by=request.user,
        )
        invite_link = f"/invite/accept?token={invite.token}"
        logger.info("Tenant invite created for %s (%s): %s", invite.email, invite.role, invite_link)

        record_audit_log(
            tenant=request.user.tenant,
            actor=request.user,
            action="USER_INVITED",
            target_type="InviteToken",
            target_id=invite.id,
            metadata={"email": invite.email, "role": invite.role},
        )
        data = InviteTokenSerializer(invite).data
        data["invite_link"] = invite_link
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="invites")
    def invites(self, request):
        qs = InviteToken.objects.filter(tenant_id=request.user.tenant_id).select_related("invited_by")
        page = self.paginate_queryset(qs)
        if page is not None:
            return self.get_paginated_response(InviteTokenSerializer(page, many=True).data)
        return Response(InviteTokenSerializer(qs, many=True).data)
