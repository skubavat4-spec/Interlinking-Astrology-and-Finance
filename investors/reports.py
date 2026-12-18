"""PDF and CSV report generators for Investor Dashboard Section 09."""

import csv
import io
from datetime import date

from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from investors.models import BirthDetail, Consent, InvestorPerformance, SurveyResponse
from research.models import (
    DashaPeriod,
    InvestmentRecommendation,
    NatalChart,
    PlanetaryAspect,
    PlanetaryPosition,
    Prediction,
)


def _styled_table(data, col_widths=None):
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e1b4b')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 7),
            ('TOPPADDING', (0, 0), (-1, 0), 7),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ])
    )
    return tbl


def build_full_research_pdf(user) -> HttpResponse:
    investor = user.investor
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f'AstroFinance Report - {investor.participant_code}')
    styles = getSampleStyleSheet()
    story = [
        Paragraph('Interlinking Astrology and Finance — Personal Research Summary', styles['Title']),
        Paragraph(
            f'Participant Code: <b>{investor.participant_code}</b> | Account: {user.username} | Generated: {date.today()}',
            styles['Normal'],
        ),
        Spacer(1, 12),
    ]

    # Profile & Consent
    latest_consent = Consent.objects.filter(investor=investor).first()
    story.append(Paragraph('1. Investor Profile & Research Consent', styles['Heading2']))
    prof_rows = [
        ['Field', 'Value'],
        ['Participant Code', investor.participant_code],
        ['Gender / Education', f'{investor.gender or "-"} / {investor.education_level or "-"}'],
        ['Income Group', investor.income_group or '-'],
        ['Consent Status', 'Granted' if (latest_consent and latest_consent.consent_given) else 'Withdrawn / Pending'],
    ]
    story.append(_styled_table(prof_rows, col_widths=[160, 340]))
    story.append(Spacer(1, 12))

    # Birth Chart
    birth = BirthDetail.objects.filter(investor=investor).first()
    chart = NatalChart.objects.filter(investor=investor).first()
    story.append(Paragraph('2. Birth Details & Vedic Sidereal Positions', styles['Heading2']))
    if birth and chart:
        story.append(
            Paragraph(
                f'DOB: {birth.birth_date} | Time: {birth.birth_time} | Place: {birth.birth_place} '
                f'({birth.latitude}, {birth.longitude}) | System: {chart.astrology_system} ({chart.ayanamsa})',
                styles['Normal'],
            )
        )
        story.append(Spacer(1, 6))
        pos_rows = [['Body', 'Sign', 'Degree', 'House', 'Retrograde']]
        for p in PlanetaryPosition.objects.filter(chart=chart):
            pos_rows.append([
                p.planet_name,
                p.zodiac_sign,
                f'{float(p.degree_in_sign):.2f}°',
                str(p.house_number),
                'Yes' if p.retrograde else 'No',
            ])
        story.append(_styled_table(pos_rows, col_widths=[100, 110, 90, 80, 120]))
    else:
        story.append(Paragraph('Birth chart has not been generated yet.', styles['Normal']))
    story.append(Spacer(1, 12))

    # Behavioral Finance
    survey = SurveyResponse.objects.filter(investor=investor).first()
    story.append(Paragraph('3. Behavioral Finance & Investment Questionnaire', styles['Heading2']))
    if survey:
        surv_rows = [
            ['Metric', 'Value', 'Metric', 'Value'],
            ['Risk Tolerance', survey.risk_tolerance or '-', 'Experience (yrs)', str(survey.investment_experience_years or '-')],
            ['Financial Literacy', str(survey.financial_literacy_score or '-'), 'Astrology Belief', str(survey.astrology_belief_score or '-')],
            ['Overconfidence', str(survey.overconfidence_score or '-'), 'Loss Aversion', str(survey.loss_aversion_score or '-')],
            ['Herd Behavior', str(survey.herd_behavior_score or '-'), 'Trading Frequency', survey.trading_frequency or '-'],
        ]
        story.append(_styled_table(surv_rows, col_widths=[120, 130, 120, 130]))
    else:
        story.append(Paragraph('No questionnaire responses submitted yet.', styles['Normal']))
    story.append(Spacer(1, 12))

    # Performance
    perfs = InvestorPerformance.objects.filter(investor=investor)[:8]
    story.append(Paragraph('4. Investment Performance Ledger', styles['Heading2']))
    if perfs:
        perf_rows = [['Period', 'ROI (%)', 'P&L', 'Sharpe', 'Win Rate (%)', 'Source']]
        for pf in perfs:
            perf_rows.append([
                f'{pf.period_start} to {pf.period_end}',
                f'{pf.roi_pct or "-"}',
                f'{pf.profit_loss_amount or "-"}',
                f'{pf.sharpe_ratio or "-"}',
                f'{pf.win_rate_pct or "-"}',
                pf.data_source_type,
            ])
        story.append(_styled_table(perf_rows, col_widths=[140, 65, 80, 60, 75, 80]))
    else:
        story.append(Paragraph('No investment performance records submitted yet.', styles['Normal']))
    story.append(Spacer(1, 12))

    # Research Predictions
    preds = Prediction.objects.filter(investor=investor).select_related('experiment')[:6]
    story.append(Paragraph('5. Research Model Observations (Academic Study Only)', styles['Heading2']))
    if preds:
        pred_rows = [['Experiment', 'Target', 'Predicted Class / Value', 'Confidence']]
        for pr in preds:
            pred_rows.append([
                pr.experiment.model_name,
                pr.target_variable,
                f'{pr.predicted_class} ({pr.predicted_value})',
                f'{float(pr.probability)*100:.1f}%' if pr.probability else '-',
            ])
        story.append(_styled_table(pred_rows, col_widths=[155, 115, 150, 80]))
    else:
        story.append(Paragraph('Complete your profile, birth chart, survey, and performance to view personal model observations.', styles['Normal']))

    # Stock Recommendations & Buy/Sell Timing
    recs = InvestmentRecommendation.objects.filter(investor=investor)[:8]
    story.append(Spacer(1, 12))
    story.append(Paragraph('6. Where to Invest, Stock Picks & Exact Buy/Sell Timing', styles['Heading2']))
    if recs:
        rec_rows = [['Where to Invest', 'Stock', 'Buy Date & Time (IST)', 'Sell Date & Time (IST)', 'Target / SL']]
        for r in recs:
            rec_rows.append([
                r.where_to_invest[:28],
                r.stock_symbol,
                r.buy_datetime.strftime('%d %b %Y, %I:%M %p'),
                r.sell_datetime.strftime('%d %b %Y, %I:%M %p'),
                f'{float(r.target_price):.2f} / {float(r.stop_loss_price):.2f}',
            ])
        story.append(_styled_table(rec_rows, col_widths=[125, 75, 110, 110, 80]))
    else:
        story.append(Paragraph('No saved stock timing recommendations yet.', styles['Normal']))

    story.append(Spacer(1, 14))
    story.append(
        Paragraph(
            '<i>Disclaimer: Outputs represent statistical & machine learning research observations for academic evaluation, not guaranteed investment advice.</i>',
            styles['Normal'],
        )
    )

    doc.build(story)
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{investor.participant_code}_Research_Report.pdf"'
    return resp


