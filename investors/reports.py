"""Executive-grade PDF and CSV report generators for AstroFinance Investor & Admin Portals."""

import csv
import io
from datetime import date, timedelta

from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from investors.models import BirthDetail, Consent, InvestorPerformance, SurveyResponse
from research.models import (
    CommodityAstroForecast,
    DashaPeriod,
    InvestmentRecommendation,
    NatalChart,
    PlanetaryAspect,
    PlanetaryPosition,
    Prediction,
)

# Shared color palette
INDIGO_DARK = colors.HexColor('#1e1b4b')
INDIGO_MID = colors.HexColor('#312e81')
INDIGO_ACCENT = colors.HexColor('#4f46e5')
AMBER_GOLD = colors.HexColor('#d97706')
EMERALD = colors.HexColor('#059669')
SLATE_TEXT = colors.HexColor('#1e293b')
MUTED_TEXT = colors.HexColor('#64748b')
BORDER_LIGHT = colors.HexColor('#cbd5e1')
ROW_ALT = colors.HexColor('#f8fafc')


def get_pdf_styles():
    base = getSampleStyleSheet()
    return {
        'title': ParagraphStyle(
            'AFTitle', parent=base['Normal'], fontName='Helvetica-Bold',
            fontSize=15, leading=19, textColor=colors.white,
        ),
        'subtitle': ParagraphStyle(
            'AFSubtitle', parent=base['Normal'], fontName='Helvetica',
            fontSize=8.5, leading=12, textColor=colors.HexColor('#c7d2fe'),
        ),
        'meta': ParagraphStyle(
            'AFMeta', parent=base['Normal'], fontName='Helvetica',
            fontSize=8, leading=11, textColor=colors.HexColor('#e0e7ff'), alignment=2,
        ),
        'section': ParagraphStyle(
            'AFSection', parent=base['Normal'], fontName='Helvetica-Bold',
            fontSize=10.5, leading=14, textColor=INDIGO_DARK,
        ),
        'cell': ParagraphStyle(
            'AFCell', parent=base['Normal'], fontName='Helvetica',
            fontSize=8.2, leading=11, textColor=SLATE_TEXT,
        ),
        'cell_bold': ParagraphStyle(
            'AFCellBold', parent=base['Normal'], fontName='Helvetica-Bold',
            fontSize=8.2, leading=11, textColor=SLATE_TEXT,
        ),
        'kpi_label': ParagraphStyle(
            'AFKpiLabel', parent=base['Normal'], fontName='Helvetica-Bold',
            fontSize=7.2, leading=9, textColor=MUTED_TEXT,
        ),
        'kpi_val': ParagraphStyle(
            'AFKpiVal', parent=base['Normal'], fontName='Helvetica-Bold',
            fontSize=11, leading=14, textColor=INDIGO_DARK,
        ),
        'callout': ParagraphStyle(
            'AFCallout', parent=base['Normal'], fontName='Helvetica',
            fontSize=8.3, leading=12, textColor=SLATE_TEXT,
        ),
        'disclaimer': ParagraphStyle(
            'AFDisclaimer', parent=base['Normal'], fontName='Helvetica-Oblique',
            fontSize=7.5, leading=10.5, textColor=MUTED_TEXT,
        ),
    }


def draw_pdf_chrome(canvas, doc):
    """Draws consistent top accent bar and footer page number on every page."""
    canvas.saveState()
    w, h = A4
    canvas.setStrokeColor(INDIGO_ACCENT)
    canvas.setLineWidth(2)
    canvas.line(36, h - 24, w - 36, h - 24)
    canvas.setStrokeColor(BORDER_LIGHT)
    canvas.setLineWidth(0.5)
    canvas.line(36, 30, w - 36, 30)
    canvas.setFont('Helvetica', 7.5)
    canvas.setFillColor(MUTED_TEXT)
    canvas.drawString(36, 18, 'AstroFinance Research Portal  |  Sidereal Vedic Astrology & Financial Analytics')
    canvas.drawRightString(w - 36, 18, f'Page {doc.page}')
    canvas.restoreState()


