from django.conf import settings

from podteks.models import Category


def site_context(request):
    return {
        "site_name": "PodTeks",
        "site_url": settings.PUBLIC_SITE_URL,
        "current_path": request.path,
        "site_categories": Category.objects.filter(is_active=True),
    }
