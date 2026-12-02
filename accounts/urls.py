from django.urls import path

from . import admin_pages, info, views

urlpatterns = [
    path("", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("signup/", views.signup_view, name="signup"),
    path("forgot-password/", views.ForgotPasswordView.as_view(), name="forgot_password"),
    path("reset/<uidb64>/<token>/", views.ResetPasswordView.as_view(), name="password_reset_confirm"),
    path("home/", views.home_view, name="home"),
    path("profile/", views.profile_view, name="profile"),
    path("privacy/", info.info_page, {"page": "privacy"}, name="privacy"),
    path("terms/", info.info_page, {"page": "terms"}, name="terms"),
    path("help/", info.info_page, {"page": "help"}, name="help"),
    path("about/", info.info_page, {"page": "about"}, name="about"),
    path("password/", views.ChangePasswordView.as_view(), name="change_password"),
    path("manage/users/", admin_pages.users, name="admin_users"),
    path("manage/reports/", admin_pages.reports, name="admin_reports"),
    path("manage/settings/", admin_pages.settings_page, name="admin_settings"),
]
