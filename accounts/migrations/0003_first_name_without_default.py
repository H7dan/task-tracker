from django.db import migrations, models


def clear_anonymous(apps, schema_editor):
    # "Anonymous" was the old default, not a name the user chose; empty names show as "Member N".
    User = apps.get_model("accounts", "User")
    User.objects.filter(first_name="Anonymous").update(first_name="")


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_username_ci_unique")]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="first_name",
            field=models.CharField(blank=True, max_length=150, verbose_name="first name"),
        ),
        migrations.RunPython(clear_anonymous, migrations.RunPython.noop),
    ]
