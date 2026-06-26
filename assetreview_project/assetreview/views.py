"""
views.py
---------
- UploadView (class-based, View): handles GET (show form) / POST (validate
  + save file + parse preview + redirect to review page).
- ReviewView (class-based, TemplateView): renders the preview table,
  applying the asset_filter cookie, and lets the reviewer change the
  filter (stored back into the cookie - "remember last filter" requirement,
  even across redirects).
- ajax_validate_row: AJAX POST endpoint, CSRF-protected, JSON in/out, used
  by static/assetreview/preview.js for live per-row validation.
"""

import json
import os
import uuid

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import JsonResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from .forms import ManifestUploadForm
from .utils import (
    parse_manifest_rows,
    save_preview_data,
    load_preview_data,
    filter_rows,
    validate_row,
    VALID_FILTERS,
)

FILTER_COOKIE_NAME = "asset_filter"
FILTER_COOKIE_MAX_AGE = 60 * 60 * 24 * 30  # 30 days


class UploadView(View):
    """Class-based view (plain View) for the manifest upload page."""

    template_name = "assetreview/upload.html"

    def get(self, request):
        form = ManifestUploadForm()
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = ManifestUploadForm(request.POST, request.FILES)

        if not form.is_valid():
            # Re-render with errors - never trust the template to do this logic.
            return render(request, self.template_name, {"form": form})

        uploaded_file = form.cleaned_data["manifest_file"]

        # Store the uploaded file under MEDIA_ROOT/asset_manifests/
        safe_name = f"{uuid.uuid4().hex}_{os.path.basename(uploaded_file.name)}"
        saved_path = default_storage.save(
            os.path.join("asset_manifests", safe_name), uploaded_file
        )
        saved_full_path = default_storage.path(saved_path)

        # Parse rows safely (malformed rows become 'rejected', never crash).
        with open(saved_full_path, newline="", encoding="utf-8-sig", errors="replace") as f:
            rows = parse_manifest_rows(f)

        # Persist parsed preview data as a temp JSON file (not a DB).
        token = save_preview_data(rows)

        return redirect(f"{reverse('assetreview:review')}?token={token}")


class ReviewView(TemplateView):
    """Class-based view (TemplateView) showing the preview/review table."""

    template_name = "assetreview/review.html"

    def get(self, request, *args, **kwargs):
        token = request.GET.get("token") or request.COOKIES.get("asset_preview_token", "")
        rows = load_preview_data(token)

        # Determine the active filter: query param > existing cookie > "all".
        requested_filter = request.GET.get("filter")
        cookie_filter = request.COOKIES.get(FILTER_COOKIE_NAME, "all")
        active_filter = requested_filter if requested_filter in VALID_FILTERS else cookie_filter
        if active_filter not in VALID_FILTERS:
            active_filter = "all"

        visible_rows = filter_rows(rows, active_filter)

        counts = {
            "all": len(rows),
            "valid": sum(1 for r in rows if r["status"] == "valid"),
            "warning": sum(1 for r in rows if r["status"] == "warning"),
            "rejected": sum(1 for r in rows if r["status"] == "rejected"),
        }

        context = {
            "rows": visible_rows,
            "token": token,
            "active_filter": active_filter,
            "counts": counts,
            "no_data": not rows,
        }
        response = render(request, self.template_name, context)

        # Remember the filter and the token via cookies so a later visit /
        # redirect doesn't lose them.
        response.set_cookie(FILTER_COOKIE_NAME, active_filter, max_age=FILTER_COOKIE_MAX_AGE)
        if token:
            response.set_cookie("asset_preview_token", token, max_age=FILTER_COOKIE_MAX_AGE)
        return response


@csrf_protect
@require_POST
def ajax_validate_row(request):
    """
    AJAX POST endpoint: receives a single row as JSON, returns validation
    status as JSON. CSRF-protected (the JS sends the CSRF token in a
    header - see preview.js). Never returns a raw string/HTML.
    """
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return HttpResponseBadRequest(
            json.dumps({"status": "error", "message": "Invalid JSON body."}),
            content_type="application/json",
        )

    if not isinstance(payload, dict):
        return HttpResponseBadRequest(
            json.dumps({"status": "error", "message": "Expected a JSON object."}),
            content_type="application/json",
        )

    status, reasons = validate_row(payload)
    return JsonResponse({"status": status, "reasons": reasons})
