from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

admin.site.site_header = "FinAll Assurance — back-office"
admin.site.site_title = "FinAll Assurance"

urlpatterns = [
    path("admin/", admin.site.urls),
    # API publique (pas d'authentification pour la demo)
    path("api/", include("accounts.urls")),
    path("api/", include("offers.urls")),
    path("api/", include("matching.urls")),
    path("api/", include("subscriptions.urls")),
    path("api/", include("analytics.urls")),
    # Outils du chatbot (function calling)
    path("api/tools/", include("tools.urls")),
    # Documentation OpenAPI
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
