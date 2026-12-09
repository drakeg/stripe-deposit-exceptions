from django.urls import path
from django.contrib import admin
from django.contrib.auth import views as auth
from . import views
urlpatterns = [
    path("", views.home, name="home"),
    path("login/", auth.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("reconcile/", views.run, name="reconcile"),
    path("health/", views.health, name="health"),
    path("admin/", admin.site.urls),
]

