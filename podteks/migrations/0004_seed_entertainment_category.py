from django.db import migrations


def seed_entertainment(apps, schema_editor):
    Category = apps.get_model("podteks", "Category")
    Category.objects.update_or_create(
        slug="entertainment",
        defaults={
            "name": "Entertainment",
            "description": "Ringkasan percakapan tentang hiburan, budaya pop, kreator, dan industri kreatif.",
            "display_order": 4,
            "is_active": True,
        },
    )


def unseed_entertainment(apps, schema_editor):
    Category = apps.get_model("podteks", "Category")
    Category.objects.filter(slug="entertainment").delete()


class Migration(migrations.Migration):
    dependencies = [("podteks", "0003_seed_categories")]

    operations = [migrations.RunPython(seed_entertainment, unseed_entertainment)]
