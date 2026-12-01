"""Fill in photos for the demo destinations and packages that have none yet."""
from django.db import migrations

from core.photos import DESTINATION_PHOTOS, photo_for_package


def add_photos(apps, schema_editor):
    Destination = apps.get_model("core", "Destination")
    Package = apps.get_model("core", "Package")
    for name, url in DESTINATION_PHOTOS.items():
        Destination.objects.filter(name=name, image_url="").update(image_url=url)
    for p in Package.objects.filter(image_url="").select_related("destination"):
        url = photo_for_package(p.code, p.destination.name)
        if url:
            p.image_url = url
            p.save(update_fields=["image_url"])


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunPython(add_photos, migrations.RunPython.noop)]
