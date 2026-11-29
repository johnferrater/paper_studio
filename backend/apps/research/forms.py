from django import forms

from apps.core.forms import StyledModelForm

from .models import Chapter, Project, ResearchTask


class ProjectForm(StyledModelForm):
    class Meta:
        model = Project
        fields = (
            "title",
            "research_field",
            "abstract",
            "objectives",
            "research_questions",
            "deadline",
        )
        widgets = {
            "abstract": forms.Textarea(attrs={"rows": 4}),
            "objectives": forms.Textarea(attrs={"rows": 3}),
            "research_questions": forms.Textarea(attrs={"rows": 3}),
            "deadline": forms.DateInput(attrs={"type": "date"}),
        }


class ChapterForm(StyledModelForm):
    class Meta:
        model = Chapter
        fields = ("number", "title")


class ResearchTaskForm(StyledModelForm):
    class Meta:
        model = ResearchTask
        fields = (
            "title",
            "description",
            "chapter",
            "due_date",
            "priority",
            "status",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "due_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project
        self.fields["chapter"].queryset = Chapter.objects.filter(project=project)
        self.fields["chapter"].required = False

    def clean_chapter(self):
        chapter = self.cleaned_data.get("chapter")
        if chapter and chapter.project_id != self.project.pk:
            raise forms.ValidationError("Choose a chapter from this project.")
        return chapter
