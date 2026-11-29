from django.utils import translation


class AdminLanguageMiddleware:
    """Admin na našem jeziku (hr prijevod Djanga + naši bosanski prijevodi u locale/).

    Sajt ostaje kako jeste (cijene sa tačkom, OG podaci itd.) — mijenja se samo /admin/.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/admin"):
            translation.activate("hr")
            request.LANGUAGE_CODE = "hr"
            response = self.get_response(request)
            translation.deactivate()
            return response
        return self.get_response(request)
