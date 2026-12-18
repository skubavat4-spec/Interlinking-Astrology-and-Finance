"""
Vedic Sidereal Astrology Calculation Engine.

Uses Swiss Ephemeris (pyswisseph) when compiled C extension is present,
with a high-precision pure-Python Meeus / VSOP87-derived astronomical engine
as the zero-dependency fallback (Python 3.14 / Vercel serverless compatible).
"""

import math
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

try:
    import swisseph as swe  # type: ignore
    HAS_SWISSEPH = True
except ImportError:
    swe = None
    HAS_SWISSEPH = False

from research.models import DashaPeriod, NatalChart, PlanetaryAspect, PlanetaryPosition

ZODIAC_SIGNS = [
    'Aries', 'Taurus', 'Gemini', 'Cancer', 'Leo', 'Virgo',
    'Libra', 'Scorpio', 'Sagittarius', 'Capricorn', 'Aquarius', 'Pisces',
]

NAKSHATRAS = [
    ('Ashwini', 'Ketu'), ('Bharani', 'Venus'), ('Krittika', 'Sun'),
    ('Rohini', 'Moon'), ('Mrigashira', 'Mars'), ('Ardra', 'Rahu'),
    ('Punarvasu', 'Jupiter'), ('Pushya', 'Saturn'), ('Ashlesha', 'Mercury'),
    ('Magha', 'Ketu'), ('Purva Phalguni', 'Venus'), ('Uttara Phalguni', 'Sun'),
    ('Hasta', 'Moon'), ('Chitra', 'Mars'), ('Swati', 'Rahu'),
    ('Vishakha', 'Jupiter'), ('Anuradha', 'Saturn'), ('Jyeshtha', 'Mercury'),
    ('Mula', 'Ketu'), ('Purva Ashadha', 'Venus'), ('Uttara Ashadha', 'Sun'),
    ('Shravana', 'Moon'), ('Dhanishta', 'Mars'), ('Shatabhisha', 'Rahu'),
    ('Purva Bhadrapada', 'Jupiter'), ('Uttara Bhadrapada', 'Saturn'), ('Revati', 'Mercury'),
]

VIMSHOTTARI_ORDER = [
    ('Ketu', 7.0),
    ('Venus', 20.0),
    ('Sun', 6.0),
    ('Moon', 10.0),
    ('Mars', 7.0),
    ('Rahu', 18.0),
    ('Jupiter', 16.0),
    ('Saturn', 19.0),
    ('Mercury', 17.0),
]
VIMSHOTTARI_YEARS = dict(VIMSHOTTARI_ORDER)

CITY_PRESETS = {
    'Mumbai, India': (19.0760000, 72.8777000, 'Asia/Kolkata'),
    'New Delhi, India': (28.6139000, 77.2090000, 'Asia/Kolkata'),
    'Bengaluru, India': (12.9716000, 77.5946000, 'Asia/Kolkata'),
    'Ahmedabad, India': (23.0225000, 72.5714000, 'Asia/Kolkata'),
    'Pune, India': (18.5204000, 73.8567000, 'Asia/Kolkata'),
    'Chennai, India': (13.0827000, 80.2707000, 'Asia/Kolkata'),
    'Kolkata, India': (22.5726000, 88.3639000, 'Asia/Kolkata'),
    'Hyderabad, India': (17.3850000, 78.4867000, 'Asia/Kolkata'),
    'Jaipur, India': (26.9124000, 75.7873000, 'Asia/Kolkata'),
    'Surat, India': (21.1702000, 72.8311000, 'Asia/Kolkata'),
    'New York, USA': (40.7128000, -74.0060000, 'America/New_York'),
    'London, UK': (51.5072000, -0.1276000, 'Europe/London'),
    'Singapore': (1.3521000, 103.8198000, 'Asia/Singapore'),
    'Dubai, UAE': (25.2048000, 55.2708000, 'Asia/Dubai'),
}


def _norm360(deg: float) -> float:
    return deg % 360.0


def _julian_day(utc_dt: datetime) -> float:
    year = utc_dt.year
    month = utc_dt.month
    day = utc_dt.day + (
        utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0
    ) / 24.0
    if month <= 2:
        year -= 1
        month += 12
    a = int(year / 100)
    b = 2 - a + int(a / 4)
    return int(365.25 * (year + 4716)) + int(30.6001 * (month + 1)) + day + b - 1524.5


