from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("podteks", "0005_discovery_rules")]

    operations = [
        migrations.CreateModel(
            name="SocialShare",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("provider", models.CharField(choices=[("buffer", "Buffer")], default="buffer", max_length=30)),
                ("channel_id", models.CharField(blank=True, max_length=200)),
                ("post_id", models.CharField(blank=True, max_length=200)),
                ("due_at", models.DateTimeField(blank=True, null=True)),
                ("state", models.CharField(choices=[("queued", "Queued"), ("sending", "Sending"), ("sent", "Sent"), ("failed", "Failed")], default="queued", max_length=20)),
                ("text", models.TextField(blank=True)),
                ("error", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("episode", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="social_share", to="podteks.episode")),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
