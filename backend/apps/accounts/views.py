import logging
import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.views import LoginView, PasswordResetView
from django.contrib.auth.views import LoginView, PasswordResetView
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver
from django.http import Http404
from django.db.models import (
    Case,
    Count,
    ExpressionWrapper,
    F,
    IntegerField,
    Value,
    When,
)
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.audit.models import AuditLog, log_action
from apps.collaboration.models import ProjectMembership
from apps.core.permissions import (
    AdminRequiredMixin,
    StudentRequiredMixin,
    TeacherRequiredMixin,
)
from apps.notifications.services import notify
from apps.research.models import Chapter, Project
from apps.research.models import ResearchTask
from apps.sources.models import ResearchDocument
from apps.writing.models import ChapterReview

from .forms import StudentSignUpForm
from .models import User
from .services import check_password_reset_rate_limit

logger = logging.getLogger(__name__)

ROLE_HOME = {
    "STUDENT": "student_dashboard",
    "TEACHER": "teacher_dashboard",
    "ADMIN": "admin_dashboard",
}


def home_for(user):
    return ROLE_HOME.get(user.role, "login")


def home(request):
    if request.user.is_authenticated:
        return redirect(home_for(request.user))
    return redirect("login")


class RoleLoginView(LoginView):
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request, AuditLog.Action.LOGIN)
        return response

    def form_invalid(self, form):
        log_action(
            self.request,
            AuditLog.Action.LOGIN_FAILED,
            success=False,
            error_message="Invalid login credentials.",
        )
        return super().form_invalid(form)

    def get_success_url(self):
        return self.get_redirect_url() or reverse(home_for(self.request.user))


class RateLimitedPasswordResetView(PasswordResetView):
    """Password reset view with a per-email rate limit.

    Django 5.2 has no built-in rate limit on repeated password-reset
    requests, so the view adds one on top of the built-in flow. The
    message shown when the limit is reached does not reveal whether an
    account exists for the entered email address.
    """

    def form_valid(self, form):
        email = form.cleaned_data["email"].strip().lower()
        if not check_password_reset_rate_limit(email):
            form.add_error(
                None,
                _("Too many password reset requests. Please wait and try again later."),
            )
            return self.form_invalid(form)
        if not User.objects.filter(email__iexact=email).exists():
            logger.warning("Password reset requested for email with no account: %s", email)
        log_action(
            self.request,
            AuditLog.Action.PASSWORD_RESET_REQUESTED,
            success=True,
        )
        return super().form_valid(form)


class RegisterView(FormView):
    template_name = "accounts/register.html"
    form_class = StudentSignUpForm
    success_url = reverse_lazy("student_dashboard")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(home_for(request.user))
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        auth_login(self.request, user, backend=settings.AUTHENTICATION_BACKENDS[0])
        log_action(self.request, AuditLog.Action.REGISTER, obj=user)
        return redirect(home_for(user))


