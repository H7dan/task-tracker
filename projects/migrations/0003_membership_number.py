from django.db import migrations, models


def number_memberships(apps, schema_editor):
    # Memberships are never deleted, so id order is the order of first joining.
    ProjectMembership = apps.get_model("projects", "ProjectMembership")
    numbers = {}
    for membership in ProjectMembership.objects.order_by("id"):
        numbers[membership.project_id] = numbers.get(membership.project_id, 0) + 1
        membership.number = numbers[membership.project_id]
        membership.save(update_fields=["number"])


class Migration(migrations.Migration):
    dependencies = [("projects", "0002_project_invitation")]

    operations = [
        # Nullable first: existing rows need a value before NOT NULL can apply.
        migrations.AddField(
            model_name="projectmembership",
            name="number",
            field=models.PositiveIntegerField(null=True),
        ),
        migrations.RunPython(number_memberships, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="projectmembership",
            name="number",
            field=models.PositiveIntegerField(),
        ),
        migrations.AddConstraint(
            model_name="projectmembership",
            constraint=models.UniqueConstraint(
                fields=("project", "number"), name="unique_project_member_number"
            ),
        ),
    ]
