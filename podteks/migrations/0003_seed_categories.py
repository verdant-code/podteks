from django.db import migrations


CATEGORIES = [
    {"name": "Finance", "slug": "finance", "description": "Ringkasan percakapan tentang uang, ekonomi, dan keputusan finansial."},
    {"name": "Politik", "slug": "politik", "description": "Ringkasan percakapan politik dengan konteks dan atribusi yang jelas."},
    {"name": "Bisnis", "slug": "bisnis", "description": "Ringkasan ide tentang bisnis, organisasi, dan cara kerja pasar."},
    {"name": "Teknologi", "slug": "teknologi", "description": "Ringkasan percakapan tentang teknologi, produk, dan perubahan digital."},
]


def seed_categories(apps, schema_editor):
    Category = apps.get_model("podteks", "Category")
    for index, category in enumerate(CATEGORIES):
        Category.objects.update_or_create(
            slug=category["slug"],
            defaults={**category, "display_order": index, "is_active": True},
        )


def unseed_categories(apps, schema_editor):
    Category = apps.get_model("podteks", "Category")
    Category.objects.filter(slug__in=[category["slug"] for category in CATEGORIES]).delete()


class Migration(migrations.Migration):
    dependencies = [("podteks", "0002_set_site_domain")]
    operations = [migrations.RunPython(seed_categories, unseed_categories)]
