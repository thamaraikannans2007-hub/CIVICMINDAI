from django.urls import path

from image_verification import views

app_name = "image_verification"

urlpatterns = [
    path("model/", views.VerificationModelView.as_view(), name="model"),
    path("complaints/<int:pk>/", views.VerificationListView.as_view(), name="list"),
    path("complaints/<int:pk>/submit-evidence/", views.SubmitEvidenceView.as_view(), name="submit-evidence"),
    path("complaints/<int:pk>/run/", views.RunVerificationView.as_view(), name="run"),
    path("complaints/<int:pk>/decision/", views.VerificationDecisionView.as_view(), name="decision"),
]
