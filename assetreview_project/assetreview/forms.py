"""
forms.py
---------
ManifestUploadForm validates the uploaded CSV file itself (not the
business rules of individual rows - that's handled in views.py /
preview parsing). Keeping this validation in the form (rather than the
template) satisfies: "validation belongs in forms/views instead of
templates."
"""

import csv
import io

from django import forms

REQUIRED_HEADERS = ["asset_code", "day_no", "asset_type", "filename"]
MAX_FILE_SIZE = 2 * 1024 * 1024  # 2 MB, mirrors settings.MAX_UPLOAD_SIZE


class ManifestUploadForm(forms.Form):
    manifest_file = forms.FileField(required=True)

    def clean_manifest_file(self):
        uploaded = self.cleaned_data["manifest_file"]

        # Reject empty files.
        if uploaded.size == 0:
            raise forms.ValidationError("The uploaded file is empty.")

        if uploaded.size > MAX_FILE_SIZE:
            raise forms.ValidationError("The uploaded file is too large.")

        if not uploaded.name.lower().endswith(".csv"):
            raise forms.ValidationError("Only .csv files are accepted.")

        # Peek at the header row without consuming the file for later use.
        try:
            raw = uploaded.read()
            uploaded.seek(0)  # rewind so the view can save/re-read the file
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise forms.ValidationError("File must be UTF-8 encoded text.")

        reader = csv.reader(io.StringIO(text))
        try:
            header_row = next(reader)
        except StopIteration:
            raise forms.ValidationError("The uploaded file has no header row.")

        headers = [h.strip() for h in header_row]
        missing = [h for h in REQUIRED_HEADERS if h not in headers]
        if missing:
            raise forms.ValidationError(
                f"CSV is missing required headers: {', '.join(missing)}"
            )

        return uploaded
