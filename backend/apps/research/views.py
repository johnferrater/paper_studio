from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.db.models import Case, Q, Value, When
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.audit.models import AuditLog, log_action
from apps.collaboration.models import ProjectMembership
from apps.core.access import get_visible_project, visible_projects
from apps.core.permissions import StudentRequiredMixin
from apps.writing.models import ChapterDraft

from .forms import ChapterForm, ProjectForm, ResearchTaskForm
from .models import Chapter, Project, ResearchTask

SORT_OPTIONS = ("updated", "title", "deadline")


class ProjectListView(LoginRequiredMixin, ListView):
    model = Project
    template_name = "research/project_list.html"
    context_object_name = "projects"
    paginate_by = 12

    def get_queryset(self):
        queryset = visible_projects(self.request.user)

        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(owner__username__icontains=query)
                | Q(owner__first_name__icontains=query)
                | Q(owner__last_name__icontains=query)
            )

        status = self.request.GET.get("status", "").strip()
        if status in Project.Status.values:
            queryset = queryset.filter(status=status)

        sort = self.request.GET.get("sort", "updated")
        if sort == "title":
            queryset = queryset.order_by("title")
        elif sort == "deadline":
            queryset = queryset.order_by("deadline", "title")
        else:
            queryset = queryset.order_by("-updated_at")
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["query"] = self.request.GET.get("q", "").strip()
        context["status"] = self.request.GET.get("status", "").strip()
        context["sort"] = self.request.GET.get("sort", "updated")
        context["project_status_choices"] = Project.Status.choices
        return context


class ProjectCreateView(StudentRequiredMixin, CreateView):
    model = Project
    form_class = ProjectForm
    template_name = "research/project_form.html"

    def form_valid(self, form):
        form.instance.owner = self.request.user
        response = super().form_valid(form)
        log_action(
            self.request,
            AuditLog.Action.PROJECT_CREATE,
            obj=self.object,
            new_values={"title": self.object.title, "status": self.object.status},
        )
        return response


