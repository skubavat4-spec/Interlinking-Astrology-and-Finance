from django.contrib import admin
from django.urls import include, path

from accounts.views import login_view, register_view
from investors import views as investor_views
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
    'reports_center': investor_views.reports_center,
    'settings_consent': investor_views.settings_consent,
}


def root_spa_view(request):
    """Single-URL entry point so the entire portal operates cleanly under '/'."""
    if request.user.is_authenticated:
        if request.user.role == 'admin' and not getattr(request.user, 'investor_id', None):
            return research_overview(request)
        active = request.session.get('spa_active_view')
        view_fn = SPA_DASHBOARD_VIEWS.get(active, investor_views.investor_home)
        return view_fn(request)

    auth_mode = request.session.get('spa_auth_mode')
    if auth_mode == 'login' or (not auth_mode and request.COOKIES.get('astro_registered') == '1'):
        return login_view(request)
    return register_view(request)


urlpatterns = [
    path('', root_spa_view, name='root'),
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('dashboard/', include('investors.urls')),
    path('research/', include('research.urls')),
]
