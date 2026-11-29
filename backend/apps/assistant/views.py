from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.generic import ListView

from apps.audit.models import AuditLog, log_action
from apps.core.access import get_visible_project, visible_projects

from .models import AssistantMessage
from .services import ask_assistant


class AssistantIndexView(LoginRequiredMixin, ListView):
    template_name = "assistant/index.html"
    context_object_name = "projects"

    def get_queryset(self):
        return visible_projects(self.request.user)


@login_required
def chat(request, project_pk):
    project = get_visible_project(request.user, project_pk)
    history = list(
        AssistantMessage.objects.filter(
            project=project, user=request.user
        ).order_by("created_at")
    )

    is_htmx = request.headers.get("HX-Request") == "true"

    if request.method == "POST":
        prompt = request.POST.get("q", "").strip()
        if prompt:
            AssistantMessage.objects.create(
                project=project,
                user=request.user,
                role=AssistantMessage.Role.USER,
                content=prompt,
            )
            reply = ask_assistant(project, history, prompt)
            if reply.startswith("The AI assistant is unavailable"):
                # Do not save AI error messages as chat history.
                if is_htmx:
                    return HttpResponse(
                        '<div class="chat__row chat__row--error">'
                        "AI error: assistant unavailable."
                        "</div>",
                        status=200,
                    )
                messages.error(request, "The AI assistant is unavailable right now.")
                return redirect("assistant:chat", project_pk=project.pk)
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
                new_values={"prompt": prompt[:100], "reply_length": len(reply)},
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
            return redirect("assistant:chat", project_pk=project.pk)

    if is_htmx:
        return render(
            request,
            "assistant/partials/message_list.html",
            {"messages": history},
        )

    return render(
        request,
        "assistant/chat.html",
        {"project": project, "messages": history},
    )
