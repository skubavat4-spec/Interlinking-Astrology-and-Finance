import json
from datetime import date, timedelta
from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Avg
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import AppUser
from accounts.views import _set_persistent_auth_cookies
from investors.forms import (
    BehavioralFinanceForm,
    BirthDetailForm,
    InvestorPerformanceForm,
    InvestorProfileForm,
    InvestmentQuestionnaireForm,
)
from investors.models import BirthDetail, Consent, InvestorPerformance, SurveyResponse
from research.models import (
    AstroEvent,
    CommodityAstroForecast,
    CryptoAstroForecast,
    DashaPeriod,
    Instrument,
    InvestmentRecommendation,
    MarketPrice,
    ModelExperiment,
    NatalChart,
    PlanetaryAspect,
    PlanetaryPosition,
    Prediction,
    StatisticalTest,
    TechnicalIndicator,
)
from research.services.recommendation_engine import (
    HORIZON_SPECS,
    ensure_investor_recommendations,
    generate_and_save_recommendations,
)
from research.services.astrology_engine import (
    PLANET_SHORT,
    ZODIAC_SIGNS,
    build_north_indian_houses,
    compute_navamsa_d9,
    compute_vedic_drishti,
    format_deg_min,
    generate_and_save_natal_chart,
    get_nakshatra_details,
)
from research.services.geocoding import CITY_DATABASE, search_places


SPA_TRACKED_VIEWS = {
    'investor_home',
    'investor_profile',
    'birth_details',
    'my_birth_chart',
    'investment_questionnaire',
    'behavioral_finance',
    'investment_performance',
    'my_research_results',
    'stock_recommendations',
    'mcx_gold_silver',
    'crypto_forecast',
    'reports_center',
    'settings_consent',
}


def investor_required(view_func):
    """Ensures the authenticated user has a linked Investor profile."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not getattr(request.user, 'investor_id', None):
            messages.info(request, 'Researcher Admin account redirected to Overview.')
            return redirect('research_overview')
        if (
            request.method == 'GET'
            and getattr(request, 'resolver_match', None)
            and request.resolver_match.url_name in SPA_TRACKED_VIEWS
        ):
            request.session['spa_active_view'] = request.resolver_match.url_name
        return view_func(request, *args, **kwargs)
    return _wrapped


def _get_current_dasha(chart):
    if not chart:
        return None
    today = date.today()
    return DashaPeriod.objects.filter(chart=chart, start_date__lte=today, end_date__gte=today).first()


def _maybe_update_predictions(investor):
    """Updates ML predictions and refreshes unexecuted ('planned') stock timing picks."""
    if (
        NatalChart.objects.filter(investor=investor).exists()
        and SurveyResponse.objects.filter(investor=investor).exists()
        and InvestorPerformance.objects.filter(investor=investor).exists()
    ):
        from research.services.ml_analytics import ensure_investor_prediction
        ensure_investor_prediction(investor)

    # Refresh planned recommendations with latest astro/survey context while preserving invested/sold history
    if not InvestmentRecommendation.objects.filter(investor=investor).exists() or InvestmentRecommendation.objects.filter(
        investor=investor, status='planned'
    ).exists():
        generate_and_save_recommendations(investor, total_capital=100000.0, replace_planned=True)


def _next_onboarding_step(investor):
    """Returns (label, url_name) for the investor's next incomplete onboarding step."""
    if not (investor.gender and investor.education_level and investor.income_group):
        return ('Complete My Profile', 'investor_profile')
    if not BirthDetail.objects.filter(investor=investor).exists():
        return ('Enter Birth Details', 'birth_details')
    if not NatalChart.objects.filter(investor=investor).exists():
        return ('Generate Birth Chart', 'my_birth_chart')
    survey = SurveyResponse.objects.filter(investor=investor).first()
    if not (survey and survey.risk_tolerance and survey.trading_frequency):
        return ('Complete Investment Survey', 'investment_questionnaire')
    if not (survey and survey.overconfidence_score is not None):
        return ('Complete Behavioral Profile', 'behavioral_finance')
    if not InvestorPerformance.objects.filter(investor=investor).exists():
        return ('Add Investment Performance', 'investment_performance')
    return ('Explore Research Results', 'my_research_results')


# ==============================================================================
# 01. Dashboard Home
# ==============================================================================

