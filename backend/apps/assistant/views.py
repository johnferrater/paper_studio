from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import ListView

from apps.audit.models import AuditLog, log_action
from apps.core.access import get_visible_project, visible_projects

from .models import AssistantMessage
from .services import RESEARCH_FOCUSES, ask_assistant

MAX_PROMPT_LENGTH = 6000


class AssistantIndexView(LoginRequiredMixin, ListView):
    template_name = "assistant/index.html"
    context_object_name = "projects"

    def get_queryset(self):
        return visible_projects(self.request.user)


@login_required
def chat(request, project_pk):
    project = get_visible_project(request.user, project_pk)
    focus_keys = {value for value, _ in RESEARCH_FOCUSES}
    focus = request.GET.get("focus", "planning")
    document_id = request.GET.get("document_id", "")
    chapter_id = request.GET.get("chapter_id", "")
    if request.method == "POST":
        focus = request.POST.get("focus", "planning")
        document_id = request.POST.get("document_id", "")
        chapter_id = request.POST.get("chapter_id", "")
    if focus not in focus_keys:
        focus = "planning"

    selected_document = None
    if document_id:
        try:
            document_id = int(document_id)
        except (TypeError, ValueError) as exc:
            raise Http404 from exc
        selected_document = get_object_or_404(
            project.documents.all(), pk=document_id
        )

    selected_chapter = None
    chapter_context = ""
    if chapter_id:
        try:
            chapter_id = int(chapter_id)
        except (TypeError, ValueError) as exc:
            raise Http404 from exc
        selected_chapter = get_object_or_404(project.chapters.all(), pk=chapter_id)
        draft = selected_chapter.current_draft
        if draft:
            chapter_context = (
                f"Chapter {selected_chapter.number}: {selected_chapter.title}\n"
                f"Current status: {selected_chapter.get_status_display()}\n"
                f"Latest saved draft:\n{draft.content}"
            )

    history = list(
        AssistantMessage.objects.filter(
            project=project, user=request.user
        ).order_by("created_at")
    )

    is_htmx = request.headers.get("HX-Request") == "true"

    if request.method == "POST":
        prompt = request.POST.get("q", "").strip()
        if len(prompt) > MAX_PROMPT_LENGTH:
            messages.error(
                request,
                f"Keep assistant messages to {MAX_PROMPT_LENGTH} characters or fewer.",
            )
            return redirect(
                _chat_url(project.pk, focus, document_id, chapter_id)
            )
        if prompt:
            AssistantMessage.objects.create(
                project=project,
                user=request.user,
                role=AssistantMessage.Role.USER,
                content=prompt,
            )
            reply = ask_assistant(
                project,
                history,
                prompt,
                focus,
                document_title=selected_document.title if selected_document else "",
                document_text=(
                    selected_document.extracted_text if selected_document else ""
                ),
                chapter_context=chapter_context,
            )
            if reply.startswith("The AI assistant is unavailable"):
                # Do not save AI error messages as chat history.
                if is_htmx:
                    return HttpResponse(
                        "The AI assistant is unavailable right now.",
                        status=503,
                    )
                messages.error(request, "The AI assistant is unavailable right now.")
                return redirect(
                    _chat_url(project.pk, focus, document_id, chapter_id)
                )
            AssistantMessage.objects.create(
                project=project,
                user=request.user,
                role=AssistantMessage.Role.ASSISTANT,
                content=reply,
            )
            log_action(
                request,
                AuditLog.Action.AI_ASSISTANT_USE,
                obj=project,
                new_values={"focus": focus, "reply_length": len(reply)},
            )
            if is_htmx:
                history = list(
                    AssistantMessage.objects.filter(
                        project=project, user=request.user
                    ).order_by("created_at")
                )
                return render(
                    request,
                    "assistant/partials/message_list.html",
                    {"messages": history},
                )
            return redirect(
                _chat_url(project.pk, focus, document_id, chapter_id)
            )

    if is_htmx:
        return render(
            request,
            "assistant/partials/message_list.html",
            {"messages": history},
        )

    return render(
        request,
        "assistant/chat.html",
        {
            "project": project,
            "messages": history,
            "research_focus_choices": RESEARCH_FOCUSES,
            "research_focus": focus,
            "documents": project.documents.select_related("source"),
            "chapters": project.chapters.all(),
            "selected_document_id": (
                selected_document.pk if selected_document else ""
            ),
            "selected_chapter_id": (
                selected_chapter.pk if selected_chapter else ""
            ),
        },
    )


def _chat_url(project_pk, focus, document_id, chapter_id):
    chat_url = reverse("assistant:chat", args=[project_pk])
    query = [f"focus={focus}"]
    if document_id:
        query.append(f"document_id={document_id}")
    if chapter_id:
        query.append(f"chapter_id={chapter_id}")
    return f"{chat_url}?{'&'.join(query)}"
