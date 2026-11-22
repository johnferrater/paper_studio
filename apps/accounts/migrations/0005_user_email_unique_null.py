"""Make email addresses unique on databases that cannot use conditions.

MySQL ignores conditional unique constraints, so uniqueness is enforced with
a plain unique index on a nullable column: accounts without an email address
store NULL (which every engine allows more than once) and accounts with an
address can no longer share it.

The column is made nullable first, the empty addresses are converted to NULL
afterwards and the unique index is added last.
"""

from django.db import migrations, models


def normalize_empty_emails(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    db_alias = schema_editor.connection.alias
    User.objects.using(db_alias).filter(email="").update(email=None)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_user_unique_email_when_set"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveConstraint(
                    model_name="user", name="unique_email_when_set"
                )
            ],
            database_operations=[],
        ),
        migrations.AlterField(
            model_name="user",
            name="email",
            field=models.EmailField(
                blank=True,
                max_length=254,
                null=True,
                unique=False,
                verbose_name="email address",
            ),
        ),
        migrations.RunPython(normalize_empty_emails, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="email",
            field=models.EmailField(
                blank=True,
                max_length=254,
                null=True,
                unique=True,
                verbose_name="email address",
            ),
        ),
    ]