@investor_required
def investor_home(request):
    investor = request.user.investor
    latest_consent = Consent.objects.filter(investor=investor).first()
    birth_detail = BirthDetail.objects.filter(investor=investor).first()
    latest_chart = NatalChart.objects.filter(investor=investor).first()
    latest_survey = SurveyResponse.objects.filter(investor=investor).first()
    performances = list(InvestorPerformance.objects.filter(investor=investor).order_by('period_end'))
    latest_perf = performances[-1] if performances else None
    current_dasha = _get_current_dasha(latest_chart)

    positions = {}
    if latest_chart:
        positions = {p.planet_name: p for p in PlanetaryPosition.objects.filter(chart=latest_chart)}
    moon_pos = positions.get('Moon')
    moon_nak = get_nakshatra_details(float(moon_pos.longitude_degree)) if moon_pos else None

    cohort_avg = SurveyResponse.objects.aggregate(
        lit=Avg('financial_literacy_score'),
        astro=Avg('astrology_belief_score'),
        overc=Avg('overconfidence_score'),
        loss=Avg('loss_aversion_score'),
        herd=Avg('herd_behavior_score'),
    )

    has_perf_data = len(performances) > 0
    has_beh_data = bool(latest_survey and latest_survey.overconfidence_score is not None)

    perf_labels = [p.period_end.strftime('%b %Y') for p in performances]
    perf_roi = [float(p.roi_pct or 0) for p in performances]
    perf_port = [float(p.portfolio_return_pct or 0) for p in performances]

    radar_mine = [
        float(latest_survey.financial_literacy_score or 0) if latest_survey else 0,
        float(latest_survey.astrology_belief_score or 0) if latest_survey else 0,
        float(latest_survey.overconfidence_score or 0) if latest_survey else 0,
        float(latest_survey.loss_aversion_score or 0) if latest_survey else 0,
        float(latest_survey.herd_behavior_score or 0) if latest_survey else 0,
    ]
    radar_cohort = [
        round(float(cohort_avg['lit'] or 70), 1),
        round(float(cohort_avg['astro'] or 55), 1),
        round(float(cohort_avg['overc'] or 58), 1),
        round(float(cohort_avg['loss'] or 60), 1),
        round(float(cohort_avg['herd'] or 48), 1),
    ]

    latest_preds = Prediction.objects.filter(investor=investor).select_related('experiment')[:3]
    recent_astro_events = AstroEvent.objects.all()[:5]
    next_cta_label, next_cta_url = _next_onboarding_step(investor)
    stock_recs = ensure_investor_recommendations(investor)[:4]

    return render(request, 'investors/home.html', {
        'active_section': 'home',
        'investor': investor,
        'latest_consent': latest_consent,
        'birth_detail': birth_detail,
        'latest_chart': latest_chart,
        'latest_survey': latest_survey,
        'latest_perf': latest_perf,
        'current_dasha': current_dasha,
        'asc_pos': positions.get('Ascendant'),
        'moon_pos': moon_pos,
        'moon_nak': moon_nak,
        'sun_pos': positions.get('Sun'),
        'latest_preds': latest_preds,
        'recent_astro_events': recent_astro_events,
        'stock_recs': stock_recs,
        'has_perf_data': has_perf_data,
        'has_beh_data': has_beh_data,
        'next_cta_label': next_cta_label,
        'next_cta_url': next_cta_url,
        'perf_chart_json': json.dumps({
            'labels': perf_labels,
            'roi': perf_roi,
            'portfolio': perf_port,
        }),
        'radar_chart_json': json.dumps({
            'labels': ['Financial Literacy', 'Astrology Belief', 'Overconfidence', 'Loss Aversion', 'Herd Behavior'],
            'mine': radar_mine,
            'cohort': radar_cohort,
        }),
    })


# ==============================================================================
# 02. My Profile
# ==============================================================================

@investor_required
def investor_profile(request):
    investor = request.user.investor
    birth_detail = BirthDetail.objects.filter(investor=investor).first()
    latest_survey = SurveyResponse.objects.filter(investor=investor).first()

    age_display = None
    if birth_detail:
        td = date.today()
        bd = birth_detail.birth_date
        age_display = td.year - bd.year - ((td.month, td.day) < (bd.month, bd.day))
    elif latest_survey and latest_survey.age_at_survey:
        age_display = latest_survey.age_at_survey

    form = InvestorProfileForm(request.POST or None, instance=investor, user=request.user)
    if request.method == 'POST' and form.is_valid():
        inv = form.save()
        if inv.status == 'onboarding' and inv.gender and inv.education_level and inv.income_group:
            inv.status = 'active'
            inv.save(update_fields=['status'])
        request.user.email = form.cleaned_data['email']
        request.user.username = form.cleaned_data['username']
        request.user.save(update_fields=['email', 'username'])
        messages.success(request, 'Your profile has been updated.')
        resp = redirect('investor_profile')
        _set_persistent_auth_cookies(resp, request.user, request)
        return resp

    return render(request, 'investors/profile.html', {
        'active_section': 'profile',
        'investor': investor,
        'form': form,
        'age_display': age_display,
    })


# ==============================================================================
# 03. Birth Details
# ==============================================================================

@investor_required
def birth_details(request):
    investor = request.user.investor
    instance = BirthDetail.objects.filter(investor=investor).first()
    form = BirthDetailForm(request.POST or None, instance=instance)

    if request.method == 'POST' and form.is_valid():
        bd = form.save(commit=False)
        bd.investor = investor
        bd.save()
        chart = generate_and_save_natal_chart(investor, bd)
        _maybe_update_predictions(investor)
        action = request.POST.get('action', 'save')
        if action == 'generate':
            messages.success(request, f'Birth details saved and Sidereal Natal Chart #{chart.chart_id} generated!')
            return redirect('my_birth_chart')
        messages.success(request, 'Birth details and Janam Kundali synced across all dashboard modules.')
        return redirect('birth_details')

    city_presets_json = json.dumps([
        {'name': name, 'lat': coords[0], 'lon': coords[1], 'tz': coords[2]}
        for name, coords in CITY_DATABASE.items()
    ])

    return render(request, 'investors/birth_details.html', {
        'active_section': 'birth_details',
        'form': form,
        'birth_detail': instance,
        'city_presets_json': city_presets_json,
    })


@investor_required
def geocode_search(request):
    q = request.GET.get('q', '').strip()
    return JsonResponse({'results': search_places(q, limit=6)})


# ==============================================================================
# 04. My Birth Chart
# ==============================================================================

