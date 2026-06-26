"""
middleware.py
--------------
UploadSizeLimitMiddleware inspects the CONTENT_LENGTH header on every
incoming request and rejects the request with HTTP 413 *before* Django
parses the body or the view executes, if the declared size exceeds
settings.MAX_UPLOAD_SIZE.

This satisfies: "The middleware should block very large uploads before
the view runs."
"""

from django.conf import settings
from django.http import HttpResponse, JsonResponse


class UploadSizeLimitMiddleware:
    """
    Old-style "process this request, then call get_response" middleware.

    Why CONTENT_LENGTH and not request.FILES?
    Reading request.FILES would force Django to parse the multipart body,
    which means the (possibly huge) upload has already been read into
    memory/disk. Checking CONTENT_LENGTH lets us reject the request
    immediately, before any body parsing happens.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.max_size = getattr(settings, "MAX_UPLOAD_SIZE", 2 * 1024 * 1024)

    def __call__(self, request):
        content_length = request.META.get("CONTENT_LENGTH")

        if content_length:
            try:
                content_length = int(content_length)
            except (TypeError, ValueError):
                content_length = None

            if content_length is not None and content_length > self.max_size:
                if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                    return JsonResponse(
                        {
                            "status": "error",
                            "message": (
                                f"Upload too large. Max allowed size is "
                                f"{self.max_size // (1024 * 1024)} MB."
                            ),
                        },
                        status=413,
                    )
                return HttpResponse(
                    f"Upload too large. Max allowed size is "
                    f"{self.max_size // (1024 * 1024)} MB.",
                    status=413,
                )

        return self.get_response(request)