def build_pdf_banner(title: str, subtitle: str, meta_right: str, styles=None) -> Table:
    st = styles or get_pdf_styles()
    left = [Paragraph(title, st['title']), Spacer(1, 3), Paragraph(subtitle, st['subtitle'])]
    right = [Paragraph(meta_right, st['meta'])]
    tbl = Table([[left, right]], colWidths=[345, 178])
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), INDIGO_DARK),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 13),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 13),
        ('LEFTPADDING', (0, 0), (-1, -1), 14),
        ('RIGHTPADDING', (0, 0), (-1, -1), 14),
        ('LINEBELOW', (0, 0), (-1, -1), 3, AMBER_GOLD),
    ]))
    return tbl


def build_pdf_section(title: str, styles=None) -> Table:
    st = styles or get_pdf_styles()
    tbl = Table([[Paragraph(title, st['section'])]], colWidths=[523])
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#eef2ff')),
        ('LINEBEFORE', (0, 0), (0, -1), 3.5, INDIGO_ACCENT),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
    ]))
    return tbl


def build_pdf_kpi_row(items, styles=None) -> Table:
    """items: list of (label, value, bg_hex, accent_hex) up to 4 cards."""
    st = styles or get_pdf_styles()
    cells = []
    style_cmds = [
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 9),
        ('RIGHTPADDING', (0, 0), (-1, -1), 9),
        ('BOX', (0, 0), (-1, -1), 0.5, BORDER_LIGHT),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER_LIGHT),
    ]
    col_w = 523 / max(1, len(items))
    for idx, (lbl, val, bg_hex, acc_hex) in enumerate(items):
        cells.append([Paragraph(lbl.upper(), st['kpi_label']), Spacer(1, 2), Paragraph(str(val), st['kpi_val'])])
        style_cmds.append(('BACKGROUND', (idx, 0), (idx, 0), colors.HexColor(bg_hex)))
        style_cmds.append(('LINEABOVE', (idx, 0), (idx, 0), 2.5, colors.HexColor(acc_hex)))
    tbl = Table([cells], colWidths=[col_w] * len(items))
    tbl.setStyle(TableStyle(style_cmds))
    return tbl


def build_pdf_callout(text: str, bg_hex='#fffbeb', border_hex='#d97706', styles=None) -> Table:
    st = styles or get_pdf_styles()
    tbl = Table([[Paragraph(text, st['callout'])]], colWidths=[523])
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(bg_hex)),
        ('LINEBEFORE', (0, 0), (0, -1), 3.5, colors.HexColor(border_hex)),
        ('BOX', (0, 0), (-1, -1), 0.4, BORDER_LIGHT),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
    ]))
    return tbl


def styled_pdf_table(data, col_widths=None, header_hex='#1e1b4b'):
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(header_hex)),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, 0), 8.2),
        ('FONTSIZE', (0, 1), (-1, -1), 8.0),
        ('TOPPADDING', (0, 0), (-1, 0), 7),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 7),
        ('TOPPADDING', (0, 1), (-1, -1), 5.5),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 5.5),
        ('LEFTPADDING', (0, 0), (-1, -1), 7),
        ('RIGHTPADDING', (0, 0), (-1, -1), 7),
        ('GRID', (0, 0), (-1, -1), 0.4, BORDER_LIGHT),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, ROW_ALT]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    return tbl


def _new_doc(buf, title: str):
    return SimpleDocTemplate(
        buf, pagesize=A4, title=title,
        leftMargin=36, rightMargin=36, topMargin=38, bottomMargin=42,
    )


