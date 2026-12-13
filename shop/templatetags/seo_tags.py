import json

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

# Isto kao Django json_script: <, > i & se pretvaraju u <... pa naziv artikla ne može zatvoriti <script>
_ESCAPES = {ord("<"): "\\u003C", ord(">"): "\\u003E", ord("&"): "\\u0026"}


@register.filter
def ld_json(data):
    """Python dict → <script type="application/ld+json"> (sigurno escapovano)."""
    if not data:
        return ""
    items = data if isinstance(data, list) else [data]
    out = []
    for item in items:
        payload = json.dumps(item, ensure_ascii=False).translate(_ESCAPES)
        out.append(format_html('<script type="application/ld+json">{}</script>', mark_safe(payload)))  # noqa: S308
    return mark_safe("\n".join(out))  # noqa: S308
