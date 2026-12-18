"""
Seeds all 19 database tables with realistic domain data for
Interlinking Astrology and Finance.
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
import math
import random

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import AppUser
from investors.models import (
    BirthDetail,
    Consent,
    Investor,
    InvestorPerformance,
    SurveyResponse,
)
from research.models import (
    AstroEvent,
    DataSource,
    Instrument,
    MarketPrice,
)
from research.services.astrology_engine import CITY_PRESETS, generate_and_save_natal_chart
from research.services.ml_analytics import (
    compute_technical_indicators_for_instrument,
    run_ml_and_statistical_suite,
)


class Command(BaseCommand):
    help = 'Seeds all 19 tables with realistic astrology-finance research data.'

    def handle(self, *args, **options):
        if Investor.objects.exists():
            self.stdout.write(self.style.WARNING('Database already seeded. Ensuring ML suite is up to date...'))
            run_ml_and_statistical_suite()
            return

        rng = random.Random(2026)
        now = timezone.now()
        today = date.today()

        # 1. Data Sources (Table 7)
        ds_market = DataSource.objects.create(
            source_name='NSE / Yahoo Finance Historical Feed',
            source_type='Market OHLCV API',
            source_url='https://finance.yahoo.com/',
            access_date=today,
            license_terms='Academic & Research Fair Use',
            dataset_version='2026.Q4',
        )
        ds_astro = DataSource.objects.create(
            source_name='Vedic Sidereal Ephemeris (Lahiri)',
            source_type='Astronomical Ephemeris',
            source_url='https://www.astro.com/swisseph/',
            access_date=today,
            license_terms='Open Academic Research License',
            dataset_version='VSOP87-Lahiri-1.0',
        )
        DataSource.objects.create(
            source_name='Behavioral Finance & Astrology Survey Instrument',
            source_type='Primary Questionnaire',
            source_url='https://astrofinance.research.local/survey-v1',
            access_date=today,
            license_terms='Informed Participant Consent v1.0',
            dataset_version='BFAS-v1.0',
        )

        # 2. Instruments & Market Prices & Technical Indicators (Tables 6, 8, 9)
        instruments_spec = [
            ('NIFTY50', 'NSE', 'Nifty 50 Benchmark Index', 'Index', 'INR', 24250.0, 0.0095),
            ('SENSEX', 'BSE', 'S&P BSE Sensex Index', 'Index', 'INR', 79850.0, 0.0090),
            ('RELIANCE.NS', 'NSE', 'Reliance Industries Ltd.', 'Equity', 'INR', 1295.0, 0.0155),
            ('TCS.NS', 'NSE', 'Tata Consultancy Services Ltd.', 'Equity', 'INR', 4120.0, 0.0135),
            ('INFY.NS', 'NSE', 'Infosys Ltd.', 'Equity', 'INR', 1865.0, 0.0142),
            ('HDFCBANK.NS', 'NSE', 'HDFC Bank Ltd.', 'Equity', 'INR', 1745.0, 0.0125),
            ('AAPL', 'NASDAQ', 'Apple Inc.', 'Equity', 'USD', 228.0, 0.0145),
        ]
        instruments = []
        for sym, exch, name, atype, curr, base_px, vol_scale in instruments_spec:
            inst = Instrument.objects.create(
                symbol=sym,
                exchange=exch,
                instrument_name=name,
                asset_type=atype,
                currency=curr,
                is_active=True,
            )
            instruments.append((inst, base_px, vol_scale))

        # Generate 90 trading days of realistic OHLCV prices
        trading_days = []
        d_cursor = today - timedelta(days=135)
        while d_cursor <= today:
            if d_cursor.weekday() < 5:
                trading_days.append(d_cursor)
            d_cursor += timedelta(days=1)
        trading_days = trading_days[-90:]

        for inst, base_px, vol_scale in instruments:
            px = base_px * 0.91
            prices_bulk = []
            for idx, td in enumerate(trading_days):
                drift = 0.0011 + 0.0015 * math.sin(idx / 9.0)
                shock = rng.gauss(0, vol_scale)
                open_p = px
                close_p = max(10.0, open_p * (1.0 + drift + shock))
                high_p = max(open_p, close_p) * (1.0 + abs(rng.gauss(0.004, 0.003)))
                low_p = min(open_p, close_p) * (1.0 - abs(rng.gauss(0.004, 0.003)))
                vol = int(rng.randint(1800000, 9500000))
                prices_bulk.append(
                    MarketPrice(
                        instrument=inst,
                        source=ds_market,
                        trade_date=td,
                        open_price=Decimal(f'{open_p:.4f}'),
                        high_price=Decimal(f'{high_p:.4f}'),
                        low_price=Decimal(f'{low_p:.4f}'),
                        close_price=Decimal(f'{close_p:.4f}'),
                        adjusted_close=Decimal(f'{close_p:.4f}'),
                        volume=vol,
                    )
                )
                px = close_p
            MarketPrice.objects.bulk_create(prices_bulk)
            compute_technical_indicators_for_instrument(inst)

        # 3. Astrological Market Events (Table 14)
        astro_events_data = [
            (today - timedelta(days=75), 'Mercury Retrograde', 'Mercury', '', 'Virgo',
             'Mercury enters retrograde motion; studied for short-term bid-ask volatility.'),
            (today - timedelta(days=58), 'Full Moon (Purnima)', 'Moon', 'Sun', 'Pisces',
             'Lunar opposition cycle evaluated against behavioral overreaction in index returns.'),
            (today - timedelta(days=43), 'New Moon (Amavasya)', 'Moon', 'Sun', 'Aries',
             'Lunar conjunction window tracked for volume contraction and sentiment shifts.'),
            (today - timedelta(days=28), 'Jupiter-Saturn Square', 'Jupiter', 'Saturn', 'Taurus',
             'Outer-planet aspect studied for macro sector rotation and defensive positioning.'),
            (today - timedelta(days=14), 'Full Moon (Purnima)', 'Moon', 'Sun', 'Taurus',
             'High-illumination lunar phase paired with mid-quarter institutional rebalancing.'),
            (today - timedelta(days=5), 'Mars-Venus Trine', 'Mars', 'Venus', 'Leo',
             'Benefic harmonic aspect examined alongside momentum breakouts in equities.'),
        ]
        for ev_date, ev_type, p1, p2, sign, desc in astro_events_data:
            start_dt = timezone.make_aware(datetime.combine(ev_date, time(6, 0)))
            end_dt = timezone.make_aware(datetime.combine(ev_date, time(23, 59)))
            AstroEvent.objects.create(
                source=ds_astro,
                event_date=ev_date,
                event_type=ev_type,
                planet_1=p1,
                planet_2=p2,
                zodiac_sign=sign,
                start_datetime=start_dt,
                end_datetime=end_dt,
                description=desc,
            )

        # 4. Investors, Consents, Birth Details, Charts, Surveys, Performance, AppUsers
        city_names = list(CITY_PRESETS.keys())
        cohort_profiles = [
            # (username, email, code, gender, edu, inc, dob, tob, city, risk, freq, exp, lit, astro, overc, loss, herd, roi, sharpe, win)
            ('demo_investor', 'aarav.mehta@astrofinance.org', 'INV-2026-001', 'Male',
             'Master Degree', '₹15L - ₹35L / $50K-$100K', date(1994, 8, 17), time(10, 42),
             'Mumbai, India', 'Medium', 'Weekly / Swing', 6.5, 82.0, 68.5, 58.0, 61.5, 44.0,
             18.45, 1.48, 63.50),
            ('priya_sharma', 'priya.sharma@astrofinance.org', 'INV-2026-002', 'Female',
             'Professional Certification (CFA/CA/MBA)', '₹35L - ₹75L / $100K-$200K', date(1991, 3, 24), time(7, 15),
             'New Delhi, India', 'High', 'Daily / Intraday', 9.0, 91.0, 52.0, 71.0, 45.0, 39.0,
             24.10, 1.72, 66.80),
            ('rohan_patel', 'rohan.patel@astrofinance.org', 'INV-2026-003', 'Male',
             'Bachelor Degree', '₹5L - ₹15L / $15K-$50K', date(1997, 11, 5), time(14, 20),
             'Ahmedabad, India', 'High', 'Daily / Intraday', 3.5, 64.0, 79.0, 81.5, 52.0, 67.0,
             11.20, 0.89, 51.20),
            ('ananya_iyer', 'ananya.iyer@astrofinance.org', 'INV-2026-004', 'Female',
             'Master Degree', '₹15L - ₹35L / $50K-$100K', date(1989, 6, 12), time(5, 50),
             'Bengaluru, India', 'Low', 'Quarterly / Long-Term', 11.0, 88.5, 41.0, 42.0, 72.0, 34.0,
             15.80, 1.61, 68.00),
            ('vikram_nair', 'vikram.nair@astrofinance.org', 'INV-2026-005', 'Male',
             'Doctorate / PhD', 'Above ₹75L / $200K+', date(1984, 1, 19), time(18, 5),
             'Chennai, India', 'Medium', 'Monthly / Positional', 14.0, 94.0, 35.0, 49.0, 58.0, 29.0,
             21.35, 1.85, 70.40),
        ]

        # Generate 10 additional cohort investors programmatically
        genders = ['Male', 'Female', 'Non-Binary']
        edus = ['Bachelor Degree', 'Master Degree', 'Professional Certification (CFA/CA/MBA)', 'Doctorate / PhD']
        incomes = ['₹5L - ₹15L / $15K-$50K', '₹15L - ₹35L / $50K-$100K', '₹35L - ₹75L / $100K-$200K']
        risks = ['Low', 'Medium', 'High']
        freqs = ['Daily / Intraday', 'Weekly / Swing', 'Monthly / Positional', 'Quarterly / Long-Term']

        for i in range(6, 16):
            lit = round(rng.uniform(55.0, 95.0), 1)
            overc = round(rng.uniform(35.0, 85.0), 1)
            astro_b = round(rng.uniform(25.0, 88.0), 1)
            loss_av = round(rng.uniform(35.0, 80.0), 1)
            herd = round(rng.uniform(28.0, 78.0), 1)
            exp = round(rng.uniform(1.5, 15.0), 1)
            roi = round(4.0 + 0.16 * lit - 0.08 * herd + rng.gauss(0, 3.8), 2)
            sharpe = round(max(0.35, 0.4 + 0.014 * lit - 0.005 * overc + rng.gauss(0, 0.18)), 2)
            win = round(min(78.0, max(40.0, 48.0 + 0.22 * lit - 0.15 * overc + rng.gauss(0, 4.0))), 2)
            cohort_profiles.append((
                f'investor_{i:03d}',
                f'participant{i:03d}@astrofinance.org',
                f'INV-2026-{i:03d}',
                rng.choice(genders),
                rng.choice(edus),
                rng.choice(incomes),
                date(rng.randint(1980, 2000), rng.randint(1, 12), rng.randint(1, 28)),
                time(rng.randint(0, 23), rng.randint(0, 59)),
                city_names[i % len(city_names)],
                rng.choice(risks),
                rng.choice(freqs),
                exp, lit, astro_b, overc, loss_av, herd, roi, sharpe, win,
            ))

        for idx, prof in enumerate(cohort_profiles):
            (
                uname, email, pcode, gender, edu, inc, dob, tob, city,
                risk, freq, exp, lit, astro_b, overc, loss_av, herd, roi, sharpe, win
            ) = prof

            inv = Investor.objects.create(
                participant_code=pcode,
                gender=gender,
                education_level=edu,
                income_group=inc,
                status='active',
            )
            AppUser.objects.create_user(
                username=uname,
                email=email,
                password='AstroFin2026!' if uname == 'demo_investor' else f'CohortPass{idx+1}!',
                role='user',
                investor=inv,
            )
            Consent.objects.create(
                investor=inv,
                consent_version='v1.0',
                consent_given=True,
                consent_date=now - timedelta(days=30),
                data_use_scope='Anonymized academic research on astrology features, behavioral biases, and market returns.',
            )
            lat, lon, tz_name = CITY_PRESETS[city]
            bdetail = BirthDetail.objects.create(
                investor=inv,
                birth_date=dob,
                birth_time=tob,
                birth_place=city,
                latitude=Decimal(f'{lat:.7f}'),
                longitude=Decimal(f'{lon:.7f}'),
                timezone=tz_name,
                birth_time_accuracy='Exact (Hospital Record)',
            )
            generate_and_save_natal_chart(inv, bdetail)

            age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
            SurveyResponse.objects.create(
                investor=inv,
                survey_date=today - timedelta(days=10),
                age_at_survey=age,
                investment_experience_years=Decimal(f'{exp:.2f}'),
                risk_tolerance=risk,
                trading_frequency=freq,
                financial_literacy_score=Decimal(f'{lit:.2f}'),
                astrology_belief_score=Decimal(f'{astro_b:.2f}'),
                overconfidence_score=Decimal(f'{overc:.2f}'),
                loss_aversion_score=Decimal(f'{loss_av:.2f}'),
                herd_behavior_score=Decimal(f'{herd:.2f}'),
                questionnaire_version='BFAS-v1.0',
            )

            # Create 6 quarterly performance records for rich time-series charts on demo_investor, 2 for cohort
            num_quarters = 6 if idx == 0 else 2
            for q in range(num_quarters):
                p_end = today - timedelta(days=q * 90)
                p_start = p_end - timedelta(days=89)
                q_roi = roi + rng.gauss(0, 2.6) if q > 0 else roi
                q_pnl = round(q_roi * 12500.0, 2)
                InvestorPerformance.objects.create(
                    investor=inv,
                    period_start=p_start,
                    period_end=p_end,
                    roi_pct=Decimal(f'{q_roi:.4f}'),
                    profit_loss_amount=Decimal(f'{q_pnl:.2f}'),
                    sharpe_ratio=Decimal(f'{max(0.2, sharpe + (rng.gauss(0, 0.12) if q > 0 else 0)):.4f}'),
                    win_rate_pct=Decimal(f'{min(88.0, max(35.0, win + (rng.gauss(0, 3.0) if q > 0 else 0))):.4f}'),
                    avg_holding_period_days=Decimal(f'{rng.uniform(8.0, 65.0):.2f}'),
                    portfolio_return_pct=Decimal(f'{q_roi * 0.96:.4f}'),
                    data_source_type='broker_statement' if q % 2 == 0 else 'self_reported',
                    verified_status=(q % 2 == 0),
                )

        # 5. Admin / Researcher account
        AppUser.objects.create_superuser(
            username='research_admin',
            email='admin@astrofinance.org',
            password='AdminResearch2026!',
        )

        # 6. Run ML Experiments & Statistical Tests (Tables 15, 16, 17, 18)
        run_ml_and_statistical_suite()

        self.stdout.write(self.style.SUCCESS('Successfully seeded all 19 database tables!'))
