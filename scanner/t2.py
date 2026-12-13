"""trade2: intraday (περιορισμένη, μηχανική εκδοχή του skill trade2-intraday).

Σύμπαν: δείκτες, χρυσός/ασήμι/πετρέλαιο, κύρια FX, BTC και οι ~20 μετοχές ΗΠΑ με τον μεγαλύτερο
σχετικό όγκο της ημέρας (μόνο αυτές για ORB). Μόνο ενώ η αγορά είναι ανοιχτή, όχι στα πρώτα 5′,
όχι σε νεκρές ώρες. Setups: VWAP pullback σε τάση, VWAP reclaim/rejection, ORB 30′ (μόνο μετοχές
με RVOL ≥ 2). Κόστος ≤ 0,15R, καθαρό R:R ≥ 2 (A) / ≥ 1,5 (B). Κλείσιμο την ίδια μέρα.
"""
import datetime as dt
from zoneinfo import ZoneInfo

import scan as S

CORE = {'ES=F': 'idx', 'NQ=F': 'idx', 'YM=F': 'idx', '^GDAXI': 'idx', 'GC=F': 'cmd', 'SI=F': 'cmd',
        'CL=F': 'cmd', 'EURUSD=X': 'fx', 'GBPUSD=X': 'fx', 'USDJPY=X': 'fx', 'BTC-USD': 'crypto'}
NAMES = {'ES=F': 'US500', 'NQ=F': 'NSDQ100', 'YM=F': 'DJ30', '^GDAXI': 'GER40', 'GC=F': 'GOLD',
         'SI=F': 'SILVER', 'CL=F': 'OIL', 'EURUSD=X': 'EURUSD', 'GBPUSD=X': 'GBPUSD',
         'USDJPY=X': 'USDJPY', 'BTC-USD': 'BTC'}
SPREAD = {'idx': 0.01, 'cmd': 0.03, 'fx': 0.005, 'crypto': 1.0, 'stock': 0.15}
SPREAD_SYM = {'ES=F': 0.007, 'GC=F': 0.01}
ATH = ZoneInfo('Europe/Athens')


def market_open(sym, cls, now):
    """(ανοιχτή, καλύτερη ώρα, λεπτά από το άνοιγμα) σε ώρα Ελλάδας."""
    t = now.astimezone(ATH)
    if t.weekday() >= 5 and cls != 'crypto':
        return False, False, 0
    m = t.hour * 60 + t.minute
    ny = now.astimezone(ZoneInfo('America/New_York'))
    us_open = ny.replace(hour=9, minute=30, second=0, microsecond=0).astimezone(ATH)
    us_o = us_open.hour * 60 + us_open.minute
    if cls == 'stock' or sym in ('ES=F', 'NQ=F', 'YM=F'):
        o, e = us_o, us_o + 390 - 15  # κλείσιμο θέσεων 15′ πριν το τέλος
        best = o + 5 <= m <= o + 90 or e - 60 <= m <= e
    elif sym == '^GDAXI':
        o, e = 10 * 60, 18 * 60 + 15
        best = o + 5 <= m <= 11 * 60 + 30
    elif cls in ('cmd', 'fx'):
        o, e = 10 * 60, 22 * 60 + 30
        best = 10 * 60 <= m <= 12 * 60 or 15 * 60 + 30 <= m <= 18 * 60
    else:  # crypto
        o, e = 0, 24 * 60 - 1
        best = us_o <= m <= us_o + 390
    if not (o + 5 <= m <= e):
        return False, False, m - o
    dead = 13 * 60 <= m < 15 * 60 or 19 * 60 <= m < 21 * 60 + 30
    return not dead, best, m - o


def fetch_5m(syms):
    import yfinance as yf
    out = {}
    if not syms:
        return out
    try:
        df = yf.download(syms, period='5d', interval='5m', group_by='ticker', threads=True,
                         progress=False, auto_adjust=False, prepost=False)
    except Exception as e:
        print('5m download error', e)
        return out
    for s in syms:
        try:
            d = (df[s] if len(syms) > 1 else df).dropna(subset=['Close', 'High', 'Low'])
            out[s] = [{'t': idx.to_pydatetime(), 'h': float(r['High']), 'l': float(r['Low']),
                       'c': float(r['Close']), 'v': float(r['Volume'] or 0)} for idx, r in d.iterrows()]
        except Exception:
            continue
    return out


def session_bars(bars, now):
    """Κεριά της τρέχουσας ημέρας (ημερομηνία του τελευταίου κεριού στην ώρα της αγοράς)."""
    if not bars:
        return [], []
    day = bars[-1]['t'].date()
    today = [x for x in bars if x['t'].date() == day]
    prev = [x for x in bars if x['t'].date() < day]
    return today, prev


