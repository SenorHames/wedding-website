#!/usr/bin/env python3
"""
Refreshes data/hotel-rates.json with live nightly prices for the Travel tab.

Source: Xotelo (free, TripAdvisor partner prices: Booking.com, Agoda, Expedia,
the hotel's own site, etc.). Prices are the average nightly rate for the stay,
BEFORE taxes and fees.

Run by .github/workflows/hotel-rates.yml every 6 hours. Standard library only.
If a hotel fails, its last good price is kept (marked with its own timestamp),
so one bad response never blanks the page. Touches nothing but the JSON file.
"""
import json, os, sys, time, urllib.request, urllib.parse
from datetime import datetime, timezone

OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'hotel-rates.json')
API = 'https://data.xotelo.com/api/rates'

# id (matches data-hotel in index.html) -> TripAdvisor hotel key
HOTELS = {
    'sheraton':    'g31281-d7376185',   # Sheraton Mesa Hotel at Wrigleyville West
    'globalamb':   'g31310-d26844552',  # The Global Ambassador
    'phoenician':  'g31350-d74199',     # The Phoenician
    'delta':       'g31281-d73629',     # Delta Hotels Phoenix Mesa
    'courtyard':   'g31281-d73587',     # Courtyard Phoenix Mesa
    'hampton':     'g31230-d10352891',  # Hampton Inn & Suites Phoenix East Mesa
    'hiex':        'g31230-d15216100',  # Holiday Inn Express & Suites Phoenix East - Gilbert
    'staybridge':  'g31230-d15527258',  # Staybridge Suites Phoenix East - Gilbert
    'ri_gilbert':  'g31230-d3953850',   # Residence Inn Phoenix Gilbert
    'ri_mesaeast': 'g31281-d15530736',  # Residence Inn Phoenix Mesa East
    'bw_gilbert':  'g31281-d73601',     # Best Western Plus Gilbert/Mesa
}

# Stay options shown as buttons on the page
STAYS = {
    'fri-sun': ('2027-03-26', '2027-03-28'),
    'sat':     ('2027-03-27', '2027-03-28'),
    'thu-sun': ('2027-03-25', '2027-03-28'),
}

# Rate codes that mean "the hotel's own website"
DIRECT_PREFIXES = ('Marriott', 'Hilton', 'IHG', 'WIHP', 'Hyatt', 'Wyndham', 'ChoiceHotels', 'BestWestern')


def fetch(key, chk_in, chk_out):
    q = urllib.parse.urlencode({'hotel_key': key, 'chk_in': chk_in, 'chk_out': chk_out,
                                'adults': 2, 'rooms': 1, 'currency': 'USD'})
    req = urllib.request.Request(API + '?' + q, headers={'User-Agent': 'wedding-site-rates/1.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    rates = [x for x in ((d.get('result') or {}).get('rates') or [])
             if isinstance(x.get('rate'), (int, float)) and x['rate'] > 0]
    if not rates:
        return None
    low = min(rates, key=lambda x: x['rate'])
    direct = [x for x in rates if str(x.get('code', '')).startswith(DIRECT_PREFIXES)]
    return {
        'low': round(low['rate']),
        'lowSite': low.get('name') or low.get('code'),
        'direct': round(min(x['rate'] for x in direct)) if direct else None,
        'sites': len(rates),
    }


def main():
    try:
        with open(OUT) as f:
            old = json.load(f)
    except Exception:
        old = {}
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    out = {'updated': now, 'currency': 'USD', 'note': 'Avg nightly rate, 2 adults, before taxes/fees',
           'source': 'Xotelo / TripAdvisor partners', 'stays': {}}
    ok = 0
    for stay, (ci, co) in STAYS.items():
        prev = ((old.get('stays') or {}).get(stay) or {}).get('hotels') or {}
        hotels = {}
        for hid, key in HOTELS.items():
            res = None
            for attempt in range(2):
                try:
                    res = fetch(key, ci, co)
                    break
                except Exception as e:
                    print(f'{stay} {hid}: {e}', file=sys.stderr)
                    time.sleep(2)
            if res:
                res['asOf'] = now
                hotels[hid] = res
                ok += 1
            elif hid in prev:
                hotels[hid] = prev[hid]          # keep last good price
            time.sleep(0.5)
        out['stays'][stay] = {'checkIn': ci, 'checkOut': co, 'hotels': hotels}

    if ok == 0:
        print('No prices fetched; leaving existing file untouched.', file=sys.stderr)
        return 0
    # Always rewrite so "Updated X ago" on the page is truthful
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w') as f:
        json.dump(out, f, indent=1)
    print(f'Wrote {ok} prices.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
