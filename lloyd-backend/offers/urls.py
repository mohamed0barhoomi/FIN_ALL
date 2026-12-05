from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    AgencyMapView, AgencyViewSet, CompanyViewSet, CompareView, IntermediaryViewSet, NearestAgenciesView,
    ProductViewSet, ReferenceValuesView, SourceCheckListView,
)

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("companies", CompanyViewSet, basename="company")
router.register("products", ProductViewSet, basename="product")
router.register("agencies", AgencyViewSet, basename="agency")
router.register("intermediaries", IntermediaryViewSet, basename="intermediary")

urlpatterns = [
    path("products/compare/", CompareView.as_view(), name="product-compare"),
    path("agencies/map/", AgencyMapView.as_view(), name="agency-map"),
    path("agencies/nearest/", NearestAgenciesView.as_view(), name="agency-nearest"),
    path("source-checks/", SourceCheckListView.as_view(), name="source-checks"),
    path("reference-values/", ReferenceValuesView.as_view(), name="reference-values"),
    *router.urls,
]