def build_birth_chart_pdf(user) -> HttpResponse:
    from research.services.astrology_engine import (
        ZODIAC_SIGNS,
        build_north_indian_houses,
        compute_navamsa_d9,
        format_deg_min,
        get_nakshatra_details,
    )

    investor = user.investor
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f'Janam Kundali - {investor.participant_code}')
    styles = getSampleStyleSheet()
    birth = BirthDetail.objects.filter(investor=investor).first()
    chart = NatalChart.objects.filter(investor=investor).first()

    story = [
        Paragraph('Janam Kundali — Vedic Sidereal Birth Chart & Dasha Report', styles['Title']),
        Paragraph(f'Participant: <b>{investor.participant_code}</b> | Report Generated: {date.today()}', styles['Normal']),
        Spacer(1, 10),
    ]
    if birth and chart:
        positions = list(PlanetaryPosition.objects.filter(chart=chart))
        pos_map = {p.planet_name: p for p in positions}
        asc = pos_map.get('Ascendant')
        sun = pos_map.get('Sun')
        moon = pos_map.get('Moon')
        moon_nak = get_nakshatra_details(float(moon.longitude_degree)) if moon else {'nakshatra': '-', 'pada': '-', 'lord': '-'}

        story.append(Paragraph('Birth Information & Basic Astrology Details', styles['Heading2']))
        basic_rows = [
            ['Detail', 'Calculated Value', 'Detail', 'Calculated Value'],
            ['Date of Birth', str(birth.birth_date), 'Exact Birth Time', f'{birth.birth_time} ({birth.timezone})'],
            ['Birth Place', birth.birth_place, 'Coordinates', f'{float(birth.latitude):.4f}, {float(birth.longitude):.4f}'],
            ['Lagna (Ascendant)', asc.zodiac_sign if asc else '-', 'Janma Rashi (Moon)', moon.zodiac_sign if moon else '-'],
            ['Janma Nakshatra', moon_nak['nakshatra'], 'Nakshatra Pada / Lord', f"Pada {moon_nak['pada']} ({moon_nak['lord']})"],
            ['Surya Rashi (Sun)', sun.zodiac_sign if sun else '-', 'Ayanamsha', f'{chart.ayanamsa} ({chart.zodiac_type})'],
        ]
        story.append(_styled_table(basic_rows, col_widths=[105, 145, 110, 140]))
        story.append(Spacer(1, 12))

        story.append(Paragraph('Planetary Positions (D1 Lagna Kundali)', styles['Heading2']))
        pos_rows = [['Planet', 'Rashi', 'House', 'Degree', 'Nakshatra (Pada)', 'Motion']]
        for p in positions:
            nak = get_nakshatra_details(float(p.longitude_degree))
            pos_rows.append([
                p.planet_name,
                p.zodiac_sign,
                f'House {p.house_number}',
                format_deg_min(float(p.degree_in_sign)),
                f"{nak['nakshatra']} (P{nak['pada']})",
                'Retrograde' if p.retrograde else 'Direct',
            ])
        story.append(_styled_table(pos_rows, col_widths=[80, 85, 65, 70, 125, 75]))
        story.append(Spacer(1, 12))

        d9 = compute_navamsa_d9(positions)
        story.append(Paragraph(f"Navamsa Chart (D9) — D9 Lagna: {d9['d9_asc_sign']}", styles['Heading2']))
        d9_rows = [['Planet', 'D1 Rashi', 'D9 Navamsa Rashi', 'D9 House', 'D9 Lord', 'Vargottama']]
        for r in d9['rows']:
            d9_rows.append([
                r['planet_name'],
                r['d1_sign'],
                r['d9_sign'],
                f"H{r['d9_house']}",
                r['d9_lord'],
                'Yes' if r['vargottama'] else '-',
            ])
        story.append(_styled_table(d9_rows, col_widths=[80, 90, 105, 65, 85, 75]))
        story.append(Spacer(1, 12))

        asc_idx = ZODIAC_SIGNS.index(asc.zodiac_sign) if asc and asc.zodiac_sign in ZODIAC_SIGNS else 0
        houses = build_north_indian_houses(asc_idx, [(p.planet_name, p.house_number, p.retrograde) for p in positions])
        story.append(Paragraph('12 Houses Details (Bhav, Rashi & Lord)', styles['Heading2']))
        h_rows = [['House', 'Rashi', 'House Lord', 'Planets']]
        for h in range(1, 13):
            hd = houses[h]
            h_rows.append([
                f"H{h} - {hd['signification'].split('(')[0].strip()}",
                f"{hd['sign_name']} ({hd['sign_num']})",
                hd['lord'],
                ', '.join(hd['occupants']) or '-',
            ])
        story.append(_styled_table(h_rows, col_widths=[160, 115, 95, 130]))
        story.append(Spacer(1, 12))

        aspects = PlanetaryAspect.objects.filter(chart=chart)[:15]
        if aspects:
            story.append(Paragraph('Major Planetary Aspects', styles['Heading2']))
            asp_rows = [['Planet 1', 'Aspect', 'Planet 2', 'Orb (°)']]
            for a in aspects:
                asp_rows.append([a.planet_1, a.aspect_type, a.planet_2, f'{float(a.orb_degree):.2f}°'])
            story.append(_styled_table(asp_rows, col_widths=[125, 130, 125, 110]))
            story.append(Spacer(1, 12))

        dashas = DashaPeriod.objects.filter(chart=chart, end_date__gte=date.today())[:18]
        if dashas:
            story.append(Paragraph('Vimshottari Dasha Timeline (Current & Upcoming)', styles['Heading2']))
            d_rows = [['Mahadasha Lord', 'Antardasha Lord', 'Start Date', 'End Date']]
            for d in dashas:
                d_rows.append([d.maha_dasha_lord, d.antar_dasha_lord, str(d.start_date), str(d.end_date)])
            story.append(_styled_table(d_rows, col_widths=[125, 125, 120, 120]))
    else:
        story.append(Paragraph('No birth chart generated yet.', styles['Normal']))

    doc.build(story)
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{investor.participant_code}_Janam_Kundali.pdf"'
    return resp


