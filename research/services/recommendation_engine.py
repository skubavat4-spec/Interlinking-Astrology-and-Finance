"""
Astrology + Technical + Risk-Aligned Stock Recommendation & Exact Buy/Sell Timing Engine.
Computes personalized "Where to Invest", "Which Stock", and exact Buy/Sell Date & Time windows,
persisting every recommendation in the investment_recommendations table.
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from investors.models import SurveyResponse
from research.models import (
    DashaPeriod,
    Instrument,
    InvestmentRecommendation,
    MarketPrice,
    NatalChart,
    PlanetaryPosition,
    TechnicalIndicator,
)
from research.services.astrology_engine import get_nakshatra_details

IST = ZoneInfo('Asia/Kolkata')

INSTRUMENT_PROFILE = {
    'NIFTY50': {
        'where': 'Diversified Large-Cap Index ETF (NSE)',
        'sector': 'Broad Benchmark Index',
        'ruler': 'Jupiter',
        'risk_fit': {'Low': 20, 'Medium': 15, 'High': 8},
        'buy_time': time(9, 35),
        'sell_time': time(14, 50),
        'us_session': False,
    },
    'SENSEX': {
        'where': 'Blue-Chip 30 Benchmark Index Fund (BSE)',
        'sector': 'Blue-Chip Index',
        'ruler': 'Sun',
        'risk_fit': {'Low': 18, 'Medium': 14, 'High': 8},
        'buy_time': time(9, 50),
        'sell_time': time(14, 40),
        'us_session': False,
    },
    'HDFCBANK.NS': {
        'where': 'Private Banking & Financial Services Equity (NSE)',
        'sector': 'Banking & Finance',
        'ruler': 'Jupiter',
        'risk_fit': {'Low': 14, 'Medium': 18, 'High': 14},
        'buy_time': time(10, 15),
        'sell_time': time(14, 30),
        'us_session': False,
    },
    'TCS.NS': {
        'where': 'Large-Cap IT & Digital Services Equity (NSE)',
        'sector': 'Information Technology',
        'ruler': 'Mercury',
        'risk_fit': {'Low': 12, 'Medium': 17, 'High': 15},
        'buy_time': time(10, 45),
        'sell_time': time(14, 45),
        'us_session': False,
    },
    'INFY.NS': {
        'where': 'Enterprise IT & Cloud Consulting Equity (NSE)',
        'sector': 'Information Technology',
        'ruler': 'Mercury',
        'risk_fit': {'Low': 10, 'Medium': 15, 'High': 17},
        'buy_time': time(11, 15),
        'sell_time': time(14, 55),
        'us_session': False,
    },
    'RELIANCE.NS': {
        'where': 'Large-Cap Energy, Retail & Telecom Equity (NSE)',
        'sector': 'Energy & Conglomerate',
        'ruler': 'Sun',
        'risk_fit': {'Low': 9, 'Medium': 16, 'High': 20},
        'buy_time': time(10, 5),
        'sell_time': time(15, 5),
        'us_session': False,
    },
    'AAPL': {
        'where': 'Global Mega-Cap Consumer Tech Equity (NASDAQ)',
        'sector': 'Global Technology',
        'ruler': 'Venus',
        'risk_fit': {'Low': 8, 'Medium': 13, 'High': 18},
        'buy_time': time(20, 15),   # 09:45 AM EST in IST
        'sell_time': time(23, 30),  # 01:00 PM EST in IST
        'us_session': True,
    },
}

HORIZON_SPECS = {
    'Daily / Intraday': {'days': 2, 'target_mult': 0.018, 'sl_mult': 0.011, 'label': 'Short-Term / 2-Day Swing'},
    'Weekly / Swing': {'days': 14, 'target_mult': 0.048, 'sl_mult': 0.025, 'label': 'Weekly / Swing (14 Days)'},
    'Monthly / Positional': {'days': 35, 'target_mult': 0.085, 'sl_mult': 0.042, 'label': 'Monthly / Positional (35 Days)'},
    'Quarterly / Long-Term': {'days': 90, 'target_mult': 0.165, 'sl_mult': 0.075, 'label': 'Quarterly / Long-Term (90 Days)'},
}


def _next_trading_day(base_date: date, offset_days: int = 0) -> date:
    """Advances from base_date by offset_days and ensures a Mon-Fri market trading day."""
    d = base_date + timedelta(days=offset_days)
    while d.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
        d += timedelta(days=1)
    return d


def _score_instrument(inst, meta, risk_tolerance, dasha_lords, positions_map, latest_ind):
    score = 55.0
    score += meta['risk_fit'].get(risk_tolerance, 12)

    ruler = meta['ruler']
    astro_notes = []
    if ruler in dasha_lords:
        score += 14.0
        astro_notes.append(f'Active Dasha lord ({ruler}) directly empowers {meta["sector"]}')
    else:
        astro_notes.append(f'Planetary Hora aligned with {ruler} for {meta["sector"]}')

    ruler_pos = positions_map.get(ruler)
    if ruler_pos:
        if ruler_pos.house_number in (1, 2, 5, 9, 10, 11) and not ruler_pos.retrograde:
            score += 7.0
            astro_notes.append(f'Natal {ruler} well-placed in House {ruler_pos.house_number} ({ruler_pos.zodiac_sign})')
        elif ruler_pos.retrograde:
            score -= 3.0
            astro_notes.append(f'Natal {ruler} retrograde in House {ruler_pos.house_number} — staggered entry advised')

    tech_notes = []
    if latest_ind:
        rsi = float(latest_ind.rsi_14 or 50)
        macd = float(latest_ind.macd or 0)
        macd_sig = float(latest_ind.macd_signal or 0)
        if latest_ind.trend_label == 'Bullish':
            score += 14.0
        elif latest_ind.trend_label == 'Neutral / Sideways':
            score += 8.0
        else:
            score += 3.0

        if 42 <= rsi <= 65:
            score += 8.0
        elif rsi < 42:
            score += 6.0  # oversold rebound potential
        if macd > macd_sig:
            score += 5.0

        tech_notes.append(
            f'Trend: {latest_ind.trend_label or "Neutral"} | RSI-14: {rsi:.1f} | MACD: {macd:.2f} vs Signal: {macd_sig:.2f}'
        )
    else:
        tech_notes.append('Baseline technical momentum window')

    return min(96.0, round(score, 2)), astro_notes, tech_notes


def generate_and_save_recommendations(
    investor,
    total_capital: float = 100000.0,
    horizon: str | None = None,
    focus_symbol: str | None = None,
    replace_planned: bool = True,
):
    """Computes personalized stock + exact buy/sell date & time recommendations and saves to DB."""
    survey = SurveyResponse.objects.filter(investor=investor).order_by('-survey_date', '-survey_id').first()
    chart = NatalChart.objects.filter(investor=investor).order_by('-calculated_at').first()
    today = date.today()
    current_dasha = (
        DashaPeriod.objects.filter(chart=chart, start_date__lte=today, end_date__gte=today).first()
        if chart else None
    )
    positions_map = (
        {p.planet_name: p for p in PlanetaryPosition.objects.filter(chart=chart)}
        if chart else {}
    )
    moon_pos = positions_map.get('Moon')
    moon_nak = get_nakshatra_details(float(moon_pos.longitude_degree))['nakshatra'] if moon_pos else 'Rohini'

    risk_tolerance = (survey.risk_tolerance if survey and survey.risk_tolerance else 'Medium')
    chosen_horizon = horizon or (survey.trading_frequency if survey and survey.trading_frequency else 'Weekly / Swing')
    hspec = HORIZON_SPECS.get(chosen_horizon, HORIZON_SPECS['Weekly / Swing'])

    dasha_lords = set()
    if current_dasha:
        dasha_lords.add(current_dasha.maha_dasha_lord)
        dasha_lords.add(current_dasha.antar_dasha_lord)

    instruments = list(Instrument.objects.filter(is_active=True))
    if focus_symbol:
        filtered = [i for i in instruments if i.symbol == focus_symbol]
        if filtered:
            instruments = filtered

    scored = []
    for inst in instruments:
        meta = INSTRUMENT_PROFILE.get(inst.symbol, {
            'where': f'{inst.asset_type} ({inst.exchange})',
            'sector': inst.asset_type,
            'ruler': 'Jupiter',
            'risk_fit': {'Low': 12, 'Medium': 14, 'High': 14},
            'buy_time': time(10, 0),
            'sell_time': time(14, 45),
            'us_session': False,
        })
        latest_price = MarketPrice.objects.filter(instrument=inst).order_by('-trade_date').first()
        latest_ind = TechnicalIndicator.objects.filter(instrument=inst).order_by('-trade_date').first()
        if not latest_price:
            continue
        conf, astro_notes, tech_notes = _score_instrument(
            inst, meta, risk_tolerance, dasha_lords, positions_map, latest_ind
        )
        scored.append((conf, inst, meta, latest_price, latest_ind, astro_notes, tech_notes))

    if not scored:
        return []

    scored.sort(key=lambda item: item[0], reverse=True)
    picks = scored[:1] if focus_symbol else scored[:4]

    allocations = [100.0] if len(picks) == 1 else ([50.0, 50.0] if len(picks) == 2 else ([40.0, 35.0, 25.0] if len(picks) == 3 else [35.0, 25.0, 25.0, 15.0]))

    if replace_planned:
        InvestmentRecommendation.objects.filter(investor=investor, status='planned').delete()

    now_ist = datetime.now(IST)
    # Start scheduling from next trading session (if today is weekday and before 14:30, today/tomorrow)
    base_start = today if (today.weekday() < 5 and now_ist.time() < time(14, 0)) else _next_trading_day(today, 1)

    created = []
    for idx, (conf, inst, meta, latest_price, latest_ind, astro_notes, tech_notes) in enumerate(picks):
        alloc_pct = allocations[idx]
        amount = round(float(total_capital) * (alloc_pct / 100.0), 2)

        buy_date = _next_trading_day(base_start, idx % 2)
        buy_dt = datetime.combine(buy_date, meta['buy_time'], tzinfo=IST)

        sell_offset = hspec['days'] + (idx * 2 if hspec['days'] >= 7 else idx)
        sell_date = _next_trading_day(buy_date, sell_offset)
        sell_dt = datetime.combine(sell_date, meta['sell_time'], tzinfo=IST)

        entry_px = float(latest_price.close_price)
        vol_factor = min(0.05, max(0.0, float(latest_ind.volatility_20 or 18) / 1000.0)) if latest_ind else 0.015
        exp_ret = round((hspec['target_mult'] + vol_factor * 0.5) * 100.0, 2)
        target_px = round(entry_px * (1.0 + exp_ret / 100.0), 2)
        stop_px = round(entry_px * (1.0 - hspec['sl_mult']), 2)

        action_type = 'ACCUMULATE' if risk_tolerance == 'Low' else ('SWING BUY' if hspec['days'] <= 14 else 'BUY')
        dasha_str = (
            f'{current_dasha.maha_dasha_lord}/{current_dasha.antar_dasha_lord} Dasha'
            if current_dasha else 'Sidereal Transit Cycle'
        )
        astro_reason = (
            f'{"; ".join(astro_notes)}. Moon Nakshatra: {moon_nak} ({dasha_str}). '
            f'Buy Muhurat: {buy_dt.strftime("%d %b %Y, %I:%M %p")} IST ({meta["ruler"]} Hora) → '
            f'Exit Window: {sell_dt.strftime("%d %b %Y, %I:%M %p")} IST.'
        )

        rec = InvestmentRecommendation.objects.create(
            investor=investor,
            instrument=inst,
            chart=chart,
            where_to_invest=meta['where'],
            stock_symbol=inst.symbol,
            stock_name=inst.instrument_name,
            action_type=action_type,
            allocation_pct=Decimal(f'{alloc_pct:.2f}'),
            invest_amount=Decimal(f'{amount:.2f}'),
            entry_price_ref=Decimal(f'{entry_px:.4f}'),
            target_price=Decimal(f'{target_px:.4f}'),
            stop_loss_price=Decimal(f'{stop_px:.4f}'),
            expected_return_pct=Decimal(f'{exp_ret:.2f}'),
            buy_datetime=buy_dt,
            sell_datetime=sell_dt,
            horizon_label=hspec['label'],
            timezone_label='Asia/Kolkata (IST)' + (' · US Market Session' if meta['us_session'] else ' · NSE/BSE Session'),
            confidence_score=Decimal(f'{conf:.2f}'),
            astro_timing_reason=astro_reason,
            technical_reason='; '.join(tech_notes),
            status='planned',
        )
        created.append(rec)
    return created


def ensure_investor_recommendations(investor):
    """Auto-generates and persists initial recommendations if the investor has none saved yet."""
    existing = list(InvestmentRecommendation.objects.filter(investor=investor).select_related('instrument'))
    if existing:
        return existing
    return generate_and_save_recommendations(investor, total_capital=100000.0)
