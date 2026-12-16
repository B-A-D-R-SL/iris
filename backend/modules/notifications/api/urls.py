# AI contribution: 50% or more AI-generated
from django.urls import path

from modules.notifications.api.views import FailedEmailListView

urlpatterns = [path("", FailedEmailListView.as_view(), name="failed-email-list")]