@investor_required
def my_birth_chart(request):
    investor = request.user.investor
    birth_detail = BirthDetail.objects.filter(investor=investor).first()
    chart = NatalChart.objects.filter(investor=investor).first()

    if request.method == 'POST' and request.POST.get('action') == 'regenerate':
        if not birth_detail:
            messages.warning(request, 'Please enter your Birth Details first before generating a chart.')
            return redirect('birth_details')
        chart = generate_and_save_natal_chart(investor, birth_detail)
        _maybe_update_predictions(investor)
        messages.success(request, f'Janam Kundali & Nakshatra recalculated from your exact birth details!')
        return redirect('my_birth_chart')

    positions = list(PlanetaryPosition.objects.filter(chart=chart)) if chart else []
    aspects = list(PlanetaryAspect.objects.filter(chart=chart)) if chart else []
    today = date.today()
    all_dashas = list(DashaPeriod.objects.filter(chart=chart)) if chart else []
    dashas = [d for d in all_dashas if d.end_date >= today][:40]
    current_dasha = _get_current_dasha(chart)

    # Summarize Mahadashas in chronological order
    maha_summary = []
    seen_maha = {}
    for d in all_dashas:
        if d.maha_dasha_lord not in seen_maha:
            seen_maha[d.maha_dasha_lord] = {
                'lord': d.maha_dasha_lord,
                'start': d.start_date,
                'end': d.end_date,
            }
            maha_summary.append(seen_maha[d.maha_dasha_lord])
        else:
            seen_maha[d.maha_dasha_lord]['end'] = d.end_date
    for m in maha_summary:
        m['is_current'] = bool(m['start'] <= today <= m['end'])

    pos_map = {p.planet_name: p for p in positions}
    asc = pos_map.get('Ascendant')
    sun = pos_map.get('Sun')
    moon = pos_map.get('Moon')
    asc_sign_idx = ZODIAC_SIGNS.index(asc.zodiac_sign) if asc and asc.zodiac_sign in ZODIAC_SIGNS else 0

    moon_nak = get_nakshatra_details(float(moon.longitude_degree)) if moon else {'nakshatra': '--', 'pada': '--', 'lord': '--'}
    sun_nak = get_nakshatra_details(float(sun.longitude_degree)) if sun else {'nakshatra': '--', 'pada': '--', 'lord': '--'}
    asc_nak = get_nakshatra_details(float(asc.longitude_degree)) if asc else {'nakshatra': '--', 'pada': '--', 'lord': '--'}

    # Ordered planet list: Sun..Ketu + Ascendant
    planet_order = ['Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu', 'Ketu', 'Ascendant']
    ordered_positions = sorted(
        positions,
        key=lambda p: planet_order.index(p.planet_name) if p.planet_name in planet_order else 99,
    )
    enriched_positions = []
    for p in ordered_positions:
        nak = get_nakshatra_details(float(p.longitude_degree))
        rashi_num = ZODIAC_SIGNS.index(p.zodiac_sign) + 1 if p.zodiac_sign in ZODIAC_SIGNS else 1
        enriched_positions.append({
            'obj': p,
            'rashi_num': rashi_num,
            'deg_min': format_deg_min(float(p.degree_in_sign)),
            'nakshatra': nak['nakshatra'],
            'pada': nak['pada'],
            'nak_lord': nak['lord'],
        })

    planet_house_pairs = [(p.planet_name, p.house_number, p.retrograde) for p in positions]
    houses = build_north_indian_houses(asc_sign_idx, planet_house_pairs)
    houses_12_list = [houses[h] for h in range(1, 13)]

    d9_data = compute_navamsa_d9(positions) if positions else {'d9_asc_sign': '--', 'rows': [], 'houses': {}}
    vedic_drishti = compute_vedic_drishti(positions) if positions else []

    wheel_planets = [
        {
            'name': p.planet_name,
            'short': PLANET_SHORT.get(p.planet_name, p.planet_name[:2]),
            'lon': float(p.longitude_degree),
            'sign': p.zodiac_sign,
            'deg': float(p.degree_in_sign),
            'retrograde': p.retrograde,
        }
        for p in positions
    ]

    return render(request, 'investors/birth_chart.html', {
        'active_section': 'birth_chart',
        'birth_detail': birth_detail,
        'chart': chart,
        'positions': positions,
        'enriched_positions': enriched_positions,
        'aspects': aspects,
        'vedic_drishti': vedic_drishti,
        'dashas': dashas,
        'maha_summary': maha_summary,
        'current_dasha': current_dasha,
        'asc': asc,
        'sun': sun,
        'moon': moon,
        'moon_nak': moon_nak,
        'sun_nak': sun_nak,
        'asc_nak': asc_nak,
        'retro_count': sum(1 for p in positions if p.retrograde),
        'houses': houses,
        'houses_12_list': houses_12_list,
        'd9_data': d9_data,
        'wheel_planets_json': json.dumps(wheel_planets),
    })


# ==============================================================================
# 05. Investment Questionnaire
# ==============================================================================

@investor_required
def investment_questionnaire(request):
    investor = request.user.investor
    latest_survey = SurveyResponse.objects.filter(investor=investor).first()
    birth_detail = BirthDetail.objects.filter(investor=investor).first()

    default_age = 30
    if latest_survey and latest_survey.age_at_survey:
        default_age = latest_survey.age_at_survey
    elif birth_detail:
        td = date.today()
        bd = birth_detail.birth_date
        default_age = td.year - bd.year - ((td.month, td.day) < (bd.month, bd.day))

    initial = {
        'age_at_survey': default_age,
        'investment_experience_years': latest_survey.investment_experience_years if latest_survey and latest_survey.investment_experience_years is not None else 3.0,
        'trading_frequency': latest_survey.trading_frequency if latest_survey and latest_survey.trading_frequency else 'Weekly / Swing',
        'risk_tolerance': latest_survey.risk_tolerance if latest_survey and latest_survey.risk_tolerance else 'Medium',
    }
    form = InvestmentQuestionnaireForm(request.POST or None, initial=initial)

    if request.method == 'POST' and form.is_valid():
        survey = latest_survey or SurveyResponse(investor=investor, survey_date=date.today())
        survey.survey_date = date.today()
        survey.age_at_survey = form.cleaned_data['age_at_survey']
        survey.investment_experience_years = form.cleaned_data['investment_experience_years']
        survey.risk_tolerance = form.cleaned_data['risk_tolerance']
        survey.trading_frequency = form.cleaned_data['trading_frequency']
        survey.questionnaire_version = 'BFAS-v1.0'
        survey.save()
        _maybe_update_predictions(investor)
        messages.success(request, 'Investment questionnaire saved.')
        return redirect('investment_questionnaire')

    return render(request, 'investors/investment_questionnaire.html', {
        'active_section': 'investment_q',
        'form': form,
        'latest_survey': latest_survey,
    })


