from django.urls import path

from .views import RecommendationView, ScoringTableView

urlpatterns = [
    path("recommendations/", RecommendationView.as_view(), name="recommendations"),
    path("recommendations/scoring/", ScoringTableView.as_view(), name="recommendation-scoring"),
]