def evaluate(sym, cls, bars, now, rvol_day=None):
    ok, best, since_open = market_open(sym, cls, now)
    if not ok or len(bars) < 40:
        return []
    # αγνόησε το κερί που δεν έχει κλείσει ακόμα
    if (now - bars[-1]['t']).total_seconds() < 300:
        bars = bars[:-1]
    age_min = (now - bars[-1]['t']).total_seconds() / 60 - 5
    if age_min > 20:
        return []  # παλιά δεδομένα
    today, prev = session_bars(bars, now)
    if len(today) < 7:
        return []
    c = [x['c'] for x in bars]
    # παλίρροια 1H: EMA20 σε ωριαία κλεισίματα (κάθε 12ο κερί)
    hourly = c[::-12][::-1]
    he = S.ema(hourly, 20) if len(hourly) >= 25 else None
    tide = 0
    if he:
        tide = 1 if hourly[-1] > he[-1] and he[-1] > he[-2] else -1 if hourly[-1] < he[-1] and he[-1] < he[-2] else 0
    # VWAP συνεδρίας (για FX/crypto χωρίς όγκο: μέση τιμή)
    pv = v = 0.0
    vw = []
    for x in today:
        tp = (x['h'] + x['l'] + x['c']) / 3
        w = x['v'] if x['v'] > 0 else 1
        pv += tp * w
        v += w
        vw.append(pv / v)
    e20 = S.ema(c, 20)
    tr = [max(bars[i]['h'] - bars[i]['l'], abs(bars[i]['h'] - c[i - 1]), abs(bars[i]['l'] - c[i - 1]))
          for i in range(len(bars) - 14, len(bars))]
    atr = sum(tr) / 14
    vols = [x['v'] for x in bars[-21:-1]]
    avgv = sum(vols) / 20 if vols else 0
    lb = bars[-1]
    volx = lb['v'] / avgv if avgv > 0 and lb['v'] > 0 else None
    rsi5 = S.rsi(c[-60:])
    last = lb['c']
    out = []

    def add(name, side, entry, sl, extra_fail=None, tp2=None):
        sgn = 1 if side == 'long' else -1
        risk = abs(entry - sl)
        if risk <= 0:
            return
        sp = SPREAD_SYM.get(sym, SPREAD[cls])
        cost = entry * 2 * sp / 100
        cr = cost / risk
        if cr > 0.15:
            return
        tp = entry + sgn * 2.5 * risk
        net = (abs(tp - entry) - cost) / (risk + cost)
        fails = []
        if tide != sgn and 'ORB' not in name:
            fails.append('παλίρροια 1H')
        if volx is not None and volx < 1.3:
            fails.append('όγκος')
        if not best:
            fails.append('εκτός καλύτερων ωρών')
        if extra_fail:
            fails.append(extra_fail)
        if not fails and net >= 2:
            g = 'A'
        elif len(fails) <= 1 and net >= 1.5:
            g = 'B'
        else:
            return
        out.append({
            'routine': 'trade2', 'grade': g, 'side': side, 'sym': sym, 'cls': cls, 'last': last,
            'entry': entry, 'sl': sl, 'tp': tp, 'cost_r': cr, 'net_rr': net, 'fails': fails,
            'pats': name, 'bull': None, 'rsi': rsi5, 'volx': volx, 'ext': (last - vw[-1]) / atr,
            'frac': None, 'earn': '', 'conv': '',
            'extra': (f"VWAP {S.fmt(vw[-1])} | EMA20(5m) {S.fmt(e20[-1])} | παλίρροια 1H "
                      f"{'↑' if tide > 0 else '↓' if tide < 0 else '—'} | ATR(5m) {S.fmt(atr)}\n"
                      f"Σήμα κεριού {bars[-1]['t'].astimezone(ATH):%H:%M} (πριν από ~{max(0, age_min):.0f}′, "
                      f"τα δεδομένα μπορεί να έχουν καθυστέρηση) | Κλείσιμο θέσης ίδια μέρα, χρονικό stop 45–90′"
                      + ("\nΤιμές από futures/δείκτη Yahoo: μετατόπισε τα επίπεδα στην τιμή του eToro."
                         if sym.endswith('=F') or sym.startswith('^') else '')),
        })

    lows6 = min(x['l'] for x in bars[-7:-1])
    highs6 = max(x['h'] for x in bars[-7:-1])
    # (2) VWAP pullback σε τάση
    if tide > 0 and last > vw[-1] and lows6 <= max(vw[-2], e20[-2]) * 1.0005 and last > bars[-2]['h'] \
            and 40 <= rsi5 <= 70:
        add('VWAP pullback σε ανοδική τάση', 'long', last, lows6 - 0.1 * atr)
    if tide < 0 and last < vw[-1] and highs6 >= min(vw[-2], e20[-2]) * 0.9995 and last < bars[-2]['l'] \
            and 30 <= rsi5 <= 60:
        add('VWAP pullback σε καθοδική τάση', 'short', last, highs6 + 0.1 * atr)
    # (3) VWAP reclaim / rejection
    if len(today) >= 5 and all(x['c'] < w for x, w in zip(today[-4:-1], vw[-4:-1])) and last > vw[-1]:
        add('VWAP reclaim', 'long', last, min(x['l'] for x in today[-4:]) - 0.1 * atr)
    if len(today) >= 5 and all(x['c'] > w for x, w in zip(today[-4:-1], vw[-4:-1])) and last < vw[-1]:
        add('VWAP rejection', 'short', last, max(x['h'] for x in today[-4:]) + 0.1 * atr)
    # (1) ORB 30′ μόνο σε μετοχή με καταλύτη (RVOL ημέρας ≥ 2)
    if cls == 'stock' and rvol_day and rvol_day >= 2 and len(today) > 7 and since_open <= 180:
        orh, orl = max(x['h'] for x in today[:6]), min(x['l'] for x in today[:6])
        prev_c = bars[-2]['c']
        if last > orh >= prev_c and last > vw[-1] and e20[-1] > e20[-2]:
            add(f'ORB 30′ πάνω από {orh:.5g} (RVOL ημέρας {rvol_day:.1f})', 'long', last,
                max(orl, last - 1.0 * atr))
        if last < orl <= prev_c and last < vw[-1] and e20[-1] < e20[-2]:
            add(f'ORB 30′ κάτω από {orl:.5g} (RVOL ημέρας {rvol_day:.1f})', 'short', last,
                min(orh, last + 1.0 * atr))
    # ένα σήμα ανά σύμβολο: το καλύτερο
    out.sort(key=lambda x: (x['grade'], -x['net_rr']))
    for x in out[:1]:
        x['display'] = NAMES.get(sym, sym)
    return out[:1]