# ==============================================================================
# 06. Behavioral Finance
# ==============================================================================

@investor_required
def behavioral_finance(request):
    investor = request.user.investor
    latest_survey = SurveyResponse.objects.filter(investor=investor).first()

    initial = {}
    if latest_survey:
        initial = {
            'financial_literacy_score': latest_survey.financial_literacy_score if latest_survey.financial_literacy_score is not None else 75,
            'astrology_belief_score': latest_survey.astrology_belief_score if latest_survey.astrology_belief_score is not None else 60,
        }
        if latest_survey.overconfidence_score is not None:
            lvl = max(1, min(5, round(float(latest_survey.overconfidence_score) / 20)))
            initial['overconfidence_q1'] = lvl
            initial['overconfidence_q2'] = lvl
        if latest_survey.loss_aversion_score is not None:
            lvl = max(1, min(5, round(float(latest_survey.loss_aversion_score) / 20)))
            initial['loss_aversion_q1'] = lvl
            initial['loss_aversion_q2'] = lvl
        if latest_survey.herd_behavior_score is not None:
            lvl = max(1, min(5, round(float(latest_survey.herd_behavior_score) / 20)))
            initial['herd_behavior_q1'] = lvl
            initial['herd_behavior_q2'] = lvl

    form = BehavioralFinanceForm(request.POST or None, initial=initial)

    if request.method == 'POST' and form.is_valid():
        cd = form.cleaned_data
        overc_final = round(((cd['overconfidence_q1'] + cd['overconfidence_q2']) / 10.0) * 100.0, 2)
        loss_final = round(((cd['loss_aversion_q1'] + cd['loss_aversion_q2']) / 10.0) * 100.0, 2)
        herd_final = round(((cd['herd_behavior_q1'] + cd['herd_behavior_q2']) / 10.0) * 100.0, 2)

        survey = latest_survey or SurveyResponse(investor=investor, survey_date=date.today())
        survey.survey_date = date.today()
        survey.overconfidence_score = Decimal(str(overc_final))
        survey.loss_aversion_score = Decimal(str(loss_final))
        survey.herd_behavior_score = Decimal(str(herd_final))
        survey.financial_literacy_score = cd['financial_literacy_score']
        survey.astrology_belief_score = cd['astrology_belief_score']
        survey.questionnaire_version = 'BFAS-v1.0'
        survey.save()
        _maybe_update_predictions(investor)
        messages.success(request, 'Behavioral finance profile computed and saved!')
        return redirect('behavioral_finance')

    cohort_avg = SurveyResponse.objects.aggregate(
        lit=Avg('financial_literacy_score'),
        astro=Avg('astrology_belief_score'),
        overc=Avg('overconfidence_score'),
        loss=Avg('loss_aversion_score'),
        herd=Avg('herd_behavior_score'),
    )

    chart_payload = {
        'labels': ['Overconfidence', 'Loss Aversion', 'Herd Behavior', 'Financial Literacy', 'Astrology Belief'],
        'mine': [
            float(latest_survey.overconfidence_score or 0) if latest_survey else 0,
            float(latest_survey.loss_aversion_score or 0) if latest_survey else 0,
            float(latest_survey.herd_behavior_score or 0) if latest_survey else 0,
            float(latest_survey.financial_literacy_score or 0) if latest_survey else 0,
            float(latest_survey.astrology_belief_score or 0) if latest_survey else 0,
        ],
        'cohort': [
            round(float(cohort_avg['overc'] or 58), 1),
            round(float(cohort_avg['loss'] or 60), 1),
            round(float(cohort_avg['herd'] or 48), 1),
            round(float(cohort_avg['lit'] or 75), 1),
            round(float(cohort_avg['astro'] or 55), 1),
        ],
    }

    return render(request, 'investors/behavioral_finance.html', {
        'active_section': 'behavioral',
        'form': form,
        'latest_survey': latest_survey,
        'behavioral_chart_json': json.dumps(chart_payload),
    })


# ==============================================================================
# 07. Investment Performance
# ==============================================================================

@investor_required
def investment_performance(request):
    investor = request.user.investor
    form = InvestorPerformanceForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        perf = form.save(commit=False)
        perf.investor = investor
        perf.verified_status = False
        perf.save()
        _maybe_update_predictions(investor)
        messages.success(request, 'Investment performance period recorded!')
        return redirect('investment_performance')

    records = list(InvestorPerformance.objects.filter(investor=investor).order_by('period_end'))
    avg_roi = sum(float(r.roi_pct or 0) for r in records) / len(records) if records else 0
    avg_sharpe = sum(float(r.sharpe_ratio or 0) for r in records) / len(records) if records else 0
    avg_win = sum(float(r.win_rate_pct or 0) for r in records) / len(records) if records else 0
    total_pnl = sum(float(r.profit_loss_amount or 0) for r in records)

    perf_charts = {
        'labels': [r.period_end.strftime('%b %Y') for r in records],
        'roi': [float(r.roi_pct or 0) for r in records],
        'portfolio_return': [float(r.portfolio_return_pct or 0) for r in records],
        'win_rate': [float(r.win_rate_pct or 0) for r in records],
        'sharpe': [float(r.sharpe_ratio or 0) for r in records],
    }

    return render(request, 'investors/performance.html', {
        'active_section': 'performance',
        'form': form,
        'records': list(reversed(records)),
        'has_records': len(records) > 0,
        'avg_roi': round(avg_roi, 2),
        'avg_sharpe': round(avg_sharpe, 2),
        'avg_win': round(avg_win, 2),
        'total_pnl': round(total_pnl, 2),
        'perf_charts_json': json.dumps(perf_charts),
    })


