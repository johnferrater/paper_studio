"""Audit log views for administrators."""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.generic import DetailView, ListView

from apps.core.permissions import AdminRequiredMixin

from .models import AuditLog


class AuditLogListView(AdminRequiredMixin, ListView):
    """List audit records with filtering and search."""

    model = AuditLog
    template_name = "audit/log_list.html"
    context_object_name = "logs"
    paginate_by = 50

    def get_queryset(self):
        queryset = AuditLog.objects.select_related("actor", "content_type").all()

        user = self.request.GET.get("user", "").strip()
        if user:
            queryset = queryset.filter(actor__username__icontains=user)

        role = self.request.GET.get("role", "").strip()
        if role:
            queryset = queryset.filter(actor_role=role)

        action = self.request.GET.get("action", "").strip()
        if action:
            queryset = queryset.filter(action=action)

        date_from = self.request.GET.get("date_from", "").strip()
        if date_from:
            queryset = queryset.filter(timestamp__date__gte=date_from)

        date_to = self.request.GET.get("date_to", "").strip()
        if date_to:
            queryset = queryset.filter(timestamp__date__lte=date_to)

        q = self.request.GET.get("q", "").strip()
        if q:
            queryset = queryset.filter(
                Q(object_repr__icontains=q)
                | Q(actor__username__icontains=q)
                | Q(action__icontains=q)
            )

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["user_filter"] = self.request.GET.get("user", "").strip()
        context["role_filter"] = self.request.GET.get("role", "").strip()
        context["action_filter"] = self.request.GET.get("action", "").strip()
        context["date_from"] = self.request.GET.get("date_from", "").strip()
        context["date_to"] = self.request.GET.get("date_to", "").strip()
        context["q"] = self.request.GET.get("q", "").strip()
        context["actions"] = AuditLog.Action.choices
        return context


class AuditLogDetailView(AdminRequiredMixin, DetailView):
    """Show details of one audit record."""

    model = AuditLog
    template_name = "audit/log_detail.html"
    context_object_name = "log"
    pk_url_kwarg = "pk"

    def get_object(self, queryset=None):
        return get_object_or_404(AuditLog, pk=self.kwargs["pk"])