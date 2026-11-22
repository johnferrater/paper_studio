"""Rebuild project leader memberships and supervision pairings.

Existing projects were created before memberships and supervisions were
synchronised automatically, so this command repairs the data without
touching any user content.

Usage:
    python manage.py sync_project_relations
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.collaboration.models import ProjectMembership
from apps.research.models import Project
from apps.supervision.services import sync_project_supervision


class Command(BaseCommand):
    help = "Create missing leader memberships and refresh supervision records."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would change without writing anything.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        projects = Project.objects.select_related("owner", "adviser")
        created_memberships = 0
        created_supervisions = 0

        for project in projects:
            leader, created = ProjectMembership.objects.get_or_create(
                project=project,
                user_id=project.owner_id,
                defaults={"role": ProjectMembership.Role.LEADER},
            )
            if created:
                created_memberships += 1
                self.stdout.write(
                    f"leader membership created: {project.title} ({leader.user})"
                )
            elif leader.role != ProjectMembership.Role.LEADER:
                self.stdout.write(
                    f"leader membership updated: {project.title} ({leader.user})"
                )
                if not dry_run:
                    leader.role = ProjectMembership.Role.LEADER
                    leader.save(update_fields=["role"])

            before = project.supervisions.count()
            if not dry_run:
                sync_project_supervision(project)
            after = project.supervisions.count()
            if after > before:
                created_supervisions += after - before
                self.stdout.write(
                    f"supervision created: {project.title} "
                    f"(adviser {project.adviser})"
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. {created_memberships} membership(ies) and "
                f"{created_supervisions} supervision(s) created."
            )
        )