@investor_required
@require_POST
def delete_performance(request, performance_id):
    perf = get_object_or_404(InvestorPerformance, performance_id=performance_id, investor=request.user.investor)
    perf.delete()
    messages.info(request, 'Performance entry removed.')
    return redirect('investment_performance')


# ==============================================================================
# 08. My Research Results
# ==============================================================================

@investor_required
def my_research_results(request):
    investor = request.user.investor
    if not Prediction.objects.filter(investor=investor).exists():
        _maybe_update_predictions(investor)

    chart = NatalChart.objects.filter(investor=investor).first()
    survey = SurveyResponse.objects.filter(investor=investor).first()
    latest_perf = InvestorPerformance.objects.filter(investor=investor).first()
    current_dasha = _get_current_dasha(chart)
    positions = list(PlanetaryPosition.objects.filter(chart=chart)) if chart else []
    predictions = list(Prediction.objects.filter(investor=investor).select_related('experiment'))
    experiments = list(ModelExperiment.objects.prefetch_related('metrics').all()[:3])
    stat_tests = list(StatisticalTest.objects.all()[:6])

    cohort_points = []
    my_point = None
    for inv_s in SurveyResponse.objects.select_related('investor').all():
        perf_s = InvestorPerformance.objects.filter(investor=inv_s.investor).order_by('-period_end', '-performance_id').first()
        if not perf_s or inv_s.financial_literacy_score is None or perf_s.roi_pct is None:
            continue
        pt = {
            'x': round(float(inv_s.financial_literacy_score), 2),
            'y': round(float(perf_s.roi_pct), 2),
            'astro': round(float(inv_s.astrology_belief_score or 50), 1),
            'label': 'You' if inv_s.investor_id == investor.investor_id else 'Cohort Participant',
        }
        if inv_s.investor_id == investor.investor_id:
            my_point = pt
        else:
            cohort_points.append(pt)

    # Interactive Instrument Switcher
    instruments = list(Instrument.objects.filter(is_active=True))
    selected_symbol = request.GET.get('symbol')
    selected_inst = (
        Instrument.objects.filter(symbol=selected_symbol).first()
        if selected_symbol else None
    ) or Instrument.objects.filter(symbol='NIFTY50').first() or Instrument.objects.first()

    market_series = {'dates': [], 'close': [], 'ema20': [], 'ema50': [], 'rsi': []}
    latest_ind = None
    latest_price = None
    if selected_inst:
        prices = list(MarketPrice.objects.filter(instrument=selected_inst).order_by('-trade_date')[:60])[::-1]
        latest_price = prices[-1] if prices else None
        ind_map = {
            ind.trade_date: ind
            for ind in TechnicalIndicator.objects.filter(instrument=selected_inst)
        }
        latest_ind = TechnicalIndicator.objects.filter(instrument=selected_inst).order_by('-trade_date').first()
        for mp in prices:
            ind = ind_map.get(mp.trade_date)
            market_series['dates'].append(mp.trade_date.strftime('%d %b'))
            market_series['close'].append(float(mp.close_price))
            market_series['ema20'].append(float(ind.ema_20) if ind and ind.ema_20 else float(mp.close_price))
            market_series['ema50'].append(float(ind.ema_50) if ind and ind.ema_50 else float(mp.close_price))
            market_series['rsi'].append(float(ind.rsi_14) if ind and ind.rsi_14 else 50.0)

    exp_chart = {'labels': [], 'values': []}
    for exp in experiments:
        for m in exp.metrics.all():
            exp_chart['labels'].append(f'{exp.algorithm_name[:14]} · {m.metric_name}')
            exp_chart['values'].append(round(float(m.metric_value), 3))

    stock_recs = ensure_investor_recommendations(investor)

    return render(request, 'investors/research_results.html', {
        'active_section': 'research_results',
        'chart': chart,
        'survey': survey,
        'latest_perf': latest_perf,
        'current_dasha': current_dasha,
        'positions': positions,
        'predictions': predictions,
        'stock_recs': stock_recs,
        'experiments': experiments,
        'stat_tests': stat_tests,
        'instruments': instruments,
        'selected_inst': selected_inst,
        'latest_ind': latest_ind,
        'latest_price': latest_price,
        'astro_events': AstroEvent.objects.all()[:6],
        'scatter_json': json.dumps({'cohort': cohort_points, 'mine': my_point}),
        'market_json': json.dumps(market_series),
        'exp_chart_json': json.dumps(exp_chart),
    })


# ==============================================================================
# 08B. Where to Invest & Exact Stock Buy/Sell Timing Planner
# ==============================================================================

