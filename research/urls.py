from django.urls import path
from . import views

urlpatterns = [
    path('overview/', views.research_overview, name='research_overview'),
    path('rerun-ml/', views.rerun_ml_suite, name='rerun_ml_suite'),
]
