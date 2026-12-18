"""
Birth-place geocoding service.
Resolves Indian & global cities/towns to (display_name, latitude, longitude, timezone)
via a fast built-in dictionary first and OpenStreetMap Nominatim as fallback.
"""

import json
import urllib.parse
import urllib.request

# Comprehensive built-in presets: name -> (latitude, longitude, iana_timezone)
CITY_DATABASE = {
    # Gujarat
    'Ahmedabad, Gujarat, India': (23.0225, 72.5714, 'Asia/Kolkata'),
    'Surat, Gujarat, India': (21.1702, 72.8311, 'Asia/Kolkata'),
    'Vadodara, Gujarat, India': (22.3072, 73.1812, 'Asia/Kolkata'),
    'Rajkot, Gujarat, India': (22.3039, 70.8022, 'Asia/Kolkata'),
    'Bhavnagar, Gujarat, India': (21.7645, 72.1519, 'Asia/Kolkata'),
    'Jamnagar, Gujarat, India': (22.4707, 70.0577, 'Asia/Kolkata'),
    'Junagadh, Gujarat, India': (21.5222, 70.4579, 'Asia/Kolkata'),
    'Gandhinagar, Gujarat, India': (23.2156, 72.6369, 'Asia/Kolkata'),
    'Anand, Gujarat, India': (22.5645, 72.9289, 'Asia/Kolkata'),
    'Morbi, Gujarat, India': (22.8173, 70.8377, 'Asia/Kolkata'),
    'Porbandar, Gujarat, India': (21.6417, 69.6293, 'Asia/Kolkata'),
    'Mehsana, Gujarat, India': (23.5880, 72.3693, 'Asia/Kolkata'),
    'Navsari, Gujarat, India': (20.9467, 72.9520, 'Asia/Kolkata'),
    'Valsad, Gujarat, India': (20.5992, 72.9342, 'Asia/Kolkata'),
    'Bharuch, Gujarat, India': (21.7051, 72.9959, 'Asia/Kolkata'),
    'Bhuj, Gujarat, India': (23.2420, 69.6669, 'Asia/Kolkata'),
    'Surendranagar, Gujarat, India': (22.7201, 71.6495, 'Asia/Kolkata'),
    'Nadiad, Gujarat, India': (22.6916, 72.8634, 'Asia/Kolkata'),
    'Vapi, Gujarat, India': (20.3893, 72.9106, 'Asia/Kolkata'),
    # Maharashtra
    'Mumbai, Maharashtra, India': (19.0760, 72.8777, 'Asia/Kolkata'),
    'Pune, Maharashtra, India': (18.5204, 73.8567, 'Asia/Kolkata'),
    'Nagpur, Maharashtra, India': (21.1458, 79.0882, 'Asia/Kolkata'),
    'Nashik, Maharashtra, India': (19.9975, 73.7898, 'Asia/Kolkata'),
    'Thane, Maharashtra, India': (19.2183, 72.9781, 'Asia/Kolkata'),
    'Aurangabad, Maharashtra, India': (19.8762, 75.3433, 'Asia/Kolkata'),
    'Kolhapur, Maharashtra, India': (16.7050, 74.2433, 'Asia/Kolkata'),
    # North India
    'New Delhi, India': (28.6139, 77.2090, 'Asia/Kolkata'),
    'Noida, Uttar Pradesh, India': (28.5355, 77.3910, 'Asia/Kolkata'),
    'Gurugram, Haryana, India': (28.4595, 77.0266, 'Asia/Kolkata'),
    'Jaipur, Rajasthan, India': (26.9124, 75.7873, 'Asia/Kolkata'),
    'Udaipur, Rajasthan, India': (24.5854, 73.7125, 'Asia/Kolkata'),
    'Jodhpur, Rajasthan, India': (26.2389, 73.0243, 'Asia/Kolkata'),
    'Kota, Rajasthan, India': (25.2138, 75.8648, 'Asia/Kolkata'),
    'Ajmer, Rajasthan, India': (26.4499, 74.6399, 'Asia/Kolkata'),
    'Lucknow, Uttar Pradesh, India': (26.8467, 80.9462, 'Asia/Kolkata'),
    'Kanpur, Uttar Pradesh, India': (26.4499, 80.3319, 'Asia/Kolkata'),
    'Varanasi, Uttar Pradesh, India': (25.3176, 82.9739, 'Asia/Kolkata'),
    'Agra, Uttar Pradesh, India': (27.1767, 78.0081, 'Asia/Kolkata'),
    'Prayagraj, Uttar Pradesh, India': (25.4358, 81.8463, 'Asia/Kolkata'),
    'Chandigarh, India': (30.7333, 76.7794, 'Asia/Kolkata'),
    'Amritsar, Punjab, India': (31.6340, 74.8723, 'Asia/Kolkata'),
    'Ludhiana, Punjab, India': (30.9010, 75.8573, 'Asia/Kolkata'),
    'Dehradun, Uttarakhand, India': (30.3165, 78.0322, 'Asia/Kolkata'),
    'Shimla, Himachal Pradesh, India': (31.1048, 77.1734, 'Asia/Kolkata'),
    'Srinagar, Jammu & Kashmir, India': (34.0837, 74.7973, 'Asia/Kolkata'),
    # Central & East India
    'Indore, Madhya Pradesh, India': (22.7196, 75.8577, 'Asia/Kolkata'),
    'Bhopal, Madhya Pradesh, India': (23.2599, 77.4126, 'Asia/Kolkata'),
    'Jabalpur, Madhya Pradesh, India': (23.1815, 79.9864, 'Asia/Kolkata'),
    'Gwalior, Madhya Pradesh, India': (26.2183, 78.1828, 'Asia/Kolkata'),
    'Raipur, Chhattisgarh, India': (21.2514, 81.6296, 'Asia/Kolkata'),
    'Kolkata, West Bengal, India': (22.5726, 88.3639, 'Asia/Kolkata'),
    'Siliguri, West Bengal, India': (26.7271, 88.3953, 'Asia/Kolkata'),
    'Patna, Bihar, India': (25.5941, 85.1376, 'Asia/Kolkata'),
    'Ranchi, Jharkhand, India': (23.3441, 85.3096, 'Asia/Kolkata'),
    'Bhubaneswar, Odisha, India': (20.2961, 85.8245, 'Asia/Kolkata'),
    'Guwahati, Assam, India': (26.1445, 91.7362, 'Asia/Kolkata'),
    # South & West India
    'Bengaluru, Karnataka, India': (12.9716, 77.5946, 'Asia/Kolkata'),
    'Mysuru, Karnataka, India': (12.2958, 76.6394, 'Asia/Kolkata'),
    'Mangaluru, Karnataka, India': (12.9141, 74.8560, 'Asia/Kolkata'),
    'Chennai, Tamil Nadu, India': (13.0827, 80.2707, 'Asia/Kolkata'),
    'Coimbatore, Tamil Nadu, India': (11.0168, 76.9558, 'Asia/Kolkata'),
    'Madurai, Tamil Nadu, India': (9.9252, 78.1198, 'Asia/Kolkata'),
    'Hyderabad, Telangana, India': (17.3850, 78.4867, 'Asia/Kolkata'),
    'Visakhapatnam, Andhra Pradesh, India': (17.6868, 83.2185, 'Asia/Kolkata'),
    'Vijayawada, Andhra Pradesh, India': (16.5062, 80.6480, 'Asia/Kolkata'),
    'Kochi, Kerala, India': (9.9312, 76.2673, 'Asia/Kolkata'),
    'Thiruvananthapuram, Kerala, India': (8.5241, 76.9366, 'Asia/Kolkata'),
    'Panaji, Goa, India': (15.4909, 73.8278, 'Asia/Kolkata'),
    # Global Financial Hubs
    'New York, USA': (40.7128, -74.0060, 'America/New_York'),
    'Chicago, USA': (41.8781, -87.6298, 'America/Chicago'),
    'San Francisco, USA': (37.7749, -122.4194, 'America/Los_Angeles'),
    'London, UK': (51.5072, -0.1276, 'Europe/London'),
    'Toronto, Canada': (43.6532, -79.3832, 'America/Toronto'),
    'Singapore': (1.3521, 103.8198, 'Asia/Singapore'),
    'Dubai, UAE': (25.2048, 55.2708, 'Asia/Dubai'),
    'Tokyo, Japan': (35.6762, 139.6503, 'Asia/Tokyo'),
    'Hong Kong': (22.3193, 114.1694, 'Asia/Hong_Kong'),
    'Sydney, Australia': (-33.8688, 151.2093, 'Australia/Sydney'),
    'Melbourne, Australia': (-37.8136, 144.9631, 'Australia/Melbourne'),
    'Frankfurt, Germany': (50.1109, 8.6821, 'Europe/Berlin'),
    'Zurich, Switzerland': (47.3769, 8.5417, 'Europe/Zurich'),
}


