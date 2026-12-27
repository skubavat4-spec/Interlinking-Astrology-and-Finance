from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape

from accounts.models import AppUser
from investors.models import BirthDetail, Investor, InvestorPerformance, SurveyResponse
from research.models import (
    CommodityAstroForecast,
    CryptoAstroForecast,
    DataSource,
    Instrument,
    InvestmentRecommendation,
    MarketPrice,
    NatalChart,
    Prediction,
)
from research.services.ml_analytics import compute_technical_indicators_for_instrument


class EndToEndInvestorPersistenceTests(TestCase):
    def setUp(self):
        self.source = DataSource.objects.create(
            source_name='NSE Feed',
            source_type='Market OHLCV API',
            dataset_version='2026.Q4',
        )
        today = date.today()
        for symbol, name, base_px in [
            ('NIFTY50', 'Nifty 50 Benchmark Index', 24250.0),
            ('RELIANCE.NS', 'Reliance Industries Ltd.', 1295.0),
            ('TCS.NS', 'Tata Consultancy Services Ltd.', 4120.0),
            ('HDFCBANK.NS', 'HDFC Bank Ltd.', 1745.0),
        ]:
            inst = Instrument.objects.create(
                symbol=symbol,
                exchange='NSE',
                instrument_name=name,
                asset_type='Equity' if '.NS' in symbol else 'Index',
                currency='INR',
                is_active=True,
            )
            for d_off in range(25, -1, -1):
                px = Decimal(f'{base_px + (25 - d_off) * 2.5:.4f}')
                MarketPrice.objects.create(
                    instrument=inst,
                    source=self.source,
                    trade_date=today - timedelta(days=d_off),
                    open_price=px,
                    high_price=px + Decimal('10'),
                    low_price=px - Decimal('10'),
                    close_price=px,
                    adjusted_close=px,
                    volume=100000,
                )
            compute_technical_indicators_for_instrument(inst)

    def test_register_fill_all_details_logout_and_relogin_shows_saved_data(self):
        # 1. Register as real user (no dummy users needed)
        reg_resp = self.client.post(
            reverse('register'),
            {
                'username': 'sagar_joshi',
                'email': 'sagar@example.com',
                'password': 'AstroFinance#2026',
                'confirm_password': 'AstroFinance#2026',
                'consent_given': 'on',
            },
        )
        self.assertRedirects(reg_resp, reverse('login'))
        user = AppUser.objects.get(username='sagar_joshi')
        investor = user.investor
        self.assertEqual(investor.participant_code, 'INV-2026-001')

        # 2. First login
        login_resp = self.client.post(
            reverse('login'),
            {'username': 'sagar_joshi', 'password': 'AstroFinance#2026'},
        )
        self.assertRedirects(login_resp, reverse('investor_home'))

        # 3. Fill Profile, Birth Details + Chart, Investment Q, Behavioral Q, Performance
        self.client.post(
            reverse('investor_profile'),
            {
                'username': 'sagar_joshi',
                'email': 'sagar@example.com',
                'gender': 'Male',
                'education_level': 'Master Degree',
                'income_group': '₹15L - ₹35L / $50K-$100K',
            },
        )
        self.client.post(
            reverse('birth_details'),
            {
                'birth_date': '1995-08-15',
                'birth_time': '09:30',
                'birth_place': 'Mumbai',
                'latitude': '19.0760000',
                'longitude': '72.8777000',
                'timezone': 'Asia/Kolkata',
                'birth_time_accuracy': 'Exact (Hospital Record)',
                'action': 'generate',
            },
        )
        self.assertTrue(BirthDetail.objects.filter(investor=investor).exists())
        self.assertTrue(NatalChart.objects.filter(investor=investor).exists())

        self.client.post(
            reverse('investment_questionnaire'),
            {
                'age_at_survey': 31,
                'investment_experience_years': '5.0',
                'trading_frequency': 'Weekly / Swing',
                'risk_tolerance': 'Medium',
            },
        )
        self.client.post(
            reverse('behavioral_finance'),
            {
                'overconfidence_q1': 3,
                'overconfidence_q2': 4,
                'loss_aversion_q1': 3,
                'loss_aversion_q2': 2,
                'herd_behavior_q1': 2,
                'herd_behavior_q2': 2,
                'financial_literacy_score': '82.00',
                'astrology_belief_score': '70.00',
            },
        )
        self.client.post(
            reverse('investment_performance'),
            {
                'period_start': '2026-07-01',
                'period_end': '2026-09-30',
                'roi_pct': '15.25',
                'profit_loss_amount': '45000',
                'sharpe_ratio': '1.45',
                'win_rate_pct': '64.00',
                'avg_holding_period_days': '18.0',
                'portfolio_return_pct': '14.10',
                'data_source_type': 'self_reported',
            },
        )
        self.assertTrue(SurveyResponse.objects.filter(investor=investor).exists())
        self.assertTrue(InvestorPerformance.objects.filter(investor=investor).exists())
        self.assertTrue(Prediction.objects.filter(investor=investor).exists())

        # 4. Generate custom stock recommendations & save one as 'invested'
        self.client.post(
            reverse('stock_recommendations'),
            {
                'action': 'generate',
                'total_capital': '200000',
                'horizon': 'Monthly / Positional',
                'focus_symbol': '',
            },
        )
        recs = list(InvestmentRecommendation.objects.filter(investor=investor))
        self.assertEqual(len(recs), 4)
        first_rec = recs[0]
        self.assertTrue(first_rec.where_to_invest)
        self.assertTrue(first_rec.stock_symbol)
        self.assertGreater(first_rec.sell_datetime, first_rec.buy_datetime)

        self.client.post(
            reverse('stock_recommendations'),
            {
                'action': 'update_status',
                'rec_id': first_rec.recommendation_id,
                'status': 'invested',
                'notes': 'Entered during morning Muhurat',
            },
        )

        # 5. Logout and log in a SECOND time -> verify ALL data persists and renders
        self.client.get(reverse('logout'))
        relogin = self.client.post(
            reverse('login'),
            {'username': 'sagar@example.com', 'password': 'AstroFinance#2026'},
        )
        self.assertRedirects(relogin, reverse('investor_home'))

        home_resp = self.client.get(reverse('investor_home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, first_rec.stock_symbol)
        self.assertContains(home_resp, escape(first_rec.where_to_invest))

        stock_resp = self.client.get(reverse('stock_recommendations'))
        self.assertEqual(stock_resp.status_code, 200)
        self.assertContains(stock_resp, 'Entered during morning Muhurat')
        self.assertContains(stock_resp, 'Invested')

        profile_resp = self.client.get(reverse('investor_profile'))
        self.assertContains(profile_resp, 'Master Degree')
        self.assertContains(profile_resp, reverse('logout'))

        # Verify single-URL root '/' serves active dashboard without redirecting away
        root_dash = self.client.get(reverse('root'))
        self.assertEqual(root_dash.status_code, 200)
        self.assertContains(root_dash, 'Master Degree')

        birth_resp = self.client.get(reverse('birth_details'))
        self.assertContains(birth_resp, 'Mumbai')

        res_resp = self.client.get(reverse('my_research_results'))
        self.assertEqual(res_resp.status_code, 200)
        self.assertContains(res_resp, first_rec.stock_symbol)

        pdf_resp = self.client.get(reverse('download_full_pdf'))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')

        # MCX Gold & Silver Forecast based on Birth Date, Kundali & Rashi
        mcx_get = self.client.get(reverse('mcx_gold_silver'))
        self.assertEqual(mcx_get.status_code, 200)
        self.assertContains(mcx_get, 'MCX Gold (10 Grams)')
        self.assertContains(mcx_get, 'MCX Silver (1 Kilogram)')

        mcx_post = self.client.post(
            reverse('mcx_gold_silver'),
            {
                'action': 'forecast',
                'birth_date': '1995-08-15',
                'birth_time': '09:30',
                'rashi_name': 'Leo',
                'refresh_live': '0',
            },
        )
        self.assertRedirects(mcx_post, reverse('mcx_gold_silver'))
        self.assertTrue(CommodityAstroForecast.objects.filter(investor=investor, commodity='GOLD').exists())
        self.assertTrue(CommodityAstroForecast.objects.filter(investor=investor, commodity='SILVER').exists())

        # Cryptocurrency Forecast & Profit Comparison
        cry_get = self.client.get(reverse('crypto_forecast'))
        self.assertEqual(cry_get.status_code, 200)
        self.assertContains(cry_get, 'Bitcoin (BTC)')
        self.assertContains(cry_get, 'cryptoProfitCompareChart')
        self.assertTrue(CryptoAstroForecast.objects.filter(investor=investor, coin_symbol='BTC-INR').exists())

        # Logout via root '/' keeps URL at '/' and renders Login directly
        self.client.get(reverse('logout'))
        root_after_logout = self.client.get(reverse('root'))
        self.assertEqual(root_after_logout.status_code, 200)
        self.assertContains(root_after_logout, 'Sign In &amp; Open Dashboard')
