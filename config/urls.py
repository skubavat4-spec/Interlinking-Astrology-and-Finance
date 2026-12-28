from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path

from accounts.views import login_view, register_view
from investors import views as investor_views
from research import admin_dashboard_views as admin_views
from research.views import research_overview

SPA_DASHBOARD_VIEWS = {
    'investor_home': investor_views.investor_home,
    'investor_profile': investor_views.investor_profile,
    'birth_details': investor_views.birth_details,
    'my_birth_chart': investor_views.my_birth_chart,
    'investment_questionnaire': investor_views.investment_questionnaire,
    'behavioral_finance': investor_views.behavioral_finance,
    'investment_performance': investor_views.investment_performance,
    'my_research_results': investor_views.my_research_results,
    'stock_recommendations': investor_views.stock_recommendations,
    'mcx_gold_silver': investor_views.mcx_gold_silver,
    'crypto_forecast': investor_views.crypto_forecast,
    'reports_center': investor_views.reports_center,
    'settings_consent': investor_views.settings_consent,
}

SPA_ADMIN_VIEWS = {
    'admin_home': admin_views.admin_home,
    'admin_daily_schedule': admin_views.admin_daily_schedule,
    'admin_monthly_schedule': admin_views.admin_monthly_schedule,
    'admin_yearly_schedule': admin_views.admin_yearly_schedule,
    'admin_appointments': admin_views.admin_appointments,
    'admin_add_schedule': admin_views.admin_add_schedule,
    'admin_reminders': admin_views.admin_reminders,
    'admin_calendar_view': admin_views.admin_calendar_view,
    'admin_reports_history': admin_views.admin_reports_history,
    'admin_profile_settings': admin_views.admin_profile_settings,
    'research_overview': research_overview,
}


def root_spa_view(request):
    """Single-URL entry point so the entire portal operates cleanly under '/'."""
    if request.user.is_authenticated:
        active = request.session.get('spa_active_view')
        if request.user.role == 'admin' and not getattr(request.user, 'investor_id', None):
            view_fn = SPA_ADMIN_VIEWS.get(active, admin_views.admin_home)
            return view_fn(request)
        view_fn = SPA_DASHBOARD_VIEWS.get(active, investor_views.investor_home)
        return view_fn(request)

    auth_mode = request.session.get('spa_auth_mode')
    if auth_mode == 'login' or (not auth_mode and request.COOKIES.get('astro_registered') == '1'):
        return login_view(request)
    return register_view(request)


_BLANK_PNG = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00'
    b'\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
)


def blank_favicon(request):
    resp = HttpResponse(_BLANK_PNG, content_type='image/png')
    resp['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return resp


urlpatterns = [
    path('', root_spa_view, name='root'),
    path('favicon.ico', blank_favicon),
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('dashboard/', include('investors.urls')),
    path('research/', include('research.urls')),
]