def _infer_timezone(lat: float, lon: float, display_name: str = '') -> str:
    low = display_name.lower()
    if 'india' in low or (6.5 <= lat <= 37.5 and 68.0 <= lon <= 97.5):
        return 'Asia/Kolkata'
    if 'united kingdom' in low or 'london' in low:
        return 'Europe/London'
    if 'united arab emirates' in low or 'dubai' in low:
        return 'Asia/Dubai'
    if 'singapore' in low:
        return 'Asia/Singapore'
    if 'japan' in low:
        return 'Asia/Tokyo'
    # Approximate Etc/GMT offset by longitude if unknown
    offset_hours = round(lon / 15.0)
    if offset_hours == 0:
        return 'UTC'
    sign = '-' if offset_hours > 0 else '+'
    return f'Etc/GMT{sign}{abs(offset_hours)}'


def search_places(query: str, limit: int = 6) -> list[dict]:
    """Returns matching cities from built-in database first, supplemented by Nominatim."""
    q = (query or '').strip().lower()
    if not q:
        return []

    results = []
    seen = set()
    for name, (lat, lon, tz) in CITY_DATABASE.items():
        if q in name.lower():
            results.append({'name': name, 'lat': lat, 'lon': lon, 'tz': tz})
            seen.add(name.lower())
            if len(results) >= limit:
                return results

    try:
        url = (
            'https://nominatim.openstreetmap.org/search?'
            + urllib.parse.urlencode({'q': query, 'format': 'json', 'limit': limit})
        )
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'AstroFinanceResearchPortal/1.0 (academic-project)'},
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
            for item in payload:
                disp = item.get('display_name', '')
                short_name = ', '.join([p.strip() for p in disp.split(',')[:3]])
                if short_name.lower() in seen:
                    continue
                lat = round(float(item['lat']), 6)
                lon = round(float(item['lon']), 6)
                tz = _infer_timezone(lat, lon, disp)
                results.append({'name': short_name, 'lat': lat, 'lon': lon, 'tz': tz})
                seen.add(short_name.lower())
                if len(results) >= limit:
                    break
    except Exception:
        pass

    return results


def resolve_birth_place(place_name: str):
    """Resolves a birth place string to (lat, lon, timezone) or None."""
    q = (place_name or '').strip()
    if not q:
        return None
    q_low = q.lower()

    # Exact or first-token match in built-in database (e.g. "Rajkot" -> "Rajkot, Gujarat, India")
    for name, coords in CITY_DATABASE.items():
        city_only = name.split(',')[0].strip().lower()
        if q_low == name.lower() or q_low == city_only:
            return coords

    for name, coords in CITY_DATABASE.items():
        if q_low in name.lower():
            return coords

    matches = search_places(q, limit=1)
    if matches:
        m = matches[0]
        return (m['lat'], m['lon'], m['tz'])
    return None
