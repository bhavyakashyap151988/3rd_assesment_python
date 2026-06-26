from django.urls import path

from . import views

app_name = "assetreview"

urlpatterns = [
    path("upload/", views.UploadView.as_view(), name="upload"),
    path("review/", views.ReviewView.as_view(), name="review"),
    path("ajax/validate-row/", views.ajax_validate_row, name="ajax_validate_row"),
]