def build_full_research_pdf(user) -> HttpResponse:
    investor = user.investor
    buf = io.BytesIO()
    doc = _new_doc(buf, f'AstroFinance Report - {investor.participant_code}')
    st = get_pdf_styles()

    latest_consent = Consent.objects.filter(investor=investor).first()
    birth = BirthDetail.objects.filter(investor=investor).first()
    chart = NatalChart.objects.filter(investor=investor).first()
    survey = SurveyResponse.objects.filter(investor=investor).first()
    perfs = list(InvestorPerformance.objects.filter(investor=investor)[:8])
    preds = list(Prediction.objects.filter(investor=investor).select_related('experiment')[:6])
    recs = list(InvestmentRecommendation.objects.filter(investor=investor)[:8])

    positions = list(PlanetaryPosition.objects.filter(chart=chart)) if chart else []
    pos_map = {p.planet_name: p for p in positions}
    moon = pos_map.get('Moon')
    asc = pos_map.get('Ascendant')

    story = [
        build_pdf_banner(
            'AstroFinance Personal Research Report',
            'Interlinking Vedic Astrology &amp; Behavioral Finance Analytics',
            f'Participant: <b>{investor.participant_code}</b><br/>Account: {user.username}<br/>Date: {date.today().strftime("%d %b %Y")}',
            st,
        ),
        Spacer(1, 10),
        build_pdf_kpi_row([
            ('Lagna (Ascendant)', asc.zodiac_sign if asc else 'Pending', '#eef2ff', '#4f46e5'),
            ('Moon Rashi', moon.zodiac_sign if moon else 'Pending', '#fffbeb', '#d97706'),
            ('Risk Tolerance', survey.risk_tolerance if survey and survey.risk_tolerance else 'Pending', '#ecfdf5', '#059669'),
            ('Stock Picks Saved', str(len(recs)), '#f0f9ff', '#0284c7'),
        ], st),
        Spacer(1, 12),
    ]

    story.append(build_pdf_section('1. Investor Profile & Research Consent', st))
    story.append(Spacer(1, 5))
    prof_rows = [
        ['Field', 'Value', 'Field', 'Value'],
        ['Participant Code', investor.participant_code, 'Account Username', user.username],
        ['Gender', investor.gender or '-', 'Education Level', investor.education_level or '-'],
        ['Income Group', investor.income_group or '-', 'Research Consent', 'Granted' if (latest_consent and latest_consent.consent_given) else 'Pending / Withdrawn'],
    ]
    story.append(styled_pdf_table(prof_rows, col_widths=[100, 161, 105, 157]))
    story.append(Spacer(1, 12))

    story.append(build_pdf_section('2. Birth Details & Vedic Sidereal Positions', st))
    story.append(Spacer(1, 5))
    if birth and chart:
        story.append(build_pdf_callout(
            f'<b>Birth Details:</b> {birth.birth_date.strftime("%d %b %Y")} at {birth.birth_time} ({birth.timezone}) &bull; '
            f'{birth.birth_place} ({float(birth.latitude):.4f}, {float(birth.longitude):.4f}) &bull; '
            f'<b>System:</b> {chart.astrology_system} ({chart.ayanamsa})',
            bg_hex='#f8fafc', border_hex='#4f46e5', styles=st,
        ))
        story.append(Spacer(1, 6))
        pos_rows = [['Body', 'Zodiac Sign', 'Degree in Sign', 'House', 'Motion']]
        for p in positions:
            pos_rows.append([
                p.planet_name,
                p.zodiac_sign,
                f'{float(p.degree_in_sign):.2f}°',
                f'House {p.house_number}',
                'Retrograde' if p.retrograde else 'Direct',
            ])
        story.append(styled_pdf_table(pos_rows, col_widths=[105, 120, 100, 95, 103]))
    else:
        story.append(build_pdf_callout('Birth chart has not been generated yet.', styles=st))
    story.append(Spacer(1, 12))

    story.append(build_pdf_section('3. Behavioral Finance & Investment Questionnaire', st))
    story.append(Spacer(1, 5))
    if survey:
        surv_rows = [
            ['Metric', 'Score / Value', 'Metric', 'Score / Value'],
            ['Risk Tolerance', survey.risk_tolerance or '-', 'Experience (Years)', str(survey.investment_experience_years or '-')],
            ['Financial Literacy', str(survey.financial_literacy_score or '-'), 'Astrology Belief', str(survey.astrology_belief_score or '-')],
            ['Overconfidence', str(survey.overconfidence_score or '-'), 'Loss Aversion', str(survey.loss_aversion_score or '-')],
            ['Herd Behavior', str(survey.herd_behavior_score or '-'), 'Trading Frequency', survey.trading_frequency or '-'],
        ]
        story.append(styled_pdf_table(surv_rows, col_widths=[115, 146, 115, 147]))
    else:
        story.append(build_pdf_callout('No questionnaire responses submitted yet.', styles=st))
    story.append(Spacer(1, 12))

    story.append(build_pdf_section('4. Investment Performance Ledger', st))
    story.append(Spacer(1, 5))
    if perfs:
        perf_rows = [['Period', 'ROI (%)', 'P&L (INR)', 'Sharpe', 'Win Rate (%)', 'Source']]
        for pf in perfs:
            perf_rows.append([
                f'{pf.period_start} to {pf.period_end}',
                f'{pf.roi_pct or "-"}%',
                f'Rs.{pf.profit_loss_amount or "-"}',
                f'{pf.sharpe_ratio or "-"}',
                f'{pf.win_rate_pct or "-"}%',
                pf.data_source_type,
            ])
        story.append(styled_pdf_table(perf_rows, col_widths=[145, 65, 90, 60, 75, 88]))
    else:
        story.append(build_pdf_callout('No investment performance records submitted yet.', styles=st))
    story.append(Spacer(1, 12))

    story.append(build_pdf_section('5. Where to Invest, Stock Picks & Exact Buy/Sell Timing', st))
    story.append(Spacer(1, 5))
    if recs:
        rec_rows = [['Where to Invest', 'Stock', 'Buy Date & Time (IST)', 'Sell Date & Time (IST)', 'Target / SL']]
        for r in recs:
            rec_rows.append([
                Paragraph(r.where_to_invest[:40], st['cell']),
                Paragraph(f'<b>{r.stock_symbol}</b>', st['cell_bold']),
                r.buy_datetime.strftime('%d %b %Y, %I:%M %p'),
                r.sell_datetime.strftime('%d %b %Y, %I:%M %p'),
                f'Rs.{float(r.target_price):.0f} / Rs.{float(r.stop_loss_price):.0f}',
            ])
        story.append(styled_pdf_table(rec_rows, col_widths=[132, 75, 112, 112, 92]))
    else:
        story.append(build_pdf_callout('No saved stock timing recommendations yet.', styles=st))
    story.append(Spacer(1, 12))

    if preds:
        story.append(build_pdf_section('6. Research Model Observations', st))
        story.append(Spacer(1, 5))
        pred_rows = [['Experiment Model', 'Target Variable', 'Predicted Outcome', 'Confidence']]
        for pr in preds:
            pred_rows.append([
                pr.experiment.model_name,
                pr.target_variable,
                f'{pr.predicted_class} ({pr.predicted_value})',
                f'{float(pr.probability)*100:.1f}%' if pr.probability else '-',
            ])
        story.append(styled_pdf_table(pred_rows, col_widths=[165, 120, 158, 80]))
        story.append(Spacer(1, 10))

    story.append(Paragraph(
        'Disclaimer: Outputs represent statistical, astro-financial, and machine learning research observations for educational evaluation, not guaranteed investment advice.',
        st['disclaimer'],
    ))
    doc.build(story, onFirstPage=draw_pdf_chrome, onLaterPages=draw_pdf_chrome)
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
    doc = _new_doc(buf, f'Janam Kundali - {investor.participant_code}')
    st = get_pdf_styles()
    birth = BirthDetail.objects.filter(investor=investor).first()
    chart = NatalChart.objects.filter(investor=investor).first()

    story = [
        build_pdf_banner(
            'Janam Kundali &amp; Vimshottari Dasha Report',
            'Vedic Sidereal (Lahiri Ayanamsha) Natal Chart, Navamsa D9 &amp; Planetary Houses',
            f'Participant: <b>{investor.participant_code}</b><br/>User: {user.username}<br/>Date: {date.today().strftime("%d %b %Y")}',
            st,
        ),
        Spacer(1, 10),
    ]
    if birth and chart:
        positions = list(PlanetaryPosition.objects.filter(chart=chart))
        pos_map = {p.planet_name: p for p in positions}
        asc = pos_map.get('Ascendant')
        sun = pos_map.get('Sun')
        moon = pos_map.get('Moon')
        moon_nak = get_nakshatra_details(float(moon.longitude_degree)) if moon else {'nakshatra': '-', 'pada': '-', 'lord': '-'}

        story.append(build_pdf_kpi_row([
            ('Lagna (Ascendant)', asc.zodiac_sign if asc else '-', '#eef2ff', '#4f46e5'),
            ('Janma Rashi (Moon)', moon.zodiac_sign if moon else '-', '#fffbeb', '#d97706'),
            ('Janma Nakshatra', f"{moon_nak['nakshatra']} (P{moon_nak['pada']})", '#ecfdf5', '#059669'),
            ('Surya Rashi (Sun)', sun.zodiac_sign if sun else '-', '#f0f9ff', '#0284c7'),
        ], st))
        story.append(Spacer(1, 12))

        story.append(build_pdf_section('1. Birth Information & Basic Astrology Details', st))
        story.append(Spacer(1, 5))
        basic_rows = [
            ['Attribute', 'Calculated Value', 'Attribute', 'Calculated Value'],
            ['Date of Birth', birth.birth_date.strftime('%d %b %Y'), 'Exact Birth Time', f'{birth.birth_time} ({birth.timezone})'],
            ['Birth Place', birth.birth_place, 'Coordinates', f'{float(birth.latitude):.4f}, {float(birth.longitude):.4f}'],
            ['Nakshatra Lord', moon_nak['lord'], 'Ayanamsha', f'{chart.ayanamsa} ({chart.zodiac_type})'],
        ]
        story.append(styled_pdf_table(basic_rows, col_widths=[105, 156, 105, 157]))
        story.append(Spacer(1, 12))

        story.append(build_pdf_section('2. Planetary Positions (D1 Lagna Kundali)', st))
        story.append(Spacer(1, 5))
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
        story.append(styled_pdf_table(pos_rows, col_widths=[85, 88, 68, 72, 132, 78]))
        story.append(Spacer(1, 12))

        d9 = compute_navamsa_d9(positions)
        story.append(build_pdf_section(f"3. Navamsa Chart (D9) — D9 Lagna: {d9['d9_asc_sign']}", st))
        story.append(Spacer(1, 5))
        d9_rows = [['Planet', 'D1 Rashi', 'D9 Navamsa Rashi', 'D9 House', 'D9 Lord', 'Vargottama']]
        for r in d9['rows']:
            d9_rows.append([
                r['planet_name'], r['d1_sign'], r['d9_sign'],
                f"H{r['d9_house']}", r['d9_lord'], 'Yes' if r['vargottama'] else '-',
            ])
        story.append(styled_pdf_table(d9_rows, col_widths=[85, 92, 112, 68, 88, 78]))
        story.append(Spacer(1, 12))

        asc_idx = ZODIAC_SIGNS.index(asc.zodiac_sign) if asc and asc.zodiac_sign in ZODIAC_SIGNS else 0
        houses = build_north_indian_houses(asc_idx, [(p.planet_name, p.house_number, p.retrograde) for p in positions])
        story.append(build_pdf_section('4. 12 Houses Details (Bhav, Rashi & Lord)', st))
        story.append(Spacer(1, 5))
        h_rows = [['House (Bhav)', 'Rashi', 'House Lord', 'Planets Placed']]
        for h in range(1, 13):
            hd = houses[h]
            h_rows.append([
                f"H{h} - {hd['signification'].split('(')[0].strip()}",
                f"{hd['sign_name']} ({hd['sign_num']})",
                hd['lord'],
                ', '.join(hd['occupants']) or '-',
            ])
        story.append(styled_pdf_table(h_rows, col_widths=[165, 118, 95, 145]))
        story.append(Spacer(1, 12))

        aspects = PlanetaryAspect.objects.filter(chart=chart)[:15]
        if aspects:
            story.append(build_pdf_section('5. Major Planetary Aspects', st))
            story.append(Spacer(1, 5))
            asp_rows = [['Planet 1', 'Aspect Type', 'Planet 2', 'Orb (°)']]
            for a in aspects:
                asp_rows.append([a.planet_1, a.aspect_type, a.planet_2, f'{float(a.orb_degree):.2f}°'])
            story.append(styled_pdf_table(asp_rows, col_widths=[130, 140, 130, 123]))
            story.append(Spacer(1, 12))

        dashas = DashaPeriod.objects.filter(chart=chart, end_date__gte=date.today())[:18]
        if dashas:
            story.append(build_pdf_section('6. Vimshottari Dasha Timeline (Current & Upcoming)', st))
            story.append(Spacer(1, 5))
            d_rows = [['Mahadasha Lord', 'Antardasha Lord', 'Start Date', 'End Date']]
            for d in dashas:
                d_rows.append([d.maha_dasha_lord, d.antar_dasha_lord, str(d.start_date), str(d.end_date)])
            story.append(styled_pdf_table(d_rows, col_widths=[132, 132, 130, 129]))
    else:
        story.append(build_pdf_callout('No birth chart generated yet. Please submit Birth Details first.', styles=st))

    doc.build(story, onFirstPage=draw_pdf_chrome, onLaterPages=draw_pdf_chrome)
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{investor.participant_code}_Janam_Kundali.pdf"'
    return resp