def _lahiri_ayanamsa(jd: float) -> float:
    """Chitrapaksha / Lahiri ayanamsa in degrees for Julian Day jd."""
    t = (jd - 2451545.0) / 36525.0
    # J2000 Lahiri ayanamsa ~23.853055 deg + precession ~50.29"/yr
    return 23.853055 + (5029.0966 * t + 1.11113 * t * t) / 3600.0


def _solve_kepler(m_rad: float, e: float) -> float:
    ea = m_rad + e * math.sin(m_rad) * (1.0 + e * math.cos(m_rad))
    for _ in range(8):
        delta = (ea - e * math.sin(ea) - m_rad) / (1.0 - e * math.cos(ea))
        ea -= delta
        if abs(delta) < 1e-10:
            break
    return ea


def _heliocentric_pos(elements: dict, d: float):
    """Computes heliocentric ecliptic (x, y, z, lon_rad, r) from J2000 orbital elements."""
    n = math.radians(_norm360(elements['N0'] + elements['Nd'] * d))
    i = math.radians(elements['i0'] + elements['id'] * d)
    w = math.radians(_norm360(elements['w0'] + elements['wd'] * d))
    a = elements['a']
    e = elements['e0'] + elements['ed'] * d
    m = math.radians(_norm360(elements['M0'] + elements['Md'] * d))

    ea = _solve_kepler(m, e)
    xv = a * (math.cos(ea) - e)
    yv = a * (math.sqrt(1.0 - e * e) * math.sin(ea))
    v = math.atan2(yv, xv)
    r = math.hypot(xv, yv)

    xh = r * (math.cos(n) * math.cos(v + w) - math.sin(n) * math.sin(v + w) * math.cos(i))
    yh = r * (math.sin(n) * math.cos(v + w) + math.cos(n) * math.sin(v + w) * math.cos(i))
    zh = r * (math.sin(v + w) * math.sin(i))
    return xh, yh, zh


ORBITAL_ELEMENTS = {
    'Sun': {
        'N0': 0.0, 'Nd': 0.0, 'i0': 0.0, 'id': 0.0,
        'w0': 282.9404, 'wd': 4.70935e-5, 'a': 1.000000,
        'e0': 0.016709, 'ed': -1.151e-9, 'M0': 356.0470, 'Md': 0.9856002585,
    },
    'Mercury': {
        'N0': 48.3313, 'Nd': 3.24587e-5, 'i0': 7.0047, 'id': 5.00e-8,
        'w0': 29.1241, 'wd': 1.01444e-5, 'a': 0.387098,
        'e0': 0.205635, 'ed': 5.59e-10, 'M0': 168.6562, 'Md': 4.0923344368,
    },
    'Venus': {
        'N0': 76.6799, 'Nd': 2.46590e-5, 'i0': 3.3946, 'id': 2.75e-8,
        'w0': 54.8910, 'wd': 1.38374e-5, 'a': 0.723330,
        'e0': 0.006773, 'ed': -1.302e-9, 'M0': 48.0052, 'Md': 1.6021302244,
    },
    'Mars': {
        'N0': 49.5574, 'Nd': 2.11081e-5, 'i0': 1.8497, 'id': -1.78e-8,
        'w0': 286.5016, 'wd': 2.92961e-5, 'a': 1.523688,
        'e0': 0.093405, 'ed': 2.516e-9, 'M0': 18.6021, 'Md': 0.5240207766,
    },
    'Jupiter': {
        'N0': 100.4542, 'Nd': 2.76854e-5, 'i0': 1.3030, 'id': -1.557e-7,
        'w0': 273.8777, 'wd': 1.64505e-5, 'a': 5.20256,
        'e0': 0.048498, 'ed': 4.469e-9, 'M0': 19.8950, 'Md': 0.0830853001,
    },
    'Saturn': {
        'N0': 113.6634, 'Nd': 2.38980e-5, 'i0': 2.4886, 'id': -1.081e-7,
        'w0': 339.3939, 'wd': 2.97661e-5, 'a': 9.55475,
        'e0': 0.055546, 'ed': -9.499e-9, 'M0': 316.9670, 'Md': 0.0334442282,
    },
}