class StudentDashboardView(StudentRequiredMixin, TemplateView):
    template_name = "student/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        projects = Project.objects.filter(
            Q(owner=user) | Q(memberships__user=user)
        ).distinct()
        project_summaries = projects.annotate(
            chapter_count=Count("chapters", distinct=True),
            approved_chapter_count=Count(
                "chapters",
                filter=Q(chapters__status=Chapter.Status.APPROVED),
                distinct=True,
            ),
            revision_chapter_count=Count(
                "chapters",
                filter=Q(chapters__status=Chapter.Status.REVISION),
                distinct=True,
            ),
            for_review_chapter_count=Count(
                "chapters",
                filter=Q(chapters__status=Chapter.Status.FOR_REVIEW),
                distinct=True,
            ),
            editable_chapter_count=Count(
                "chapters",
                filter=Q(
                    chapters__status__in=(
                        Chapter.Status.DRAFT,
                        Chapter.Status.REVISION,
                    )
                ),
                distinct=True,
            ),
            source_count=Count("sources", distinct=True),
            citation_count=Count("citations", distinct=True),
            active_task_count=Count(
                "tasks",
                filter=Q(
                    tasks__status__in=(
                        ResearchTask.Status.TODO,
                        ResearchTask.Status.IN_PROGRESS,
                    )
                ),
                distinct=True,
            ),
        ).annotate(
            progress_percent=Case(
                When(chapter_count=0, then=Value(0)),
                default=ExpressionWrapper(
                    100 * F("approved_chapter_count") / F("chapter_count"),
                    output_field=IntegerField(),
                ),
                output_field=IntegerField(),
            )
        )
        project_rows = list(
            project_summaries.select_related("owner", "adviser")[:5]
        )
        for project in project_rows:
            if project.owner_id != user.pk:
                project.next_step = "Coordinate with the project owner"
            elif project.revision_chapter_count:
                project.next_step = "Address adviser feedback"
            elif project.active_task_count:
                project.next_step = "Complete a pending research task"
            elif not project.chapter_count:
                project.next_step = "Create your chapter outline"
            elif project.editable_chapter_count:
                project.next_step = "Continue drafting a chapter"
            elif project.for_review_chapter_count:
                project.next_step = "Work on other research while chapters are reviewed"
            elif not project.source_count:
                project.next_step = "Add and review your sources"
            elif not project.citation_count:
                project.next_step = "Format your references"
            else:
                project.next_step = "Review your manuscript checklist"

        context["projects"] = project_rows
        context["project_count"] = projects.count()
        context["chapters"] = (
            Chapter.objects.filter(
                project__in=projects,
                status__in=(Chapter.Status.DRAFT, Chapter.Status.REVISION),
            )
            .select_related("project")
            .order_by("-updated_at", "project__title", "number")[:8]
        )
        context["chapter_count"] = Chapter.objects.filter(
            project__in=projects
        ).count()
        revision_chapters = Chapter.objects.filter(
            project__in=projects, status=Chapter.Status.REVISION
        ).select_related("project")
        context["revision_chapters"] = revision_chapters
        context["revision_count"] = revision_chapters.count()
        context["source_count"] = projects.aggregate(
            total=Count("sources", distinct=True)
        )["total"]
        context["citation_count"] = projects.aggregate(
            total=Count("citations", distinct=True)
        )["total"]
        active_tasks = ResearchTask.objects.filter(
            project__in=projects,
            status__in=(ResearchTask.Status.TODO, ResearchTask.Status.IN_PROGRESS),
        ).select_related("project", "chapter")
        task_priority_order = Case(
            When(priority=ResearchTask.Priority.HIGH, then=Value(0)),
            When(priority=ResearchTask.Priority.NORMAL, then=Value(1)),
            default=Value(2),
        )
        context["pending_task_count"] = active_tasks.count()
        context["pending_tasks"] = active_tasks.order_by(
            F("due_date").asc(nulls_last=True),
            task_priority_order,
            "created_at",
        )[:6]
        context["upcoming_tasks"] = (
            active_tasks.filter(due_date__isnull=False)
            .order_by("due_date", task_priority_order)[:5]
        )
        context["upcoming_deadlines"] = (
            projects.exclude(status=Project.Status.ARCHIVED)
            .filter(deadline__gte=timezone.localdate())
            .select_related("owner")
            .order_by("deadline")[:5]
        )
        context["recent_documents"] = (
            ResearchDocument.objects.filter(project__in=projects)
            .select_related("project")
            .order_by("-created_at")[:5]
        )
        context["teacher_feedback"] = (
            ChapterReview.objects.filter(
                chapter__project__in=projects,
            )
            .exclude(feedback="")
            .select_related("chapter", "chapter__project", "reviewer")
            .order_by("-created_at")[:4]
        )
        context["notifications"] = user.notifications.all()[:5]
        return context


class TeacherDashboardView(TeacherRequiredMixin, TemplateView):
    template_name = "teacher/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        advised = Project.objects.filter(adviser=user).select_related("owner")
        pending = Chapter.objects.filter(
            project__in=advised, status=Chapter.Status.FOR_REVIEW
        ).select_related("project")
        owner_ids = set(advised.values_list("owner_id", flat=True))
        member_ids = set(
            ProjectMembership.objects.filter(project__in=advised).values_list(
                "user_id", flat=True
            )
        )
        context.update(
            {
                "projects": advised[:5],
                "project_count": advised.count(),
                "pending_chapters": pending[:8],
                "pending_count": pending.count(),
                "student_count": len(owner_ids | member_ids),
                "notifications": user.notifications.all()[:5],
            }
        )
        return context