def build_mcx_forecast_pdf(user) -> HttpResponse:
    """Executive PDF for MCX Gold & Silver Kundali/Rashi Current + Future Prices & Profit Comparison."""
    from research.services.commodity_astro import generate_and_save_commodity_forecasts

    investor = user.investor
    gold_fc = CommodityAstroForecast.objects.filter(investor=investor, commodity='GOLD').first()
    silver_fc = CommodityAstroForecast.objects.filter(investor=investor, commodity='SILVER').first()
    if not (gold_fc and silver_fc):
        generate_and_save_commodity_forecasts(investor, refresh_live=False)
        gold_fc = CommodityAstroForecast.objects.filter(investor=investor, commodity='GOLD').first()
        silver_fc = CommodityAstroForecast.objects.filter(investor=investor, commodity='SILVER').first()

    buf = io.BytesIO()
    doc = _new_doc(buf, f'MCX Gold & Silver Astro Forecast - {investor.participant_code}')
    st = get_pdf_styles()
    today = date.today()

    story = [
        build_pdf_banner(
            'MCX Gold &amp; Silver Astro Price Forecast',
            'Kundali, Moon Rashi &amp; Nakshatra Bullion Projections + Buy/Sell Timing',
            f'Participant: <b>{investor.participant_code}</b><br/>Rashi: {gold_fc.rashi_name if gold_fc else "-"}<br/>Date: {today.strftime("%d %b %Y")}',
            st,
        ),
        Spacer(1, 10),
    ]

    if gold_fc and silver_fc:
        story.append(build_pdf_kpi_row([
            ('MCX Gold (10g)', f'Rs.{float(gold_fc.current_price):,.2f}', '#fffbeb', '#d97706'),
            ('Gold 1Y Target', f'Rs.{float(gold_fc.forecast_365d_price):,.0f} (+{gold_fc.expected_1y_return_pct}%)', '#ecfdf5', '#059669'),
            ('MCX Silver (1 kg)', f'Rs.{float(silver_fc.current_price):,.2f}', '#eef2ff', '#4f46e5'),
            ('Silver 1Y Target', f'Rs.{float(silver_fc.forecast_365d_price):,.0f} (+{silver_fc.expected_1y_return_pct}%)', '#f0f9ff', '#0284c7'),
        ], st))
        story.append(Spacer(1, 10))

        story.append(build_pdf_callout(
            f'<b>Birth Date Used:</b> {gold_fc.birth_date_used.strftime("%d %b %Y")} &bull; '
            f'<b>Lagna:</b> {gold_fc.lagna_sign} &bull; <b>Moon Rashi:</b> {gold_fc.rashi_name} &bull; '
            f'<b>Nakshatra:</b> {gold_fc.nakshatra_name} &bull; <b>Dasha:</b> {gold_fc.dasha_summary}',
            bg_hex='#f8fafc', border_hex='#4f46e5', styles=st,
        ))
        story.append(Spacer(1, 12))

        story.append(build_pdf_section('1. Current & Future MCX Bullion Price Projections', st))
        story.append(Spacer(1, 5))
        proj_rows = [
            [
                'Metal (Unit)',
                'Current Price',
                f'+7 Days\n({(today + timedelta(days=7)).strftime("%d %b")})',
                f'+1 Month\n({(today + timedelta(days=30)).strftime("%d %b")})',
                f'+3 Months\n({(today + timedelta(days=90)).strftime("%d %b")})',
                f'+6 Months\n({(today + timedelta(days=180)).strftime("%d %b")})',
                f'+1 Year\n({(today + timedelta(days=365)).strftime("%d %b %y")})',
            ],
            [
                'MCX Gold (10g)',
                f'Rs.{float(gold_fc.current_price):,.2f}',
                f'Rs.{float(gold_fc.forecast_7d_price):,.0f}',
                f'Rs.{float(gold_fc.forecast_30d_price):,.0f}',
                f'Rs.{float(gold_fc.forecast_90d_price):,.0f}',
                f'Rs.{float(gold_fc.forecast_180d_price):,.0f}',
                f'Rs.{float(gold_fc.forecast_365d_price):,.0f}',
            ],
            [
                'MCX Silver (1 kg)',
                f'Rs.{float(silver_fc.current_price):,.2f}',
                f'Rs.{float(silver_fc.forecast_7d_price):,.0f}',
                f'Rs.{float(silver_fc.forecast_30d_price):,.0f}',
                f'Rs.{float(silver_fc.forecast_90d_price):,.0f}',
                f'Rs.{float(silver_fc.forecast_180d_price):,.0f}',
                f'Rs.{float(silver_fc.forecast_365d_price):,.0f}',
            ],
        ]
        story.append(styled_pdf_table(proj_rows, col_widths=[95, 76, 68, 70, 70, 70, 74]))
        story.append(Spacer(1, 12))

        story.append(build_pdf_section('2. Profit Comparison (Rs. 1,00,000 Invested Today vs Sell Later)', st))
        story.append(Spacer(1, 5))
        budget = 100000.0
        horizons = [
            ('Sell Today', 'current_price'),
            ('+7 Days', 'forecast_7d_price'),
            ('+1 Month', 'forecast_30d_price'),
            ('+3 Months', 'forecast_90d_price'),
            ('+6 Months', 'forecast_180d_price'),
            ('+1 Year', 'forecast_365d_price'),
        ]
        cmp_rows = [['Holding Period', 'Gold Price', 'Gold Profit (ROI)', 'Silver Price', 'Silver Profit (ROI)']]
        g_cur = float(gold_fc.current_price)
        s_cur = float(silver_fc.current_price)
        for label, field in horizons:
            gp = float(getattr(gold_fc, field))
            sp = float(getattr(silver_fc, field))
            g_prof = budget * ((gp - g_cur) / g_cur) if g_cur else 0.0
            s_prof = budget * ((sp - s_cur) / s_cur) if s_cur else 0.0
            g_roi = ((gp - g_cur) / g_cur) * 100.0 if g_cur else 0.0
            s_roi = ((sp - s_cur) / s_cur) * 100.0 if s_cur else 0.0
            cmp_rows.append([
                label,
                f'Rs.{gp:,.0f}',
                f'+Rs.{g_prof:,.0f} ({g_roi:+.2f}%)',
                f'Rs.{sp:,.0f}',
                f'+Rs.{s_prof:,.0f} ({s_roi:+.2f}%)',
            ])
        story.append(styled_pdf_table(cmp_rows, col_widths=[88, 88, 128, 91, 128]))
        story.append(Spacer(1, 12))

        story.append(build_pdf_section('3. Auspicious Buy / Sell Windows & Astrological Rationale', st))
        story.append(Spacer(1, 5))
        win_rows = [
            ['Commodity', 'Auspicious Buy (IST)', 'Target Sell (IST)', '3M Target / SL', 'Astro Fit'],
            [
                'MCX Gold (10g)',
                gold_fc.auspicious_buy_datetime.strftime('%d %b %Y, %I:%M %p'),
                gold_fc.target_sell_datetime.strftime('%d %b %Y, %I:%M %p'),
                f'Rs.{float(gold_fc.target_price):,.0f} / Rs.{float(gold_fc.stop_loss_price):,.0f}',
                f'{gold_fc.astro_suitability_score}% ({gold_fc.trend_signal})',
            ],
            [
                'MCX Silver (1 kg)',
                silver_fc.auspicious_buy_datetime.strftime('%d %b %Y, %I:%M %p'),
                silver_fc.target_sell_datetime.strftime('%d %b %Y, %I:%M %p'),
                f'Rs.{float(silver_fc.target_price):,.0f} / Rs.{float(silver_fc.stop_loss_price):,.0f}',
                f'{silver_fc.astro_suitability_score}% ({silver_fc.trend_signal})',
            ],
        ]
        story.append(styled_pdf_table(win_rows, col_widths=[90, 112, 112, 114, 95]))
        story.append(Spacer(1, 8))
        story.append(build_pdf_callout(f'<b>Gold Rationale:</b> {gold_fc.astro_rationale}', bg_hex='#fffbeb', border_hex='#d97706', styles=st))
        story.append(Spacer(1, 6))
        story.append(build_pdf_callout(f'<b>Silver Rationale:</b> {silver_fc.astro_rationale}', bg_hex='#eef2ff', border_hex='#4f46e5', styles=st))
        story.append(Spacer(1, 10))

    story.append(Paragraph(
        'Disclaimer: MCX projections combine live/reference bullion prices with Vedic Sidereal astrology features for research & educational purposes.',
        st['disclaimer'],
    ))
    doc.build(story, onFirstPage=draw_pdf_chrome, onLaterPages=draw_pdf_chrome)
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{investor.participant_code}_MCX_Gold_Silver_Forecast.pdf"'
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
