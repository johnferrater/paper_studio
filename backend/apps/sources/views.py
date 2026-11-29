from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import FileResponse
from django.db.models import Exists, F, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import ListView

from apps.audit.models import AuditLog, log_action
from apps.core.access import get_visible_project, visible_projects

from .forms import ResearchDocumentForm, SourceForm
from .models import ResearchDocument, Source


class SourceListView(LoginRequiredMixin, ListView):
    model = Source
    template_name = "sources/source_list.html"
    context_object_name = "sources"
    paginate_by = 15

    def get_queryset(self):
        matching_source = Source.objects.filter(
            project_id=OuterRef("project_id"),
            title__iexact=OuterRef("title"),
            authors__iexact=OuterRef("authors"),
        ).exclude(pk=OuterRef("pk"))
        queryset = Source.objects.filter(
            project__in=visible_projects(self.request.user)
        ).select_related("project").annotate(
            possible_duplicate=Exists(matching_source)
        )

        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(authors__icontains=query)
                | Q(publisher__icontains=query)
                | Q(doi__icontains=query)
            )

        source_type = self.request.GET.get("type", "").strip()
        if source_type in Source.SourceType.values:
            queryset = queryset.filter(source_type=source_type)

        sort = self.request.GET.get("sort", "recent")
        if sort == "title":
            queryset = queryset.order_by("title")
        elif sort == "year":
            queryset = queryset.order_by(F("year").asc(nulls_last=True), "title")
        else:
            queryset = queryset.order_by("-created_at")
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["query"] = self.request.GET.get("q", "").strip()
        context["source_type"] = self.request.GET.get("type", "").strip()
        context["sort"] = self.request.GET.get("sort", "recent")
        context["source_type_choices"] = Source.SourceType.choices
        return context


@login_required
def source_create(request, project_pk):
    project = get_visible_project(request.user, project_pk)
    if request.method == "POST":
        form = SourceForm(request.POST)
        if form.is_valid():
            source = form.save(commit=False)
            source.project = project
            source.created_by = request.user
            source.save()
            log_action(
                request,
                AuditLog.Action.SOURCE_CREATE,
                obj=source,
                new_values={
                    "title": source.title,
                    "source_type": source.source_type,
                    "year": source.year,
                },
            )
            return redirect(project.get_absolute_url())
    else:
        form = SourceForm()

    return render(
        request,
        "sources/source_form.html",
        {"form": form, "project": project},
    )


@login_required
def document_upload(request, project_pk):
    if request.user.role != "STUDENT":
        raise PermissionDenied
    project = get_visible_project(request.user, project_pk)
    if request.method == "POST":
        form = ResearchDocumentForm(
            request.POST,
            request.FILES,
            project=project,
        )
        if form.is_valid():
            document = form.save(commit=False)
            document.project = project
            document.uploaded_by = request.user
            document.original_filename = request.FILES["file"].name[:255]
            document.extracted_text = form.pdf_metadata["extracted_text"]
            document.page_count = form.pdf_metadata["page_count"]
            document.is_text_truncated = form.pdf_metadata["is_text_truncated"]
            document.save()
            return redirect(project.get_absolute_url())
    else:
        form = ResearchDocumentForm(project=project)

    return render(
        request,
        "sources/document_upload.html",
        {"form": form, "project": project},
    )


@login_required
def document_download(request, pk):
    document = get_object_or_404(
        ResearchDocument.objects.filter(
            project__in=visible_projects(request.user)
        ),
        pk=pk,
    )
    response = FileResponse(
        document.file.open("rb"),
        as_attachment=True,
        filename=document.original_filename,
        content_type="application/pdf",
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
