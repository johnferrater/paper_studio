"""Make email addresses unique before the uniqueness constraint is applied.

Accounts created before email became an identifier can share an address.
The first account keeps the address, the others receive a numbered variant
so no user loses access to their account.
"""

from django.db import migrations


def resolve_duplicate_emails(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    db_alias = schema_editor.connection.alias

    seen = set()
    duplicates = []
    for user in User.objects.using(db_alias).order_by("id").exclude(email=""):
        key = user.email.lower()
        if key in seen:
            duplicates.append(user)
        else:
            seen.add(key)

    for user in duplicates:
        local, _, domain = user.email.partition("@")
        candidate = user.email
        counter = 1
        while candidate.lower() in seen:
            candidate = f"{local}+{counter}@{domain}" if domain else f"{local}-{counter}"
            counter += 1
        seen.add(candidate.lower())
        user.email = candidate
        user.save(update_fields=["email"])


def restore_duplicate_emails(apps, schema_editor):
    """Nothing to restore: the original addresses cannot be recovered."""


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_alter_user_id'),
    ]

    operations = [
        migrations.RunPython(resolve_duplicate_emails, restore_duplicate_emails),
    ]
