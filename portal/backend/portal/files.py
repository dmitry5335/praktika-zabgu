import re
from urllib.parse import quote

from django.conf import settings
from django.http import FileResponse, HttpResponse


def content_disposition(name, attachment=True):
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    ascii_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_") or "file"
    ascii_name = ascii_stem + ("." + re.sub(r"[^A-Za-z0-9]", "", ext) if ext else "")
    kind = "attachment" if attachment else "inline"
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"


def file_response(fieldfile, name, attachment=True, allow_accel=True):
    if allow_accel and settings.USE_X_ACCEL:
        resp = HttpResponse()
        resp["X-Accel-Redirect"] = settings.MEDIA_URL + quote(fieldfile.name)
        del resp["Content-Type"]
    else:
        resp = FileResponse(fieldfile.open("rb"))
    resp["Content-Disposition"] = content_disposition(name, attachment)
    return resp