@investor_required
def stock_recommendations(request):
    investor = request.user.investor
    survey = SurveyResponse.objects.filter(investor=investor).first()
    chart = NatalChart.objects.filter(investor=investor).first()
    current_dasha = _get_current_dasha(chart)
    instruments = list(Instrument.objects.filter(is_active=True))

    if request.method == 'POST':
        action = request.POST.get('action', 'generate')
        if action == 'generate':
            try:
                capital = float(request.POST.get('total_capital', 100000) or 100000)
                if capital < 1000:
                    capital = 1000.0
            except ValueError:
                capital = 100000.0
            horizon = request.POST.get('horizon') or None
            focus_symbol = (request.POST.get('focus_symbol') or '').strip() or None
            created = generate_and_save_recommendations(
                investor,
                total_capital=capital,
                horizon=horizon,
                focus_symbol=focus_symbol,
                replace_planned=True,
            )
            messages.success(
                request,
                f'Generated & saved {len(created)} personalized stock recommendation(s) with exact Buy & Sell dates/times!',
            )
            return redirect('stock_recommendations')

        if action == 'update_status':
            rec_id = request.POST.get('rec_id')
            rec = get_object_or_404(InvestmentRecommendation, recommendation_id=rec_id, investor=investor)
            new_status = request.POST.get('status', rec.status)
            if new_status in ('planned', 'invested', 'sold'):
                rec.status = new_status
            rec.notes = (request.POST.get('notes') or '').strip()
            rec.save(update_fields=['status', 'notes', 'updated_at'])
            messages.success(request, f'{rec.stock_symbol} updated to "{rec.get_status_display()}" and saved.')
            return redirect('stock_recommendations')

        if action == 'delete_rec':
            rec_id = request.POST.get('rec_id')
            rec = get_object_or_404(InvestmentRecommendation, recommendation_id=rec_id, investor=investor)
            rec.delete()
            messages.info(request, 'Recommendation removed.')
            return redirect('stock_recommendations')

    recommendations = ensure_investor_recommendations(investor)
    planned_recs = [r for r in recommendations if r.status == 'planned']
    active_recs = [r for r in recommendations if r.status in ('invested', 'sold')]
    total_allocated = sum(float(r.invest_amount or 0) for r in planned_recs) or 100000.0
    default_horizon = survey.trading_frequency if survey and survey.trading_frequency else 'Weekly / Swing'

    return render(request, 'investors/stock_recommendations.html', {
        'active_section': 'stock_recommendations',
        'recommendations': recommendations,
        'planned_recs': planned_recs,
        'active_recs': active_recs,
        'instruments': instruments,
        'horizons': list(HORIZON_SPECS.keys()),
        'default_horizon': default_horizon,
        'total_allocated': round(total_allocated, 2),
        'chart': chart,
        'survey': survey,
        'current_dasha': current_dasha,
    })


# ==============================================================================
# 08C. MCX Gold & Silver Current + Future Price (Birth Date, Kundali & Rashi)
# ==============================================================================

def _sync_investor_birth_detail(investor, bdate_override, btime_override):
    """Keeps BirthDetail & NatalChart synced when user updates Birth Date/Time in MCX or Crypto."""
    if not bdate_override:
        return BirthDetail.objects.filter(investor=investor).first()
    from datetime import time as dt_time
    bd = BirthDetail.objects.filter(investor=investor).first()
    changed = False
    if not bd:
        bd = BirthDetail.objects.create(
            investor=investor,
            birth_date=bdate_override,
            birth_time=btime_override or dt_time(9, 30),
            birth_place='Mumbai, India',
            latitude=Decimal('19.076000'),
            longitude=Decimal('72.877700'),
            timezone='Asia/Kolkata',
        )
        changed = True
    else:
        if bd.birth_date != bdate_override:
            bd.birth_date = bdate_override
            changed = True
        if btime_override and bd.birth_time != btime_override:
            bd.birth_time = btime_override
            changed = True
        if changed:
            bd.save()
    if changed or not NatalChart.objects.filter(investor=investor).exists():
        generate_and_save_natal_chart(investor, bd)
        _maybe_update_predictions(investor)
    return bd


