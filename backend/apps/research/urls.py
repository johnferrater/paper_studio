from django.urls import path

from . import views

app_name = "research"

urlpatterns = [
    path("", views.ProjectListView.as_view(), name="project_list"),
    path("new/", views.ProjectCreateView.as_view(), name="project_create"),
    path("<int:pk>/", views.ProjectDetailView.as_view(), name="project_detail"),
    path(
        "<int:project_pk>/chapters/new/",
        views.ChapterCreateView.as_view(),
        name="chapter_create",
    ),
    path(
        "<int:project_pk>/tasks/new/",
        views.ResearchTaskCreateView.as_view(),
        name="task_create",
    ),
    path(
        "<int:project_pk>/tasks/<int:task_pk>/",
        views.ResearchTaskUpdateView.as_view(),
        name="task_update",
    ),
    path(
        "<int:project_pk>/quality-check/",
        views.ResearchQualityCheckView.as_view(),
        name="quality_check",
    ),
]
