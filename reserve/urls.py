from django.conf import settings
from django.contrib.auth import views as auth
from django.urls import path
from django.views.static import serve

from booking import accounts, views

urlpatterns = [
    path("", views.catalog, name="catalog"),
    path("equipment/add/", views.device_form, name="add"),
    path("equipment/<int:pk>/edit/", views.device_form, name="equipment_edit"),
    path("equipment/<int:pk>/archive/", views.archive, name="archive"),
    path("equipment/<int:pk>/book/", views.make_booking, name="book"),
    path("api/equipment/<int:pk>/availability/", views.availability, name="availability"),
    path("bookings/", views.bookings, name="bookings"),
    path("bookings/<int:pk>/", views.detail, name="detail"),
    path("bookings/<int:pk>/edit/", views.make_booking, {"edit": True}, name="edit"),
    path("bookings/<int:pk>/action/", views.action, name="action"),
    path("login/", auth.LoginView.as_view(redirect_authenticated_user=True,
         extra_context={"demo": settings.DEMO}), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("register/", accounts.register, name="register"),
    path("demo/<str:role>/", accounts.demo_login, name="demo"),
    path("assets/<str:path>", serve, {"document_root": settings.BASE_DIR / "booking" / "static"}),
]

handler404 = views.error_page
