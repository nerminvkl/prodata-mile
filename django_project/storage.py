from whitenoise.storage import CompressedManifestStaticFilesStorage


class StaticStorage(CompressedManifestStaticFilesStorage):
    """Hash u imenu + gzip, ali bez greške 500 ako neki statički fajl fali.

    Ako fajl ne postoji, vraća se obično ime (/static/...), pa stranica radi i dalje.
    """

    manifest_strict = False

    def hashed_name(self, name, content=None, filename=None):
        try:
            return super().hashed_name(name, content, filename)
        except ValueError:
            return name
