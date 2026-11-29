"""Send a test email to one address and print the exact SMTP error if any.

Usage:
    python manage.py test_email user@example.com
"""

from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.conf import settings


class Command(BaseCommand):
    help = "Send a test email to one address and print the exact SMTP error."

    def add_arguments(self, parser):
        parser.add_argument("email", type=str, help="The address to send the test mail to.")

    def handle(self, *args, **options):
        email = options["email"]
        try:
            send_mail(
                subject="Paper Studio test email",
                message="This is a test email from Paper Studio SMTP.",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                fail_silently=False,
            )
            self.stdout.write(self.style.SUCCESS(f"Test email sent to {email}."))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"SMTP error sending to {email}:"))
            self.stdout.write(self.style.ERROR(str(exc)))
