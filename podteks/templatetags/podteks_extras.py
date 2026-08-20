from django import template


register = template.Library()


@register.filter
def media_timestamp(value):
    """Render stored seconds in the familiar YouTube citation format."""
    try:
        total_seconds = max(0, round(float(value)))
    except (TypeError, ValueError):
        return "00:00"
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"
