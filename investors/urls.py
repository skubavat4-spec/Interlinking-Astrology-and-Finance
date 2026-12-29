from django.urls import path
from . import views

urlpatterns = [
    path('', views.investor_home, name='investor_home'),
    path('profile/', views.investor_profile, name='investor_profile'),
    path('birth-details/', views.birth_details, name='birth_details'),
    path('api/geocode/', views.geocode_search, name='geocode_search'),
    path('birth-chart/', views.my_birth_chart, name='my_birth_chart'),
    path('investment-questionnaire/', views.investment_questionnaire, name='investment_questionnaire'),
    path('behavioral-finance/', views.behavioral_finance, name='behavioral_finance'),
    path('performance/', views.investment_performance, name='investment_performance'),
    path('performance/delete/<int:performance_id>/', views.delete_performance, name='delete_performance'),
    path('research-results/', views.my_research_results, name='my_research_results'),
    path('stock-timing/', views.stock_recommendations, name='stock_recommendations'),
    path('mcx-gold-silver/', views.mcx_gold_silver, name='mcx_gold_silver'),
    path('mcx-gold-silver/pdf/', views.download_mcx_pdf, name='download_mcx_pdf'),
    path('crypto-forecast/', views.crypto_forecast, name='crypto_forecast'),
    path('reports/', views.reports_center, name='reports_center'),
    path('reports/full-pdf/', views.download_full_pdf, name='download_full_pdf'),
    path('reports/chart-pdf/', views.download_chart_pdf, name='download_chart_pdf'),
    path('reports/performance-csv/', views.download_performance_csv, name='download_performance_csv'),
    path('reports/astrology-csv/', views.download_astrology_csv, name='download_astrology_csv'),
    path('reports/survey-csv/', views.download_survey_csv, name='download_survey_csv'),
    path('settings/', views.settings_consent, name='settings_consent'),
]
