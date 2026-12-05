from django.urls import path

from .views import ClientProfileByPhoneView, ClientProfileCreateView

urlpatterns = [
    path("clients/", ClientProfileCreateView.as_view(), name="client-create"),
    path("clients/<str:phone>/", ClientProfileByPhoneView.as_view(), name="client-by-phone"),
]