class TeacherSubmissionsView(TeacherRequiredMixin, View):
    template_name = "teacher/submissions.html"

    def get(self, request):
        return render(request, self.template_name, self.get_context(request))

    def get_context(self, request):
        chapters = (
            Chapter.objects.filter(
                project__adviser=request.user,
                status=Chapter.Status.FOR_REVIEW,
            )
            .select_related("project", "project__owner")
            .order_by("project__title", "number")
        )
        selected = None
        draft = None
        reviews = []
        selected_id = self.request.GET.get("chapter")
        if selected_id:
            selected = get_object_or_404(chapters, pk=selected_id)
            draft = selected.submitted_draft or selected.current_draft
            reviews = selected.reviews.select_related("reviewer")

        return {
            "chapters": chapters,
            "selected": selected,
            "draft": draft,
            "reviews": reviews,
        }

    def post(self, request):
        grammar = (
            Chapter.objects.filter(project__adviser=request.user)
            .select_related("project")
        )
        chapter = get_object_or_404(grammar, pk=request.POST.get("chapter"))
        decision = request.POST.get("decision")
        valid = {
            ChapterReview.Decision.APPROVED,
            ChapterReview.Decision.REVISION,
        }
        if decision not in valid:
            messages.error(request, "Invalid review action.")
            return redirect("teacher_submissions")
        if chapter.status != Chapter.Status.FOR_REVIEW:
            messages.error(
                request, "Only chapters awaiting review can be reviewed."
            )
            return redirect("teacher_submissions")

        feedback = request.POST.get("feedback", "").strip()

        with transaction.atomic():
            locked_project = Project.objects.select_for_update().get(
                pk=chapter.project_id
            )
            if locked_project.adviser_id != request.user.pk:
                raise Http404

            locked = Chapter.objects.select_for_update().get(pk=chapter.pk)
            if locked.status != Chapter.Status.FOR_REVIEW:
                messages.error(
                    request, "This chapter is no longer awaiting review."
                )
                return redirect("teacher_submissions")

            ChapterReview.objects.create(
                chapter=locked,
                draft=locked.submitted_draft or locked.current_draft,
                reviewer=request.user,
                decision=decision,
                feedback=feedback,
            )
            log_action(
                request,
                AuditLog.Action.CHAPTER_REVIEW,
                obj=locked,
                previous_values={"status": Chapter.Status.FOR_REVIEW},
                new_values={"status": locked.status, "decision": decision},
            )
            locked.status = (
                Chapter.Status.APPROVED
                if decision == ChapterReview.Decision.APPROVED
                else Chapter.Status.REVISION
            )
            locked.save(update_fields=["status", "updated_at"])

            if decision == ChapterReview.Decision.APPROVED:
                message = f"Your {locked} was approved."
            else:
                message = f"Revision requested for {locked}."
                if feedback:
                    message += f" Feedback: {feedback}"
            notify(
                locked.project.owner,
                message[:255],
                reverse("writing:chapter_edit", args=[locked.pk]),
            )

        messages.success(request, f"Feedback saved for {chapter}.")
        return redirect("teacher_submissions")


class AdminDashboardView(AdminRequiredMixin, TemplateView):
    template_name = "admin_panel/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "total_users": User.objects.count(),
                "students": User.objects.filter(role=User.Role.STUDENT).count(),
                "teachers": User.objects.filter(role=User.Role.TEACHER).count(),
                "admins": User.objects.filter(role=User.Role.ADMIN).count(),
                "project_count": Project.objects.count(),
                "recent_projects": Project.objects.select_related("owner")[:5],
                "notifications": self.request.user.notifications.all()[:5],
                "assistant_configured": bool(
                    os.environ.get("OPENAI_API_KEY", "").strip()
                ),
            }
        )
        return context


@receiver(user_logged_out)
def log_user_logout(sender, request, user, **kwargs):
    """Log when a user logs out."""
    if request and user:
        log_action(request, AuditLog.Action.LOGOUT, obj=user)
