from django.db import migrations, models
import django.db.models.deletion


def seed_default_discovery_rule(apps, schema_editor):
    Category = apps.get_model("podteks", "Category")
    DiscoveryRule = apps.get_model("podteks", "DiscoveryRule")
    category = Category.objects.filter(slug="entertainment", is_active=True).first()
    if category:
        DiscoveryRule.objects.update_or_create(
            keyword="podcast Indonesia",
            defaults={
                "category": category,
                "lookback_days": 7,
                "min_duration_seconds": 1800,
                "max_results_per_poll": 10,
                "is_active": True,
            },
        )


def unseed_default_discovery_rule(apps, schema_editor):
    DiscoveryRule = apps.get_model("podteks", "DiscoveryRule")
    DiscoveryRule.objects.filter(keyword="podcast Indonesia").delete()


class Migration(migrations.Migration):
    dependencies = [("podteks", "0004_seed_entertainment_category")]

    operations = [
        migrations.CreateModel(
            name="DiscoveryRule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("keyword", models.CharField(max_length=200, unique=True)),
                ("lookback_days", models.PositiveIntegerField(default=7)),
                ("min_duration_seconds", models.PositiveIntegerField(default=1800)),
                ("max_results_per_poll", models.PositiveIntegerField(default=10)),
                ("is_active", models.BooleanField(default=True)),
                ("last_successful_check", models.DateTimeField(blank=True, null=True)),
                ("last_error", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "category",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="discovery_rules",
                        to="podteks.category",
                    ),
                ),
            ],
            options={"ordering": ["keyword"]},
        ),
        migrations.AddField(
            model_name="episode",
            name="discovery_rule",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="episodes",
                to="podteks.discoveryrule",
            ),
        ),
        migrations.RunPython(seed_default_discovery_rule, unseed_default_discovery_rule),
    ]
