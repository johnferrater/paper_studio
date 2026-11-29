from django.urls import path

from . import views

app_name = "sources"

urlpatterns = [
    path("", views.SourceListView.as_view(), name="source_list"),
    path(
        "project/<int:project_pk>/new/",
        views.source_create,
        name="source_create",
    ),
    path(
        "project/<int:project_pk>/documents/new/",
        views.document_upload,
        name="document_upload",
    ),
    path(
        "documents/<int:pk>/download/",
        views.document_download,
        name="document_download",
    ),
]
