from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("podteks", "0006_socialshare")]

    operations = [
        migrations.CreateModel(
            name="TelegramBotCursor",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("last_update_id", models.BigIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="TelegramSubmission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("chat_id", models.BigIntegerField()),
                ("user_id", models.BigIntegerField()),
                ("message_id", models.BigIntegerField()),
                ("video_url", models.URLField(max_length=500)),
                ("state", models.CharField(choices=[("waiting_category", "Waiting for category"), ("queued", "Queued"), ("failed", "Failed")], default="waiting_category", max_length=30)),
                ("error", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("category", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="telegram_submissions", to="podteks.category")),
                ("episode", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="telegram_submissions", to="podteks.episode")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddConstraint(
            model_name="telegramsubmission",
            constraint=models.UniqueConstraint(fields=("chat_id", "message_id"), name="podteks_tg_chat_message_unique"),
        ),
    ]
