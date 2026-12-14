from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("citizen/register/", views.CitizenRegisterView.as_view(), name="citizen-register"),
    path("citizen/login/", views.CitizenLoginView.as_view(), name="citizen-login"),
    path("officer/login/", views.OfficerLoginView.as_view(), name="officer-login"),
    path("officer/register/", views.OfficerRegisterView.as_view(), name="officer-register"),
    path(
        "officer/register-options/",
        views.OfficerRegisterOptionsView.as_view(),
        name="officer-register-options",
    ),
    path("officers/", views.OfficerCreateView.as_view(), name="officer-create"),
    path("refresh/", views.RefreshTokenView.as_view(), name="token-refresh"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("me/", views.MeView.as_view(), name="me"),
    path("password/change/", views.PasswordChangeView.as_view(), name="password-change"),
    path("password/forgot/", views.PasswordForgotView.as_view(), name="password-forgot"),
    path("password/reset/", views.PasswordResetView.as_view(), name="password-reset"),
    path("roles/", views.RolesView.as_view(), name="roles"),
]
