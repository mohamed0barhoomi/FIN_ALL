from django.urls import path

from .views import ClientSpaceView, ContactRequestCreateView, DemoClaimCreateView, MarkNotificationsReadView

urlpatterns = [
    path("contact-requests/", ContactRequestCreateView.as_view(), name="contact-request-create"),
    path("clients/<str:phone>/space/", ClientSpaceView.as_view(), name="client-space"),
    path("clients/<str:phone>/notifications/read/", MarkNotificationsReadView.as_view(), name="client-notifications-read"),
    path("demo-claims/", DemoClaimCreateView.as_view(), name="demo-claim-create"),
]