class ProjectDetailView(LoginRequiredMixin, DetailView):
    template_name = "research/project_detail.html"
    context_object_name = "project"

    def get_object(self, queryset=None):
        return get_visible_project(self.request.user, self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["chapters"] = self.object.chapters.all()
        context["memberships"] = self.object.memberships.select_related("user").order_by(
            Case(
                When(role=ProjectMembership.Role.LEADER, then=Value(0)),
                default=Value(1),
            ),
            "joined_at",
        )
        context["sources"] = self.object.sources.all()[:5]
        context["citations"] = self.object.citations.all()[:5]
        context["tasks"] = self.object.tasks.select_related("chapter").order_by(
            Case(
                When(priority=ResearchTask.Priority.HIGH, then=Value(0)),
                When(priority=ResearchTask.Priority.NORMAL, then=Value(1)),
                default=Value(2),
            ),
            "due_date",
            "created_at",
        )[:30]
        context["documents"] = self.object.documents.select_related(
            "source", "uploaded_by"
        )[:10]
        context["is_owner"] = self.object.owner_id == self.request.user.id
        context["can_manage_tasks"] = self.request.user.role == "STUDENT"
        context["is_member"] = self.object.memberships.filter(
            user=self.request.user, role=ProjectMembership.Role.MEMBER
        ).exists()
        return context


class ChapterCreateView(LoginRequiredMixin, CreateView):
    model = Chapter
    form_class = ChapterForm
    template_name = "research/chapter_form.html"

    def dispatch(self, request, *args, **kwargs):
        self.project = get_object_or_404(
            visible_projects(request.user), pk=kwargs["project_pk"]
        )
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.project = self.project
        form.instance.status = Chapter.Status.DRAFT
        response = super().form_valid(form)
        log_action(
            self.request,
            AuditLog.Action.CHAPTER_CREATE,
            obj=self.object,
            new_values={
                "title": self.object.title,
                "number": self.object.number,
                "status": self.object.status,
            },
        )
        return response

    def get_success_url(self):
        return reverse("research:project_detail", args=[self.project.pk])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["project"] = self.project
        return context


class ResearchTaskCreateView(StudentRequiredMixin, CreateView):
    model = ResearchTask
    form_class = ResearchTaskForm
    template_name = "research/task_form.html"

    def get(self, request, *args, **kwargs):
        self.project = get_object_or_404(
            visible_projects(request.user), pk=kwargs["project_pk"]
        )
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        self.project = get_object_or_404(
            visible_projects(request.user), pk=kwargs["project_pk"]
        )
        return super().post(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["project"] = self.project
        return kwargs

    def form_valid(self, form):
        form.instance.project = self.project
        form.instance.created_by = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return self.project.get_absolute_url()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["project"] = self.project
        return context


class ResearchTaskUpdateView(StudentRequiredMixin, UpdateView):
    model = ResearchTask
    form_class = ResearchTaskForm
    template_name = "research/task_form.html"
    pk_url_kwarg = "task_pk"

    def get_queryset(self):
        return ResearchTask.objects.filter(
            project__in=visible_projects(self.request.user),
            project_id=self.kwargs["project_pk"],
        ).select_related("project")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["project"] = self.object.project
        return kwargs

    def get_success_url(self):
        return self.object.project.get_absolute_url()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["project"] = self.object.project
        return context


class ResearchQualityCheckView(StudentRequiredMixin, View):
    template_name = "research/quality_check.html"
    max_context_chars = 25_000

    def get(self, request, *args, **kwargs):
        self.project = get_visible_project(request.user, kwargs["project_pk"])
        return render(
            request,
            self.template_name,
            {"project": self.project, "result": ""},
        )

    def post(self, request, *args, **kwargs):
        self.project = get_visible_project(request.user, kwargs["project_pk"])
        from apps.assistant.services import ask_assistant

        prompt = self.build_review_prompt()
        result = ask_assistant(
            self.project,
            [],
            prompt,
            focus="quality_review",
        )
        if result.startswith(
            ("The AI assistant is not configured", "The AI assistant is unavailable")
        ):
            messages.error(request, result)
            return render(
                request,
                self.template_name,
                {"project": self.project, "result": ""},
                status=503,
            )

        log_action(
            request,
            AuditLog.Action.AI_ASSISTANT_USE,
            obj=self.project,
            new_values={
                "focus": "quality_review",
                "reply_length": len(result),
            },
        )
        return render(
            request,
            self.template_name,
            {"project": self.project, "result": result},
        )

    def build_review_prompt(self):
        parts = []
        total_chars = 0

        def append_context(text):
            nonlocal total_chars
            remaining = self.max_context_chars - total_chars
            if remaining <= 0:
                return False
            parts.append(text[:remaining])
            total_chars += min(len(text), remaining)
            return len(text) <= remaining

        append_context(
            "Review this research project using only the supplied materials. "
            "Return prioritized, actionable issues and specific ways to resolve "
            "them. Do not assign a score. Do not assume missing information exists."
        )
        for label, value in (
            ("Project title", self.project.title),
            ("Research field", self.project.research_field or "Not provided"),
            ("Abstract/background", self.project.abstract or "Not provided"),
            ("Objectives", self.project.objectives or "Not provided"),
            ("Research questions", self.project.research_questions or "Not provided"),
        ):
            append_context(f"{label}: {value}")

        chapters = (
            Chapter.objects.filter(project=self.project)
            .order_by("number")
            .prefetch_related(
                Prefetch(
                    "drafts",
                    queryset=ChapterDraft.objects.order_by("-version"),
                    to_attr="quality_check_drafts",
                )
            )
        )
        for chapter in chapters:
            if not append_context(
                f"Chapter {chapter.number}: {chapter.title}; "
                f"status: {chapter.get_status_display()}."
            ):
                break
            drafts = chapter.quality_check_drafts
            if drafts and total_chars < self.max_context_chars:
                excerpt = drafts[0].content[:5000]
                if not append_context(f"Latest saved draft:\n{excerpt}"):
                    break

        sources = self.project.sources.order_by("title")[:25]
        if sources and total_chars < self.max_context_chars:
            source_lines = [
                f"{source.authors or 'Author missing'} ({source.year or 'year missing'}). "
                f"{source.title}; DOI: {source.doi or 'not supplied'}"
                for source in sources
            ]
            append_context("Saved source records:\n" + "\n".join(source_lines))
        citations = self.project.citations.select_related("source").order_by(
            "source__title"
        )[:30]
        if citations and total_chars < self.max_context_chars:
            append_context(
                "Formatted citations:\n"
                + "\n".join(citation.formatted_text for citation in citations)
            )
        return "\n\n".join(parts)
