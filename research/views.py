from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.models import AppUser
from investors.models import BirthDetail, Consent, Investor, InvestorPerformance, SurveyResponse
from research.models import (
    AstroEvent,
    DashaPeriod,
    DataSource,
    Instrument,
    MarketPrice,
    ModelExperiment,
    ModelMetric,
    NatalChart,
    PlanetaryAspect,
    PlanetaryPosition,
    Prediction,
    StatisticalTest,
    TechnicalIndicator,
)


def admin_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if request.user.role != 'admin':
            messages.error(request, 'Access restricted: Admin/Researcher role required.')
            return redirect('investor_home')
        if (
            request.method == 'GET'
            and getattr(request, 'resolver_match', None)
            and request.resolver_match.url_name == 'research_overview'
        ):
            request.session['spa_active_view'] = 'research_overview'
        return view_func(request, *args, **kwargs)
    return _wrapped


@admin_required
def research_overview(request):
    table_inventory = [
        ('A. Investor Info', '1. investors', Investor.objects.count()),
        ('A. Investor Info', '2. consents', Consent.objects.count()),
        ('A. Investor Info', '3. birth_details', BirthDetail.objects.count()),
        ('A. Investor Info', '4. survey_responses', SurveyResponse.objects.count()),
        ('A. Investor Info', '5. investor_performance', InvestorPerformance.objects.count()),
        ('B. Financial Market', '6. instruments', Instrument.objects.count()),
        ('B. Financial Market', '7. data_sources', DataSource.objects.count()),
        ('B. Financial Market', '8. market_prices', MarketPrice.objects.count()),
        ('B. Financial Market', '9. technical_indicators', TechnicalIndicator.objects.count()),
        ('C. Astrology', '10. natal_charts', NatalChart.objects.count()),
        ('C. Astrology', '11. planetary_positions', PlanetaryPosition.objects.count()),
        ('C. Astrology', '12. planetary_aspects', PlanetaryAspect.objects.count()),
        ('C. Astrology', '13. dasha_periods', DashaPeriod.objects.count()),
        ('C. Astrology', '14. astro_events', AstroEvent.objects.count()),
        ('D. Machine Learning', '15. model_experiments', ModelExperiment.objects.count()),
        ('D. Machine Learning', '16. model_metrics', ModelMetric.objects.count()),
        ('D. Machine Learning', '17. predictions', Prediction.objects.count()),
        ('E. Statistical Analysis', '18. statistical_tests', StatisticalTest.objects.count()),
        ('Auth & Roles', '19. app_users', AppUser.objects.count()),
    ]
    return render(request, 'research/overview.html', {
        'active_section': 'research_admin',
        'table_inventory': table_inventory,
        'experiments': ModelExperiment.objects.prefetch_related('metrics').all(),
        'stat_tests': StatisticalTest.objects.all(),
        'instruments': Instrument.objects.all(),
    })


@admin_required
@require_POST
def rerun_ml_suite(request):
    from research.services.ml_analytics import run_ml_and_statistical_suite
    run_ml_and_statistical_suite()
    messages.success(request, 'ML experiments and statistical hypothesis tests re-executed across current cohort!')
    return redirect('research_overview')
