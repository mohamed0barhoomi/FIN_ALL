from django.urls import path

from . import views

urlpatterns = [
    path("reference-values/", views.ReferenceValuesTool.as_view(), name="tool-reference-values"),
    path("products/", views.SearchProductsTool.as_view(), name="tool-search-products"),
    path("products/<str:product_id>/", views.GetProductTool.as_view(), name="tool-get-product"),
    path("compare/", views.CompareProductsTool.as_view(), name="tool-compare"),
    path("recommend/", views.RecommendTool.as_view(), name="tool-recommend"),
    path("agencies/", views.FindAgenciesTool.as_view(), name="tool-find-agencies"),
    path("companies/<str:company_id>/", views.GetCompanyTool.as_view(), name="tool-get-company"),
    path("clients/", views.GetOrCreateClientTool.as_view(), name="tool-clients"),
    path("contact-requests/", views.CreateContactRequestTool.as_view(), name="tool-contact-requests"),
]
