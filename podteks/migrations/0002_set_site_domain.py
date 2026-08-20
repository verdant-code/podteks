from django.db import migrations


def set_podteks_site(apps, schema_editor):
    Site = apps.get_model("sites", "Site")
    Site.objects.update_or_create(pk=1, defaults={"domain": "podteks.id", "name": "PodTeks"})


def unset_podteks_site(apps, schema_editor):
    Site = apps.get_model("sites", "Site")
    Site.objects.filter(pk=1, domain="podteks.id").update(domain="example.com", name="example.com")


class Migration(migrations.Migration):
    dependencies = [("podteks", "0001_initial"), ("sites", "0002_alter_domain_unique")]
    operations = [migrations.RunPython(set_podteks_site, unset_podteks_site)]
