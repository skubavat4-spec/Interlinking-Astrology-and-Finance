from investors.models import BirthDetail, Consent, InvestorPerformance, SurveyResponse
from research.models import NatalChart


def investor_dashboard_context(request):
    """Provides sidebar completion status and investor summary across all dashboard pages."""
    if not request.user.is_authenticated or not getattr(request.user, 'investor_id', None):
        return {}

    investor = request.user.investor
    latest_consent = Consent.objects.filter(investor=investor).order_by('-consent_date', '-consent_id').first()
    has_consent = bool(latest_consent and latest_consent.consent_given)
    has_profile = bool(investor.gender and investor.education_level and investor.income_group)
    birth_detail = BirthDetail.objects.filter(investor=investor).first()
    has_birth = birth_detail is not None
    latest_chart = NatalChart.objects.filter(investor=investor).order_by('-calculated_at').first()
    has_chart = latest_chart is not None
    has_investment_q = SurveyResponse.objects.filter(
        investor=investor,
        risk_tolerance__isnull=False,
        trading_frequency__isnull=False,
    ).exclude(risk_tolerance='').exclude(trading_frequency='').exists()
    has_behavioral_q = SurveyResponse.objects.filter(
        investor=investor,
        overconfidence_score__isnull=False,
        loss_aversion_score__isnull=False,
        herd_behavior_score__isnull=False,
    ).exists()
    has_performance = InvestorPerformance.objects.filter(investor=investor).exists()

    steps = [has_consent, has_profile, has_birth, has_chart, has_investment_q, has_behavioral_q, has_performance]
    completion_pct = int(round((sum(1 for s in steps if s) / len(steps)) * 100))

    return {
        'nav_investor': investor,
        'nav_completion_pct': completion_pct,
        'nav_status': {
            'consent': has_consent,
            'profile': has_profile,
            'birth': has_birth,
            'chart': has_chart,
            'investment_q': has_investment_q,
            'behavioral_q': has_behavioral_q,
            'performance': has_performance,
        },
    }
