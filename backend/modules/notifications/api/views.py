# AI contribution: 50% or more AI-generated
"""Admin-only access to failed email metadata."""

from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import BasePermission

from modules.accounts.queries import is_admin
from modules.notifications.models import EmailLog


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return is_admin(request.user)


class FailedEmailSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailLog
        fields = ("id", "to_email", "template_key", "created_at")
        read_only_fields = fields


class FailedEmailPagination(PageNumberPagination):
    page_size = 20


@method_decorator(never_cache, name="dispatch")
class FailedEmailListView(generics.ListAPIView):
    serializer_class = FailedEmailSerializer
    permission_classes = (IsAdmin,)
    pagination_class = FailedEmailPagination
    http_method_names = ("get", "head", "options")

    def get_queryset(self):
        return EmailLog.objects.filter(
            Q(status=EmailLog.Status.FAILED) | Q(bounced_at__isnull=False)
        ).order_by("-created_at", "-id")
