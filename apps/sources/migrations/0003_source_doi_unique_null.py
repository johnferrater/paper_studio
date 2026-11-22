"""Store missing DOIs as NULL so the unique index works on every database.

MySQL cannot express "unique when the column is not empty", so the DOI column
is made nullable, blank DOIs are converted to NULL and the unique index on
(project, doi) is created without a condition.
"""

from django.db import migrations, models


def normalize_empty_dois(apps, schema_editor):
    Source = apps.get_model("sources", "Source")
    db_alias = schema_editor.connection.alias
    Source.objects.using(db_alias).filter(doi="").update(doi=None)


class Migration(migrations.Migration):

    dependencies = [
        ("sources", "0002_source_updated_at_alter_source_year_and_more"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveConstraint(
                    model_name="source", name="unique_doi_per_project"
                )
            ],
            database_operations=[],
        ),
        migrations.AlterField(
            model_name="source",
            name="doi",
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.RunPython(normalize_empty_dois, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="source",
            constraint=models.UniqueConstraint(
                fields=("project", "doi"), name="unique_doi_per_project"
            ),
        ),
    ]
