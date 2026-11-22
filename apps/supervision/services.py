"""Services that keep supervision records in step with project assignments."""

from django.db import transaction

from .models import Supervision


def _team_student_ids(project):
    """Student accounts that belong to a project team."""
    from apps.accounts.models import User

    student_ids = set(
        project.memberships.filter(user__role=User.Role.STUDENT).values_list(
            "user_id", flat=True
        )
    )
    student_ids.add(project.owner_id)
    student_ids.discard(project.adviser_id)
    return student_ids


@transaction.atomic
def close_supervision(project, student_id):
    """Close the active supervision rows of one student on a project."""
    return Supervision.objects.filter(
        project=project, student_id=student_id, status=Supervision.Status.ACTIVE
    ).update(status=Supervision.Status.COMPLETED)


@transaction.atomic
def sync_project_supervision(project):
    """Create, refresh and close supervision rows for a project.

    A supervision exists for every student on the project team while the
    project has an adviser. Rows become ``COMPLETED`` when the adviser is
    removed or a student leaves the team.
    """
    from apps.accounts.models import User
    from apps.research.models import Project

    if not Project.objects.filter(pk=project.pk).exists():
        # The project is being deleted; its supervisions go with it.
        return 0

    active = Supervision.objects.filter(
        project=project, status=Supervision.Status.ACTIVE
    )

    if not project.adviser_id:
        active.update(status=Supervision.Status.COMPLETED)
        return 0

    student_ids = _team_student_ids(project)
    active.exclude(teacher_id=project.adviser_id).update(
        status=Supervision.Status.COMPLETED
    )
    active.exclude(student_id__in=student_ids).update(
        status=Supervision.Status.COMPLETED
    )

    created = 0
    for student_id in student_ids:
        if not User.objects.filter(pk=student_id, role=User.Role.STUDENT).exists():
            continue
        _, was_created = Supervision.objects.update_or_create(
            teacher_id=project.adviser_id,
            student_id=student_id,
            project=project,
            defaults={"status": Supervision.Status.ACTIVE},
        )
        created += int(was_created)
    return created


@transaction.atomic
def sync_all_supervisions():
    """Backfill supervision rows for every project (management command)."""
    from apps.research.models import Project

    total = 0
    for project in Project.objects.select_related("adviser", "owner"):
        total += sync_project_supervision(project)
    return total
