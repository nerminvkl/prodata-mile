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


@register.filter
def artikala(n):
    """5 → "5 artikala", 2 → "2 artikla", 21 → "21 artikal"."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return n
    n10, n100 = n % 10, n % 100
    if n10 == 1 and n100 != 11:
        word = "artikal"
    elif 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        word = "artikla"
    else:
        word = "artikala"
    return f"{n} {word}"