def _tropical_planet_ecliptic(planet: str, jd: float):
    """Returns tropical (longitude_deg, latitude_deg) for Sun, Moon, planets, Rahu, Ketu."""
    d = jd - 2451543.5  # days since 2000-01-00.0 UT (Paul Schlyter epoch)

    if planet == 'Rahu':
        # Mean Lunar Ascending Node (retrograde ~19.34 deg/yr)
        t = (jd - 2451545.0) / 36525.0
        omega = _norm360(125.04452 - 1934.136261 * t + 0.0020708 * t * t)
        return omega, 0.0
    if planet == 'Ketu':
        rahu_lon, _ = _tropical_planet_ecliptic('Rahu', jd)
        return _norm360(rahu_lon + 180.0), 0.0

    # Geocentric Sun (Schlyter orbital elements give Sun's apparent geocentric vector directly)
    sun_el = ORBITAL_ELEMENTS['Sun']
    xs, ys, _ = _heliocentric_pos(sun_el, d)
    if planet == 'Sun':
        lon = _norm360(math.degrees(math.atan2(ys, xs)))
        return lon, 0.0

    if planet == 'Moon':
        n = math.radians(_norm360(125.1228 - 0.0529538083 * d))
        i = math.radians(5.1454)
        w = math.radians(_norm360(318.0634 + 0.1643573223 * d))
        a = 60.2666
        e = 0.054900
        m = math.radians(_norm360(115.3654 + 13.0649929509 * d))
        ea = _solve_kepler(m, e)
        xv = a * (math.cos(ea) - e)
        yv = a * (math.sqrt(1.0 - e * e) * math.sin(ea))
        v = math.atan2(yv, xv)
        r = math.hypot(xv, yv)
        xh = r * (math.cos(n) * math.cos(v + w) - math.sin(n) * math.sin(v + w) * math.cos(i))
        yh = r * (math.sin(n) * math.cos(v + w) + math.cos(n) * math.sin(v + w) * math.cos(i))
        zh = r * (math.sin(v + w) * math.sin(i))
        lon = math.degrees(math.atan2(yh, xh))
        lat = math.degrees(math.atan2(zh, math.hypot(xh, yh)))
        # Main lunar perturbations (Evection, Variation, Annual Equation)
        ms = math.radians(_norm360(sun_el['M0'] + sun_el['Md'] * d))
        ls = math.radians(_norm360(sun_el['w0'] + sun_el['wd'] * d)) + ms
        lm = n + w + m
        d_elong = lm - ls
        f_arg = lm - n
        lon += (
            -1.274 * math.sin(m - 2 * d_elong)
            + 0.658 * math.sin(2 * d_elong)
            - 0.186 * math.sin(ms)
            - 0.059 * math.sin(2 * m - 2 * d_elong)
            - 0.057 * math.sin(m - 2 * d_elong + ms)
            + 0.053 * math.sin(m + 2 * d_elong)
            + 0.046 * math.sin(2 * d_elong - ms)
            + 0.041 * math.sin(m - ms)
            - 0.035 * math.sin(d_elong)
            - 0.031 * math.sin(m + ms)
            - 0.015 * math.sin(2 * f_arg - 2 * d_elong)
        )
        return _norm360(lon), lat

    # Geocentric planetary vector = planet_heliocentric + sun_geocentric
    xh, yh, zh = _heliocentric_pos(ORBITAL_ELEMENTS[planet], d)
    xg = xh + xs
    yg = yh + ys
    zg = zh
    lon = _norm360(math.degrees(math.atan2(yg, xg)))
    lat = math.degrees(math.atan2(zg, math.hypot(xg, yg)))
    return lon, lat


def _tropical_ascendant(jd: float, latitude: float, longitude: float) -> float:
    """Computes tropical Ascendant (Lagna) in degrees."""
    t = (jd - 2451545.0) / 36525.0
    gmst = _norm360(
        280.46061837
        + 360.98564736629 * (jd - 2451545.0)
        + 0.000387933 * t * t
        - (t * t * t) / 38710000.0
    )
    lst = math.radians(_norm360(gmst + longitude))
    eps = math.radians(23.4392911 - 0.0130042 * t)
    lat_r = math.radians(latitude)
    y = math.cos(lst)
    x = -(math.sin(lst) * math.cos(eps) + math.tan(lat_r) * math.sin(eps))
    asc = math.degrees(math.atan2(y, x))
    return _norm360(asc)


