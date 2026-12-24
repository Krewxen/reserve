from django.conf import settings
from django.contrib.auth import views as auth
from django.urls import path
from django.views.static import serve

from booking import accounts

urlpatterns = [
    path("login/", auth.LoginView.as_view(redirect_authenticated_user=True,
         extra_context={"demo": settings.DEMO}), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("register/", accounts.register, name="register"),
    path("demo/<str:role>/", accounts.demo_login, name="demo"),
    path("assets/<str:path>", serve, {"document_root": settings.BASE_DIR / "booking" / "static"}),
]
