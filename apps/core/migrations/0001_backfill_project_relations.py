"""Backfill leader memberships and supervision rows for existing projects.

Projects created before these relations were maintained by signals have no
membership or supervision rows. This migration creates them so every
project has a complete team from the moment the schema is upgraded.
"""

from django.db import migrations


def backfill_project_relations(apps, schema_editor):
    Project = apps.get_model("research", "Project")
    ProjectMembership = apps.get_model("collaboration", "ProjectMembership")
    Supervision = apps.get_model("supervision", "Supervision")

    db_alias = schema_editor.connection.alias

    for project in Project.objects.using(db_alias).all():
        ProjectMembership.objects.using(db_alias).get_or_create(
            project_id=project.id,
            user_id=project.owner_id,
            defaults={"role": ProjectMembership.Role.LEADER},
        )

        if not project.adviser_id:
            continue

        student_ids = set(
            ProjectMembership.objects.using(db_alias)
            .filter(project_id=project.id)
            .values_list("user_id", flat=True)
        )
        student_ids.add(project.owner_id)
        student_ids.discard(project.adviser_id)

        for student_id in student_ids:
            Supervision.objects.using(db_alias).update_or_create(
                teacher_id=project.adviser_id,
                student_id=student_id,
                project_id=project.id,
                defaults={"status": Supervision.Status.ACTIVE},
            )


def remove_backfilled_relations(apps, schema_editor):
    """The backfilled rows are indistinguishable from live data, so they stay."""


class Migration(migrations.Migration):

    dependencies = [
        ("research", "0002_chapter_chapter_project_status_idx_and_more"),
        ("collaboration", "0002_projectmembership_membership_user_idx_and_more"),
        ("supervision", "0002_supervision_updated_at_and_more"),
    ]

    operations = [
        migrations.RunPython(backfill_project_relations, remove_backfilled_relations),
    ]