def export_performance_csv(investor) -> HttpResponse:
    resp = HttpResponse(content_type='text/csv')
    resp['Content-Disposition'] = f'attachment; filename="{investor.participant_code}_performance.csv"'
    writer = csv.writer(resp)
    writer.writerow([
        'performance_id', 'period_start', 'period_end', 'roi_pct',
        'profit_loss_amount', 'sharpe_ratio', 'win_rate_pct',
        'avg_holding_period_days', 'portfolio_return_pct', 'data_source_type', 'verified_status',
    ])
    for row in InvestorPerformance.objects.filter(investor=investor):
        writer.writerow([
            row.performance_id, row.period_start, row.period_end, row.roi_pct,
            row.profit_loss_amount, row.sharpe_ratio, row.win_rate_pct,
            row.avg_holding_period_days, row.portfolio_return_pct, row.data_source_type, row.verified_status,
        ])
    return resp


def export_astrology_csv(investor) -> HttpResponse:
    resp = HttpResponse(content_type='text/csv')
    resp['Content-Disposition'] = f'attachment; filename="{investor.participant_code}_planetary_positions.csv"'
    writer = csv.writer(resp)
    writer.writerow([
        'chart_id', 'planet_name', 'longitude_degree', 'zodiac_sign',
        'degree_in_sign', 'house_number', 'retrograde', 'latitude_degree', 'speed',
    ])
    chart = NatalChart.objects.filter(investor=investor).first()
    if chart:
        for p in PlanetaryPosition.objects.filter(chart=chart):
            writer.writerow([
                chart.chart_id, p.planet_name, p.longitude_degree, p.zodiac_sign,
                p.degree_in_sign, p.house_number, p.retrograde, p.latitude_degree, p.speed,
            ])
    return resp


def export_survey_csv(investor) -> HttpResponse:
    resp = HttpResponse(content_type='text/csv')
    resp['Content-Disposition'] = f'attachment; filename="{investor.participant_code}_behavioral_surveys.csv"'
    writer = csv.writer(resp)
    writer.writerow([
        'survey_id', 'survey_date', 'age_at_survey', 'investment_experience_years',
        'risk_tolerance', 'trading_frequency', 'financial_literacy_score',
        'astrology_belief_score', 'overconfidence_score', 'loss_aversion_score',
        'herd_behavior_score', 'questionnaire_version',
    ])
    for s in SurveyResponse.objects.filter(investor=investor):
        writer.writerow([
            s.survey_id, s.survey_date, s.age_at_survey, s.investment_experience_years,
            s.risk_tolerance, s.trading_frequency, s.financial_literacy_score,
            s.astrology_belief_score, s.overconfidence_score, s.loss_aversion_score,
            s.herd_behavior_score, s.questionnaire_version,
        ])
    return resp
