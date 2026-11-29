from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Vrati query string sa izmijenjenim parametrima, npr. {% url_replace page=2 %}.

    Prazna vrijednost uklanja parametar. 'page' se briše kad se mijenja bilo šta drugo.
    """
    query = context["request"].GET.copy()
    if "page" not in kwargs:
        query.pop("page", None)
    for key, value in kwargs.items():
        if value in ("", None):
            query.pop(key, None)
        else:
            query[key] = value
    encoded = query.urlencode()
    return f"?{encoded}" if encoded else "?"