@investor_required
def mcx_gold_silver(request):
    from research.services.commodity_astro import (
        RASHI_CHOICES,
        ensure_mcx_commodities_seeded,
        generate_and_save_commodity_forecasts,
    )

    investor = request.user.investor
    birth_detail = BirthDetail.objects.filter(investor=investor).first()
    chart = NatalChart.objects.filter(investor=investor).first()
    positions = {p.planet_name: p for p in PlanetaryPosition.objects.filter(chart=chart)} if chart else {}
    moon_pos = positions.get('Moon')
    default_rashi = moon_pos.zodiac_sign if moon_pos else ''
    default_bdate = birth_detail.birth_date if birth_detail else date(1995, 1, 15)
    default_btime = birth_detail.birth_time if birth_detail else None

    if request.method == 'POST':
        action = request.POST.get('action', 'forecast')
        if action == 'delete_forecast':
            fc_id = request.POST.get('forecast_id')
            fc = get_object_or_404(CommodityAstroForecast, forecast_id=fc_id, investor=investor)
            fc.delete()
            messages.info(request, 'Forecast record removed.')
            return redirect('mcx_gold_silver')

        bdate_str = (request.POST.get('birth_date') or '').strip()
        btime_str = (request.POST.get('birth_time') or '').strip()
        rashi_val = (request.POST.get('rashi_name') or '').strip() or None
        refresh_live = request.POST.get('refresh_live') == '1'

        bdate_override = None
        if bdate_str:
            try:
                bdate_override = date.fromisoformat(bdate_str)
            except ValueError:
                bdate_override = None

        btime_override = None
        if btime_str:
            try:
                parts = [int(x) for x in btime_str.split(':')]
                from datetime import time as dt_time
                btime_override = dt_time(parts[0], parts[1])
            except Exception:
                btime_override = None

        if bdate_override:
            _sync_investor_birth_detail(investor, bdate_override, btime_override)

        generate_and_save_commodity_forecasts(
            investor,
            birth_date_override=bdate_override,
            birth_time_override=btime_override,
            rashi_override=rashi_val,
            refresh_live=refresh_live,
        )
        messages.success(
            request,
            'MCX Gold & Silver current & future price forecast calculated from your Birth Date, Kundali & Rashi!',
        )
        return redirect('mcx_gold_silver')

    inst_map, _ = ensure_mcx_commodities_seeded(refresh_live=False)
    existing_gold = CommodityAstroForecast.objects.filter(investor=investor, commodity='GOLD').first()
    existing_silver = CommodityAstroForecast.objects.filter(investor=investor, commodity='SILVER').first()
    needs_sync = bool(
        birth_detail
        and (
            not existing_gold
            or not existing_silver
            or existing_gold.birth_date_used != birth_detail.birth_date
        )
    )
    if not (existing_gold and existing_silver) or needs_sync:
        generate_and_save_commodity_forecasts(investor, refresh_live=False)
        existing_gold = CommodityAstroForecast.objects.filter(investor=investor, commodity='GOLD').first()
        existing_silver = CommodityAstroForecast.objects.filter(investor=investor, commodity='SILVER').first()

    gold_inst = inst_map['MCX-GOLD']
    silver_inst = inst_map['MCX-SILVER']
    gold_hist = list(MarketPrice.objects.filter(instrument=gold_inst).order_by('-trade_date')[:30])[::-1]
    silver_hist = list(MarketPrice.objects.filter(instrument=silver_inst).order_by('-trade_date')[:30])[::-1]
    gold_ind = TechnicalIndicator.objects.filter(instrument=gold_inst).order_by('-trade_date').first()
    silver_ind = TechnicalIndicator.objects.filter(instrument=silver_inst).order_by('-trade_date').first()

    today = date.today()
    future_dates = [
        (today + timedelta(days=7)).strftime('%d %b %Y'),
        (today + timedelta(days=30)).strftime('%d %b %Y'),
        (today + timedelta(days=90)).strftime('%d %b %Y'),
        (today + timedelta(days=180)).strftime('%d %b %Y'),
        (today + timedelta(days=365)).strftime('%d %b %Y'),
    ]

    gold_chart_json = json.dumps({
        'labels': [p.trade_date.strftime('%d %b') for p in gold_hist] + ['+7D', '+1M', '+3M', '+6M', '+1Y'],
        'history': [float(p.close_price) for p in gold_hist] + [None] * 5,
        'forecast': [None] * (len(gold_hist) - 1)
        + ([float(gold_hist[-1].close_price)] if gold_hist else [])
        + (
            [
                float(existing_gold.forecast_7d_price),
                float(existing_gold.forecast_30d_price),
                float(existing_gold.forecast_90d_price),
                float(existing_gold.forecast_180d_price),
                float(existing_gold.forecast_365d_price),
            ]
            if existing_gold else []
        ),
    })

    silver_chart_json = json.dumps({
        'labels': [p.trade_date.strftime('%d %b') for p in silver_hist] + ['+7D', '+1M', '+3M', '+6M', '+1Y'],
        'history': [float(p.close_price) for p in silver_hist] + [None] * 5,
        'forecast': [None] * (len(silver_hist) - 1)
        + ([float(silver_hist[-1].close_price)] if silver_hist else [])
        + (
            [
                float(existing_silver.forecast_7d_price),
                float(existing_silver.forecast_30d_price),
                float(existing_silver.forecast_90d_price),
                float(existing_silver.forecast_180d_price),
                float(existing_silver.forecast_365d_price),
            ]
            if existing_silver else []
        ),
    })

    history_records = list(CommodityAstroForecast.objects.filter(investor=investor)[:12])

    return render(request, 'investors/mcx_gold_silver.html', {
        'active_section': 'mcx_gold_silver',
        'gold_fc': existing_gold,
        'silver_fc': existing_silver,
        'gold_ind': gold_ind,
        'silver_ind': silver_ind,
        'future_dates': future_dates,
        'rashi_choices': RASHI_CHOICES,
        'default_rashi': default_rashi,
        'default_bdate': default_bdate,
        'default_btime': default_btime,
        'birth_detail': birth_detail,
        'chart': chart,
        'gold_chart_json': gold_chart_json,
        'silver_chart_json': silver_chart_json,
        'history_records': history_records,
    })


# ==============================================================================
# 08D. Cryptocurrency Astro Price Forecast (BTC, ETH, SOL, BNB, XRP)
# ==============================================================================

@investor_required
def crypto_forecast(request):
    from research.services.commodity_astro import RASHI_CHOICES
    from research.services.crypto_astro import (
        CRYPTO_COINS,
        ensure_crypto_seeded,
        generate_and_save_crypto_forecasts,
    )

    investor = request.user.investor
    birth_detail = BirthDetail.objects.filter(investor=investor).first()
    chart = NatalChart.objects.filter(investor=investor).order_by('-calculated_at').first()
    positions = {p.planet_name: p for p in PlanetaryPosition.objects.filter(chart=chart)} if chart else {}
    moon_pos = positions.get('Moon')
    default_rashi = moon_pos.zodiac_sign if moon_pos else ''
    default_bdate = birth_detail.birth_date if birth_detail else date(1995, 1, 15)
    default_btime = birth_detail.birth_time if birth_detail else None

    if request.method == 'POST':
        action = request.POST.get('action', 'forecast')
        if action == 'delete_forecast':
            fc_id = request.POST.get('forecast_id')
            fc = get_object_or_404(CryptoAstroForecast, forecast_id=fc_id, investor=investor)
            fc.delete()
            messages.info(request, 'Crypto forecast entry removed.')
            return redirect('crypto_forecast')

        bdate_str = (request.POST.get('birth_date') or '').strip()
        btime_str = (request.POST.get('birth_time') or '').strip()
        rashi_val = (request.POST.get('rashi_name') or '').strip() or None
        refresh_live = request.POST.get('refresh_live') == '1'

        bdate_override = None
        if bdate_str:
            try:
                bdate_override = date.fromisoformat(bdate_str)
            except ValueError:
                bdate_override = None

        btime_override = None
        if btime_str:
            try:
                parts = [int(x) for x in btime_str.split(':')]
                from datetime import time as dt_time
                btime_override = dt_time(parts[0], parts[1])
            except Exception:
                btime_override = None

        if bdate_override:
            _sync_investor_birth_detail(investor, bdate_override, btime_override)

        generate_and_save_crypto_forecasts(
            investor,
            birth_date_override=bdate_override,
            birth_time_override=btime_override,
            rashi_override=rashi_val,
            refresh_live=refresh_live,
        )
        messages.success(
            request,
            'Cryptocurrency current & future prices calculated from your Birth Date, Kundali & Rashi!',
        )
        return redirect('crypto_forecast')

    ensure_crypto_seeded(refresh_live=False)
    coin_symbols = [c['symbol'] for c in CRYPTO_COINS]
    latest_by_coin = {}
    for sym in coin_symbols:
        rec = CryptoAstroForecast.objects.filter(investor=investor, coin_symbol=sym).first()
        if rec:
            latest_by_coin[sym] = rec

    needs_crypto_sync = bool(
        birth_detail
        and (
            len(latest_by_coin) < len(coin_symbols)
            or any(c.birth_date_used != birth_detail.birth_date for c in latest_by_coin.values())
        )
    )
    if len(latest_by_coin) < len(coin_symbols) or needs_crypto_sync:
        generate_and_save_crypto_forecasts(investor, refresh_live=False)
        for sym in coin_symbols:
            latest_by_coin[sym] = CryptoAstroForecast.objects.filter(investor=investor, coin_symbol=sym).first()

    latest_coins = [latest_by_coin[s] for s in coin_symbols if latest_by_coin.get(s)]
    top_coin = max(latest_coins, key=lambda c: float(c.astro_suitability_score)) if latest_coins else None

    today = date.today()
    future_dates = [
        (today + timedelta(days=7)).strftime('%d %b %Y'),
        (today + timedelta(days=30)).strftime('%d %b %Y'),
        (today + timedelta(days=90)).strftime('%d %b %Y'),
        (today + timedelta(days=180)).strftime('%d %b %Y'),
        (today + timedelta(days=365)).strftime('%d %b %Y'),
    ]

    compare_payload = [
        {
            'symbol': c.coin_symbol.replace('-INR', ''),
            'name': c.coin_name,
            'prices': [
                float(c.current_price_inr),
                float(c.forecast_7d_inr),
                float(c.forecast_30d_inr),
                float(c.forecast_90d_inr),
                float(c.forecast_180d_inr),
                float(c.forecast_365d_inr),
            ],
        }
        for c in latest_coins
    ]

    history_records = list(CryptoAstroForecast.objects.filter(investor=investor)[:15])

    return render(request, 'investors/crypto_forecast.html', {
        'active_section': 'crypto_forecast',
        'latest_coins': latest_coins,
        'top_coin': top_coin,
        'future_dates': future_dates,
        'rashi_choices': RASHI_CHOICES,
        'default_rashi': default_rashi,
        'default_bdate': default_bdate,
        'default_btime': default_btime,
        'compare_json': json.dumps(compare_payload),
        'history_records': history_records,
    })


