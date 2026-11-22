"""Cross-app signals that keep the database consistent.

These handlers run whenever a project or a project membership changes so the
related records (leader membership and supervision pairings) never drift away
from the source of truth.
"""

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver


@receiver(post_save, sender="research.Project")
def sync_project_relations(sender, instance, **kwargs):
    """Keep the leader membership and supervision rows in step."""
    from apps.collaboration.models import ProjectMembership
    from apps.supervision.services import sync_project_supervision

    ensure_leader_membership(instance)
    sync_project_supervision(instance)


@receiver(post_save, sender="collaboration.ProjectMembership")
def sync_membership_relations(sender, instance, **kwargs):
    """A student joining or leaving a team changes the supervision pairing."""
    from apps.supervision.services import sync_project_supervision

    sync_project_supervision(instance.project)


@receiver(post_delete, sender="collaboration.ProjectMembership")
def sync_membership_removal(sender, instance, **kwargs):
    """A student leaving the team closes their supervision pairing."""
    from apps.supervision.services import close_supervision

    close_supervision(instance.project, instance.user_id)


def ensure_leader_membership(project):
    """Make sure the project owner holds the single LEADERSHIP membership."""
    from apps.collaboration.models import ProjectMembership

    ProjectMembership.objects.filter(project=project, role=ProjectMembership.Role.LEADER).exclude(
        user_id=project.owner_id
    ).update(role=ProjectMembership.Role.MEMBER)

    membership, created = ProjectMembership.objects.get_or_create(
        project=project,
        user_id=project.owner_id,
        defaults={"role": ProjectMembership.Role.LEADER},
    )
    if not created and membership.role != ProjectMembership.Role.LEADER:
        membership.role = ProjectMembership.Role.LEADER
        membership.save(update_fields=["role"])
    return membership