def compute_sidereal_positions(
    birth_date: date,
    birth_time: time,
    latitude: float,
    longitude: float,
    tz_name: str = 'Asia/Kolkata',
):
    """Computes Sidereal (Lahiri) Ascendant + 9 Vedic Grahas + speed + retrograde."""
    local_dt = datetime.combine(birth_date, birth_time)
    try:
        tz = ZoneInfo(tz_name)
        utc_dt = local_dt.replace(tzinfo=tz).astimezone(ZoneInfo('UTC'))
    except Exception:
        # Fallback to IST if unknown timezone string
        utc_dt = local_dt - timedelta(hours=5, minutes=30)

    jd = _julian_day(utc_dt)
    ayanamsa = _lahiri_ayanamsa(jd)

    if HAS_SWISSEPH:
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        flags = swe.FLG_SIDEREAL | swe.FLG_SPEED
        cusps, ascmc = swe.houses_ex(jd, latitude, longitude, b'W', flags)
        asc_lon = _norm360(ascmc[0])
        swe_map = {
            'Sun': swe.SUN,
            'Moon': swe.MOON,
            'Mars': swe.MARS,
            'Mercury': swe.MERCURY,
            'Jupiter': swe.JUPITER,
            'Venus': swe.VENUS,
            'Saturn': swe.SATURN,
            'Rahu': swe.MEAN_NODE,
        }
        raw_planets = {}
        for name, pid in swe_map.items():
            res, _ = swe.calc_ut(jd, pid, flags)
            raw_planets[name] = (_norm360(res[0]), res[1], res[3])
        rahu_lon, rahu_lat, rahu_spd = raw_planets['Rahu']
        raw_planets['Ketu'] = (_norm360(rahu_lon + 180.0), -rahu_lat, rahu_spd)
        eph_ver = 'Swiss Ephemeris (pyswisseph)'
    else:
        asc_trop = _tropical_ascendant(jd, latitude, longitude)
        asc_lon = _norm360(asc_trop - ayanamsa)
        dt_step = 0.25  # 6 hours for numerical daily speed
        raw_planets = {}
        for name in ['Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu', 'Ketu']:
            lon_t, lat_t = _tropical_planet_ecliptic(name, jd)
            lon_next, _ = _tropical_planet_ecliptic(name, jd + dt_step)
            sid_lon = _norm360(lon_t - ayanamsa)
            diff = (lon_next - lon_t + 540.0) % 360.0 - 180.0
            speed = diff / dt_step
            raw_planets[name] = (sid_lon, lat_t, speed)
        eph_ver = 'VSOP87-Meeus Sidereal v1.0'

    asc_sign_idx = int(asc_lon // 30)
    results = [{
        'planet_name': 'Ascendant',
        'longitude_degree': round(asc_lon, 6),
        'zodiac_sign': ZODIAC_SIGNS[asc_sign_idx],
        'degree_in_sign': round(asc_lon % 30.0, 6),
        'house_number': 1,
        'retrograde': False,
        'latitude_degree': 0.0,
        'speed': 360.0,
    }]

    for name in ['Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu', 'Ketu']:
        sid_lon, lat_deg, speed = raw_planets[name]
        sign_idx = int(sid_lon // 30)
        house_num = ((sign_idx - asc_sign_idx) % 12) + 1
        results.append({
            'planet_name': name,
            'longitude_degree': round(sid_lon, 6),
            'zodiac_sign': ZODIAC_SIGNS[sign_idx],
            'degree_in_sign': round(sid_lon % 30.0, 6),
            'house_number': house_num,
            'retrograde': speed < 0 and name not in ('Sun', 'Moon'),
            'latitude_degree': round(lat_deg, 6),
            'speed': round(speed, 6),
        })

    return {
        'ephemeris_version': eph_ver,
        'ayanamsa_deg': round(ayanamsa, 4),
        'ascendant_sign': ZODIAC_SIGNS[asc_sign_idx],
        'positions': results,
    }


def compute_planetary_aspects(positions: list[dict]) -> list[dict]:
    """Calculates major angular aspects (Conjunction, Sextile, Square, Trine, Opposition)."""
    aspect_defs = [
        ('Conjunction', 0.0, 8.0),
        ('Sextile', 60.0, 6.0),
        ('Square', 90.0, 7.0),
        ('Trine', 120.0, 7.0),
        ('Opposition', 180.0, 8.0),
    ]
    bodies = [p for p in positions if p['planet_name'] != 'Ascendant']
    aspects = []
    for idx in range(len(bodies)):
        for jdx in range(idx + 1, len(bodies)):
            p1 = bodies[idx]
            p2 = bodies[jdx]
            diff = abs(p1['longitude_degree'] - p2['longitude_degree'])
            sep = min(diff, 360.0 - diff)
            for asp_name, angle, max_orb in aspect_defs:
                orb = abs(sep - angle)
                if orb <= max_orb:
                    aspects.append({
                        'planet_1': p1['planet_name'],
                        'planet_2': p2['planet_name'],
                        'aspect_type': asp_name,
                        'orb_degree': round(orb, 4),
                    })
                    break
    return aspects


def compute_vimshottari_dashas(moon_longitude: float, birth_date: date) -> list[dict]:
    """Computes Vimshottari Mahadasha and Antardasha periods from natal Moon longitude."""
    nak_span = 360.0 / 27.0  # 13°20'
    nak_idx = int(moon_longitude // nak_span) % 27
    elapsed_fraction = (moon_longitude % nak_span) / nak_span
    remaining_fraction = 1.0 - elapsed_fraction

    start_lord = NAKSHATRAS[nak_idx][1]
    order_names = [item[0] for item in VIMSHOTTARI_ORDER]
    start_pos = order_names.index(start_lord)

    rotated_lords = order_names[start_pos:] + order_names[:start_pos]
    dashas = []
    cursor = birth_date

    # Cover full 120-year cycle (Mahadasha + Antardasha)
    for m_idx, maha_lord in enumerate(rotated_lords):
        maha_years = VIMSHOTTARI_YEARS[maha_lord]
        actual_maha_years = maha_years * remaining_fraction if m_idx == 0 else maha_years
        maha_days = actual_maha_years * 365.2425
        maha_end = cursor + timedelta(days=round(maha_days))

        antar_start_pos = order_names.index(maha_lord)
        antar_lords = order_names[antar_start_pos:] + order_names[:antar_start_pos]
        antar_cursor = cursor

        for antar_lord in antar_lords:
            antar_full_days = (maha_years * VIMSHOTTARI_YEARS[antar_lord] / 120.0) * 365.2425
            # For first partial Mahadasha, skip antardashas elapsed before birth
            if m_idx == 0:
                total_maha_days = maha_years * 365.2425
                elapsed_days = total_maha_days - maha_days
                # Compute offset from nominal Mahadasha start
                nominal_start = cursor - timedelta(days=round(elapsed_days))
                break_cursor = nominal_start
                dashas_first = []
                for a_lord in antar_lords:
                    a_days = (maha_years * VIMSHOTTARI_YEARS[a_lord] / 120.0) * 365.2425
                    a_end = break_cursor + timedelta(days=round(a_days))
                    if a_end > birth_date:
                        dashas_first.append({
                            'maha_dasha_lord': maha_lord,
                            'antar_dasha_lord': a_lord,
                            'start_date': max(break_cursor, birth_date),
                            'end_date': a_end,
                        })
                    break_cursor = a_end
                dashas.extend(dashas_first)
                break
            else:
                antar_end = antar_cursor + timedelta(days=round(antar_full_days))
                dashas.append({
                    'maha_dasha_lord': maha_lord,
                    'antar_dasha_lord': antar_lord,
                    'start_date': antar_cursor,
                    'end_date': antar_end,
                })
                antar_cursor = antar_end

        cursor = maha_end

    return dashas


def generate_and_save_natal_chart(investor, birth_detail) -> NatalChart:
    """Calculates and persists NatalChart + PlanetaryPosition + PlanetaryAspect + DashaPeriod."""
    calc = compute_sidereal_positions(
        birth_date=birth_detail.birth_date,
        birth_time=birth_detail.birth_time,
        latitude=float(birth_detail.latitude),
        longitude=float(birth_detail.longitude),
        tz_name=birth_detail.timezone or 'Asia/Kolkata',
    )

    chart = NatalChart.objects.create(
        investor=investor,
        astrology_system='Vedic',
        zodiac_type='Sidereal',
        ayanamsa='Lahiri',
        house_system='Whole Sign',
        ephemeris_version=calc['ephemeris_version'],
    )

    pos_objs = [
        PlanetaryPosition(
            chart=chart,
            planet_name=p['planet_name'],
            longitude_degree=Decimal(str(p['longitude_degree'])),
            zodiac_sign=p['zodiac_sign'],
            degree_in_sign=Decimal(str(p['degree_in_sign'])),
            house_number=p['house_number'],
            retrograde=p['retrograde'],
            latitude_degree=Decimal(str(p['latitude_degree'])),
            speed=Decimal(str(p['speed'])),
        )
        for p in calc['positions']
    ]
    PlanetaryPosition.objects.bulk_create(pos_objs)

    aspects = compute_planetary_aspects(calc['positions'])
    aspect_objs = [
        PlanetaryAspect(
            chart=chart,
            planet_1=a['planet_1'],
            planet_2=a['planet_2'],
            aspect_type=a['aspect_type'],
            orb_degree=Decimal(str(a['orb_degree'])),
        )
        for a in aspects
    ]
    PlanetaryAspect.objects.bulk_create(aspect_objs)

    moon_pos = next(p for p in calc['positions'] if p['planet_name'] == 'Moon')
    dashas = compute_vimshottari_dashas(moon_pos['longitude_degree'], birth_detail.birth_date)
    dasha_objs = [
        DashaPeriod(
            chart=chart,
            maha_dasha_lord=d['maha_dasha_lord'],
            antar_dasha_lord=d['antar_dasha_lord'],
            start_date=d['start_date'],
            end_date=d['end_date'],
            calculation_method='Vimshottari',
        )
        for d in dashas
    ]
    DashaPeriod.objects.bulk_create(dasha_objs)

    return chart


SIGN_LORDS = {
    'Aries': 'Mars', 'Taurus': 'Venus', 'Gemini': 'Mercury', 'Cancer': 'Moon',
    'Leo': 'Sun', 'Virgo': 'Mercury', 'Libra': 'Venus', 'Scorpio': 'Mars',
    'Sagittarius': 'Jupiter', 'Capricorn': 'Saturn', 'Aquarius': 'Saturn', 'Pisces': 'Jupiter',
}

SIGN_SHORT = {
    'Aries': 'Ari', 'Taurus': 'Tau', 'Gemini': 'Gem', 'Cancer': 'Can',
    'Leo': 'Leo', 'Virgo': 'Vir', 'Libra': 'Lib', 'Scorpio': 'Sco',
    'Sagittarius': 'Sag', 'Capricorn': 'Cap', 'Aquarius': 'Aqu', 'Pisces': 'Pis',
}

PLANET_SHORT = {
    'Ascendant': 'As', 'Sun': 'Su', 'Moon': 'Mo', 'Mars': 'Ma', 'Mercury': 'Me',
    'Jupiter': 'Ju', 'Venus': 'Ve', 'Saturn': 'Sa', 'Rahu': 'Ra', 'Ketu': 'Ke',
}

HOUSE_SIGNIFICATIONS = {
    1: 'Tanu Bhav (Self & Temperament)',
    2: 'Dhana Bhav (Accumulated Wealth)',
    3: 'Sahaja Bhav (Initiative & Risk)',
    4: 'Sukha Bhav (Assets & Real Estate)',
    5: 'Putra Bhav (Speculation & Intellect)',
    6: 'Ari Bhav (Debt & Competition)',
    7: 'Yuvati Bhav (Partnerships & Trade)',
    8: 'Randhra Bhav (Sudden Gains / Volatility)',
    9: 'Dharma Bhav (Fortune & Long-Term Luck)',
    10: 'Karma Bhav (Career & Authority)',
    11: 'Labha Bhav (Income & Capital Gains)',
    12: 'Vyaya Bhav (Expenses & Global Markets)',
}

VEDIC_DRISHTI_RULES = {
    'Sun': [7],
    'Moon': [7],
    'Mars': [4, 7, 8],
    'Mercury': [7],
    'Jupiter': [5, 7, 9],
    'Venus': [7],
    'Saturn': [3, 7, 10],
    'Rahu': [5, 7, 9],
    'Ketu': [5, 7, 9],
}


def get_nakshatra_details(longitude_deg: float) -> dict:
    """Computes Nakshatra name, Pada (1-4), and Vimshottari ruler from Sidereal longitude."""
    lon = _norm360(float(longitude_deg))
    nak_span = 360.0 / 27.0
    pada_span = nak_span / 4.0
    nak_idx = int(lon // nak_span) % 27
    pada = int((lon % nak_span) // pada_span) + 1
    nak_name, nak_lord = NAKSHATRAS[nak_idx]
    return {'nakshatra': nak_name, 'pada': pada, 'lord': nak_lord}


def format_deg_min(deg_in_sign: float) -> str:
    val = float(deg_in_sign)
    d = int(val)
    m = int(round((val - d) * 60))
    if m == 60:
        d += 1
        m = 0
    return f"{d}° {m:02d}'"


def build_north_indian_houses(asc_sign_idx: int, planet_house_pairs: list[tuple[str, int, bool]]) -> dict:
    """Builds 1..12 house dictionary for North Indian Diamond Kundali SVG."""
    houses = {}
    for h in range(1, 13):
        sign_num = ((asc_sign_idx + h - 1) % 12) + 1
        sign_name = ZODIAC_SIGNS[sign_num - 1]
        occupants = ['As'] if h == 1 else []
        for pname, p_house, is_retro in planet_house_pairs:
            if pname == 'Ascendant' or p_house != h:
                continue
            tag = PLANET_SHORT.get(pname, pname[:2])
            if is_retro:
                tag += '(R)'
            occupants.append(tag)
        houses[h] = {
            'house_num': h,
            'sign_num': sign_num,
            'sign_name': sign_name,
            'sign_short': SIGN_SHORT.get(sign_name, sign_name[:3]),
            'lord': SIGN_LORDS[sign_name],
            'signification': HOUSE_SIGNIFICATIONS[h],
            'planets_line1': ' '.join(occupants[:3]),
            'planets_line2': ' '.join(occupants[3:6]),
            'planets_line3': ' '.join(occupants[6:]),
            'occupants': occupants,
        }
    return houses


def compute_navamsa_d9(positions) -> dict:
    """Computes Vedic D9 (Navamsa) chart placements and North Indian D9 houses."""
    d9_rows = []
    d9_asc_idx = 0
    raw = []
    for p in positions:
        lon = float(p.longitude_degree)
        d9_sign_idx = int((lon * 9.0) / 30.0) % 12
        if p.planet_name == 'Ascendant':
            d9_asc_idx = d9_sign_idx
        raw.append((p, d9_sign_idx))

    house_pairs = []
    for p, d9_idx in raw:
        d9_house = ((d9_idx - d9_asc_idx) % 12) + 1
        d9_sign = ZODIAC_SIGNS[d9_idx]
        d9_rows.append({
            'planet_name': p.planet_name,
            'd1_sign': p.zodiac_sign,
            'd9_sign': d9_sign,
            'd9_sign_num': d9_idx + 1,
            'd9_house': d9_house,
            'd9_lord': SIGN_LORDS[d9_sign],
            'vargottama': (d9_sign == p.zodiac_sign),
            'retrograde': p.retrograde,
        })
        house_pairs.append((p.planet_name, d9_house, p.retrograde))

    d9_houses = build_north_indian_houses(d9_asc_idx, house_pairs)
    return {
        'd9_asc_sign': ZODIAC_SIGNS[d9_asc_idx],
        'rows': d9_rows,
        'houses': d9_houses,
    }


def compute_vedic_drishti(positions) -> list[dict]:
    """Computes Vedic planetary aspects (Graha Drishti) across the 12 houses."""
    by_house = {}
    for p in positions:
        if p.planet_name == 'Ascendant':
            continue
        by_house.setdefault(p.house_number, []).append(p.planet_name)

    drishti_list = []
    for p in positions:
        if p.planet_name == 'Ascendant':
            continue
        offsets = VEDIC_DRISHTI_RULES.get(p.planet_name, [7])
        targets = []
        for off in offsets:
            target_house = ((p.house_number + off - 2) % 12) + 1
            occupants = by_house.get(target_house, [])
            occ_str = f" ({', '.join(occupants)})" if occupants else ''
            targets.append(f'H{target_house}{occ_str}')
        drishti_list.append({
            'planet': p.planet_name,
            'from_house': p.house_number,
            'aspect_offsets': ', '.join(f'{o}th' for o in offsets),
            'targets': ' · '.join(targets),
        })
    return drishti_list

