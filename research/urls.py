from django.urls import path
from . import admin_dashboard_views as admin_views
from . import views

urlpatterns = [
    path('', admin_views.admin_home, name='admin_home'),
    path('daily-schedule/', admin_views.admin_daily_schedule, name='admin_daily_schedule'),
    path('monthly-schedule/', admin_views.admin_monthly_schedule, name='admin_monthly_schedule'),
    path('yearly-schedule/', admin_views.admin_yearly_schedule, name='admin_yearly_schedule'),
    path('appointments/', admin_views.admin_appointments, name='admin_appointments'),
    path('add-schedule/', admin_views.admin_add_schedule, name='admin_add_schedule'),
    path('reminders/', admin_views.admin_reminders, name='admin_reminders'),
    path('calendar/', admin_views.admin_calendar_view, name='admin_calendar_view'),
    path('reports/', admin_views.admin_reports_history, name='admin_reports_history'),
    path('reports/export-pdf/', admin_views.admin_export_pdf, name='admin_export_pdf'),
    path('reports/export-excel/', admin_views.admin_export_excel, name='admin_export_excel'),
    path('profile-settings/', admin_views.admin_profile_settings, name='admin_profile_settings'),
    path('overview/', views.research_overview, name='research_overview'),
    path('rerun-ml/', views.rerun_ml_suite, name='rerun_ml_suite'),
]