# ==============================================================================
# 09. Reports
# ==============================================================================

@investor_required
def reports_center(request):
    investor = request.user.investor
    return render(request, 'investors/reports.html', {
        'active_section': 'reports',
        'investor': investor,
        'has_chart': NatalChart.objects.filter(investor=investor).exists(),
        'perf_count': InvestorPerformance.objects.filter(investor=investor).count(),
        'survey_count': SurveyResponse.objects.filter(investor=investor).count(),
    })


@investor_required
def download_full_pdf(request):
    from investors.reports import build_full_research_pdf
    return build_full_research_pdf(request.user)


@investor_required
def download_chart_pdf(request):
    from investors.reports import build_birth_chart_pdf
    return build_birth_chart_pdf(request.user)


@investor_required
def download_mcx_pdf(request):
    from investors.reports import build_mcx_forecast_pdf
    return build_mcx_forecast_pdf(request.user)


@investor_required
def download_performance_csv(request):
    from investors.reports import export_performance_csv
    return export_performance_csv(request.user.investor)


@investor_required
def download_astrology_csv(request):
    from investors.reports import export_astrology_csv
    return export_astrology_csv(request.user.investor)


@investor_required
def download_survey_csv(request):
    from investors.reports import export_survey_csv
    return export_survey_csv(request.user.investor)


# ==============================================================================
# 10. Settings & Consent
# ==============================================================================

@investor_required
def settings_consent(request):
    investor = request.user.investor
    latest_consent = Consent.objects.filter(investor=investor).first()
    pw_form = PasswordChangeForm(request.user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_email':
            new_email = request.POST.get('email', '').strip().lower()
            if not new_email:
                messages.error(request, 'Please enter a valid email address.')
            elif AppUser.objects.filter(email__iexact=new_email).exclude(pk=request.user.pk).exists():
                messages.error(request, 'That email address is already registered to another user.')
            else:
                request.user.email = new_email
                request.user.save(update_fields=['email'])
                messages.success(request, 'Account email updated.')
        elif action == 'grant_consent':
            Consent.objects.create(
                investor=investor,
                consent_version='v1.0',
                consent_given=True,
                consent_date=timezone.now(),
                data_use_scope='Anonymized academic research on astrology features, behavioral biases, and market returns.',
            )
            investor.status = 'active'
            investor.save(update_fields=['status'])
            messages.success(request, 'Research participation consent granted.')
        elif action == 'withdraw_consent':
            Consent.objects.create(
                investor=investor,
                consent_version='v1.0',
                consent_given=False,
                consent_date=latest_consent.consent_date if latest_consent else None,
                withdrawal_date=timezone.now(),
                data_use_scope='Participant withdrew consent for ongoing research inclusion.',
            )
            investor.status = 'withdrawn'
            investor.save(update_fields=['status'])
            messages.warning(request, 'Research consent withdrawn.')
        elif action == 'change_password':
            pw_form = PasswordChangeForm(request.user, request.POST)
            if pw_form.is_valid():
                user = pw_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Password changed successfully!')
                resp = redirect('settings_consent')
                _set_persistent_auth_cookies(resp, user, request)
                return resp
        if action != 'change_password':
            resp = redirect('settings_consent')
            _set_persistent_auth_cookies(resp, request.user, request)
            return resp

    consent_history = Consent.objects.filter(investor=investor)[:10]
    return render(request, 'investors/settings.html', {
        'active_section': 'settings',
        'investor': investor,
        'latest_consent': latest_consent,
        'consent_history': consent_history,
        'pw_form': pw_form,
    })
