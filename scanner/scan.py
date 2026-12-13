"""Σαρωτής trade1 (swing, ημερήσια κεριά) για τον Κώστα.

Κατεβάζει ημερήσια δεδομένα από το Yahoo, υπολογίζει patterns και δείκτες (λογική PAT
του scan-universe), βαθμολογεί A/B με τα φίλτρα του trade1, υπολογίζει κόστος eToro και
καθαρό R:R, και στέλνει push στο iPhone μέσω ntfy για κάθε νέο A ή B.

Μόνο δείκτες: δεν ελέγχει ειδήσεις, X ή ημερολόγιο γεγονότων (εκτός από earnings, αν
υπάρχει κλειδί Alpha Vantage). Ανάλυση, όχι σύσταση. Η εκτέλεση είναι χειροκίνητη.
"""
import csv
import datetime as dt
import io
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, os.path.dirname(__file__))
from universe import GROUPS, asset_class  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, 'state')
CONFIG = json.load(open(os.path.join(ROOT, 'config.json'), encoding='utf-8'))
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
                    '(KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
NOW = dt.datetime.now(dt.timezone.utc)
ATH = ZoneInfo('Europe/Athens')

# Κόστος eToro: spread % ανά πλευρά, overnight % της έκθεσης ανά νύχτα (εκτίμηση)
COSTS = {
    'stock': (0.15, 0.03), 'etf': (0.15, 0.03), 'eu': (0.15, 0.03), 'jp': (0.15, 0.03),
    'crypto': (1.0, 0.05), 'fx': (0.005, 0.01), 'idx': (0.01, 0.02), 'cmd': (0.05, 0.02),
}
COST_OVERRIDE = {'GC=F': (0.01, 0.02), 'ES=F': (0.007, 0.02)}
NIGHTS = CONFIG.get('hold_nights', 4)

# Ώρες συνεδρίασης για διόρθωση μερικού όγκου της ημέρας
SESSIONS = {
    'stock': ('America/New_York', (9, 30), (16, 0)), 'etf': ('America/New_York', (9, 30), (16, 0)),
    'idx': ('America/New_York', (9, 30), (16, 0)), 'cmd': ('America/New_York', (9, 30), (16, 0)),
    'eu': ('Europe/Berlin', (9, 0), (17, 30)), 'jp': ('Asia/Tokyo', (9, 0), (15, 30)),
    'crypto': ('UTC', (0, 0), (23, 59)), 'fx': None,
}


# ---------------------------------------------------------------- δεδομένα
def get_json(url, tries=3):
    for t in range(tries):
        try:
            r = requests.get(url, headers=UA, timeout=15)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(0.5 * (t + 1))
    return None


def daily(sym):
    host = 'query2' if hash(sym) % 2 else 'query1'
    j = get_json(f'https://{host}.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym)}'
                 f'?interval=1d&range=1y')
    if not j or not j.get('chart', {}).get('result'):
        return None
    res = j['chart']['result'][0]
    q = res['indicators']['quote'][0]
    bars = []
    for i, ts in enumerate(res.get('timestamp') or []):
        c = q['close'][i]
        if c is None or q['high'][i] is None or q['low'][i] is None:
            continue
        bars.append({'t': ts, 'h': q['high'][i], 'l': q['low'][i], 'c': c, 'v': q['volume'][i] or 0})
    cur = res.get('meta', {}).get('currency', 'USD')
    return {'bars': bars, 'cur': cur} if len(bars) >= 60 else None


def cur_of(sym):
    for suf, c in (('.T', 'JPY'), ('.L', 'GBp'), ('.SW', 'CHF'), ('.CO', 'DKK'), ('.DE', 'EUR'),
                   ('.PA', 'EUR'), ('.AS', 'EUR'), ('.MI', 'EUR'), ('.MC', 'EUR')):
        if sym.endswith(suf):
            return c
    return 'USD'


def download_all(syms):
    """Μαζική λήψη ημερήσιων με yfinance (χειρίζεται cookies/crumb του Yahoo)."""
    import yfinance as yf
    out = {}
    for k in range(0, len(syms), 150):
        chunk = syms[k:k + 150]
        try:
            df = yf.download(chunk, period='1y', interval='1d', group_by='ticker', threads=True,
                             progress=False, auto_adjust=False)
        except Exception as e:
            print('download error', e)
            continue
        for s in chunk:
            try:
                d = df[s] if len(chunk) > 1 else df
                d = d.dropna(subset=['Close', 'High', 'Low'])
                bars = [{'t': idx.date(), 'h': float(r['High']), 'l': float(r['Low']),
                         'c': float(r['Close']), 'v': float(r['Volume'] or 0)}
                        for idx, r in d.iterrows()]
                if len(bars) >= 60:
                    out[s] = {'bars': bars, 'cur': cur_of(s)}
            except Exception:
                continue
    return out


def screeners():
    out = []
    try:
        import yfinance as yf
        for sid in ('day_gainers', 'day_losers', 'most_actives'):
            try:
                r = yf.screen(sid, count=100)
                for x in r.get('quotes', []):
                    p, v = x.get('regularMarketPrice') or 0, x.get('regularMarketVolume') or 0
                    if p > 5 and p * v > 1e8:
                        out.append(x['symbol'])
            except Exception as e:
                print('screener', sid, e)
        return out
    except Exception:
        pass
    for sid in ('day_gainers', 'day_losers', 'most_actives'):
        j = get_json('https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved'
                     f'?scrIds={sid}&count=100')
        try:
            for x in j['finance']['result'][0]['quotes']:
                p, v = x.get('regularMarketPrice') or 0, x.get('regularMarketVolume') or 0
                if p > 5 and p * v > 1e8:
                    out.append(x['symbol'])
        except Exception:
            continue
    return out


# ---------------------------------------------------------------- δείκτες
def ema(x, p):
    a, e, out = 2 / (p + 1), x[0], []
    for v in x:
        e = v * a + e * (1 - a)
        out.append(e)
    return out


def rsi(c, p=14):
    g = l = 0.0
    for i in range(1, p + 1):
        d = c[i] - c[i - 1]
        g, l = g + max(d, 0), l + max(-d, 0)
    g, l = g / p, l / p
    for i in range(p + 1, len(c)):
        d = c[i] - c[i - 1]
        g, l = (g * (p - 1) + max(d, 0)) / p, (l * (p - 1) + max(-d, 0)) / p
    return 100 - 100 / (1 + g / (l or 1e-9))


def wilder(x, p):
    s = sum(x[:p])
    out = [s]
    for v in x[p:]:
        s = s - s / p + v
        out.append(s)
    return out


def fit(pts):
    if len(pts) < 2:
        return None
    mx = sum(i for i, _ in pts) / len(pts)
    my = sum(p for _, p in pts) / len(pts)
    den = sum((i - mx) ** 2 for i, _ in pts)
    s = sum((i - mx) * (p - my) for i, p in pts) / den
    return s, (lambda i: my + s * (i - mx)), len(pts)


def analyse(b):
    """Συμπαγής εκδοχή του PAT: patterns + σύγκλιση 6 δεικτών."""
    n, c = len(b), [x['c'] for x in b]
    last = c[-1]
    tr = [b[0]['h'] - b[0]['l']] + [max(b[i]['h'] - b[i]['l'], abs(b[i]['h'] - c[i - 1]),
                                         abs(b[i]['l'] - c[i - 1])) for i in range(1, n)]
    atr = sum(tr[-14:]) / 14
    vols = [x['v'] for x in b]
    avgv = sum(vols[-21:-1]) / 20
    h20 = max(x['h'] for x in b[-21:-1])
    l20 = min(x['l'] for x in b[-21:-1])

    k = 3
    PH, PL = [], []
    for i in range(k, n - k):
        if all(b[i]['h'] > b[i - j]['h'] and b[i]['h'] > b[i + j]['h'] for j in range(1, k + 1)):
            PH.append((i, b[i]['h']))
        if all(b[i]['l'] < b[i - j]['l'] and b[i]['l'] < b[i + j]['l'] for j in range(1, k + 1)):
            PL.append((i, b[i]['l']))

    pats, bull_lv, bear_lv = [], None, None
    # breakout / breakdown 20 ημερών
    prev = c[-2]
    ph20 = max(x['h'] for x in b[-22:-2])
    pl20 = min(x['l'] for x in b[-22:-2])
    # Μόνο ΦΡΕΣΚΑ σπασίματα: το προηγούμενο κλείσιμο ήταν ακόμα μέσα από το επίπεδο
    if last > h20 and prev <= ph20:
        pats.append(f'BO20 (πάνω από {h20:.5g})')
        bull_lv = h20
    if last < l20 and prev >= pl20:
        pats.append(f'BD20 (κάτω από {l20:.5g})')
        bear_lv = l20
    # double bottom / top (επιβεβαιωμένο)
    for q in range(len(PL) - 1, max(0, len(PL) - 3), -1):
        (i1, p1), (i2, p2) = PL[q - 1], PL[q]
        if abs(p1 - p2) / p2 < 0.015 and i2 - i1 >= 8 and min(x['l'] for x in b[i2:]) >= min(p1, p2) * 0.995:
            neck = max(x['h'] for x in b[i1:i2 + 1])
            if last > neck and prev <= neck:
                pats.append(f'Double bottom επιβεβαιωμένο (neckline {neck:.5g})')
                bull_lv = bull_lv or neck
            break
    for q in range(len(PH) - 1, max(0, len(PH) - 3), -1):
        (i1, p1), (i2, p2) = PH[q - 1], PH[q]
        if abs(p1 - p2) / p2 < 0.015 and i2 - i1 >= 8 and max(x['h'] for x in b[i2:]) <= max(p1, p2) * 1.005:
            neck = min(x['l'] for x in b[i1:i2 + 1])
            if last < neck and prev >= neck:
                pats.append(f'Double top επιβεβαιωμένο (neckline {neck:.5g})')
                bear_lv = bear_lv or neck
            break
    # τρίγωνα / σφήνες / ορθογώνια με σπάσιμο
    ph = [p for p in PH if p[0] >= n - 60][-4:]
    pl = [p for p in PL if p[0] >= n - 60][-4:]
    H, L = fit(ph), fit(pl)
    if H and L:
        sh, sl = H[0] / last * 100, L[0] / last * 100
        up, dn, fl = H[1](n - 1), L[1](n - 1), 0.03
        typ = ''
        if sh < -fl and sl > fl:
            typ = 'Συμμετρικό τρίγωνο'
        elif abs(sh) <= fl and sl > fl:
            typ = 'Ανοδικό τρίγωνο'
        elif sh < -fl and abs(sl) <= fl:
            typ = 'Κατιόν τρίγωνο'
        elif sh < -fl and sl < -fl and sh < sl * 1.3:
            typ = 'Καθοδική σφήνα'
        elif sh > fl and sl > fl and sl > sh * 1.3:
            typ = 'Ανοδική σφήνα'
        elif abs(sh) <= fl and abs(sl) <= fl:
            typ = 'Ορθογώνιο'
        if typ and up > dn:
            if last > up and prev <= H[1](n - 2):
                pats.append(f'{typ}: ΣΠΑΣΙΜΟ ΠΑΝΩ από {up:.5g}')
                bull_lv = bull_lv or up
            elif last < dn and prev >= L[1](n - 2):
                pats.append(f'{typ}: ΣΠΑΣΙΜΟ ΚΑΤΩ από {dn:.5g}')
                bear_lv = bear_lv or dn

    # σύγκλιση 6 δεικτών
    e13, e20, e50 = ema(c, 13), ema(c, 20), ema(c, 50)
    e12, e26 = ema(c, 12), ema(c, 26)
    macd = [a - z for a, z in zip(e12, e26)]
    sig = ema(macd, 9)
    hist = [m - s for m, s in zip(macd, sig)]
    if e13[-1] > e13[-2] and hist[-1] > hist[-2]:
        imp = 'πράσινο'
    elif e13[-1] < e13[-2] and hist[-1] < hist[-2]:
        imp = 'κόκκινο'
    else:
        imp = 'μπλε'
    pdm, ndm = [], []
    for i in range(1, n):
        u, d = b[i]['h'] - b[i - 1]['h'], b[i - 1]['l'] - b[i]['l']
        pdm.append(u if u > d and u > 0 else 0)
        ndm.append(d if d > u and d > 0 else 0)
    trw, pw, nw = wilder(tr[1:], 14), wilder(pdm, 14), wilder(ndm, 14)
    pdi, mdi = 100 * pw[-1] / trw[-1], 100 * nw[-1] / trw[-1]
    dxs = [100 * abs(p - m) / ((p + m) or 1) for p, m in
           ((100 * a / t, 100 * z / t) for a, z, t in zip(pw, nw, trw))]
    adx = sum(dxs[-14:]) / 14
    obv, ob = 0, [0]
    for i in range(1, n):
        obv += vols[i] if c[i] > c[i - 1] else -vols[i] if c[i] < c[i - 1] else 0
        ob.append(obv)
    obv_up = ob[-1] > ob[-11]
    checks = [last > e20[-1], e20[-1] > e50[-1], imp == 'πράσινο', macd[-1] > sig[-1], pdi > mdi, obv_up]
    bull = sum(checks)
    return {
        'last': last, 'atr': atr, 'atrp': atr / last * 100, 'rsi': rsi(c), 'rsi2': rsi(c, 2),
        'avgv': avgv, 'vol_today': vols[-1], 'h20': h20, 'l20': l20, 'e20': e20[-1],
        'ext': (last - e20[-1]) / atr if atr else 0, 'bull': bull, 'imp': imp, 'adx': adx,
        'obv_up': obv_up, 'pats': pats, 'bull_lv': bull_lv, 'bear_lv': bear_lv,
        'conv': (f"τιμή{'>' if checks[0] else '<'}EMA20, EMA20{'>' if checks[1] else '<'}EMA50, "
                 f"Impulse {imp}, MACD {'πάνω' if checks[3] else 'κάτω'}, "
                 f"+DI{'>' if checks[4] else '<'}−DI (ADX {adx:.0f}), OBV {'↑' if obv_up else '↓'}"),
        'last_ts': b[-1]['t'],
    }


# ---------------------------------------------------------------- βοηθητικά
def session_fraction(cls, last_ts):
    """Ποσοστό της συνεδρίας που έχει περάσει, για διόρθωση του μερικού όγκου."""
    s = SESSIONS.get(cls)
    if not s:
        return None  # FX: χωρίς όγκο
    tz = ZoneInfo(s[0])
    now = NOW.astimezone(tz)
    bar_day = last_ts if isinstance(last_ts, dt.date) else dt.datetime.fromtimestamp(last_ts, tz).date()
    if bar_day != now.date():
        return 1.0
    o = now.replace(hour=s[1][0], minute=s[1][1], second=0, microsecond=0)
    e = now.replace(hour=s[2][0], minute=s[2][1], second=0, microsecond=0)
    if now >= e:
        return 1.0
    if now <= o:
        return 0.1
    return max(0.1, (now - o) / (e - o))


def usd_factor(cur):
    return {'USD': 1, 'EUR': 1.08, 'GBp': 0.0127, 'GBP': 1.27, 'CHF': 1.12, 'DKK': 0.145,
            'JPY': 1 / 150}.get(cur, 1)


def load_earnings():
    """Earnings ΗΠΑ από Alpha Vantage (μία κλήση την ημέρα, cache στο state/)."""
    key = os.environ.get('AV_KEY', '').strip()
    path = os.path.join(STATE, 'earnings.csv')
    if key and (not os.path.exists(path) or
                time.time() - os.path.getmtime(path) > 20 * 3600 or os.path.getsize(path) < 100):
        try:
            r = requests.get('https://www.alphavantage.co/query?function=EARNINGS_CALENDAR'
                             f'&horizon=3month&apikey={key}', timeout=30)
            if r.ok and r.text.startswith('symbol'):
                open(path, 'w', encoding='utf-8').write(r.text)
        except Exception:
            pass
    if not os.path.exists(path):
        return None
    out = {}
    for row in csv.DictReader(open(path, encoding='utf-8')):
        try:
            d = dt.date.fromisoformat(row['reportDate'])
        except Exception:
            continue
        s = row['symbol']
        if s not in out or d < out[s]:
            out[s] = d
    return out


def cost_r(sym, cls, entry, risk):
    sp, on = COST_OVERRIDE.get(sym, COSTS[cls])
    cost = entry * (2 * sp + NIGHTS * on) / 100
    return cost, cost / risk


def grade(sym, cls, a, dv_usd, frac, earn):
    """Φίλτρα A/B του trade1. Επιστρέφει dict ή None."""
    volx = None
    if frac is not None and a['avgv'] > 1000:
        volx = a['vol_today'] / frac / a['avgv']
        if volx > 25:  # σφάλμα δεδομένων (π.χ. αλλαγή συμβολαίου futures)
            volx = None
    out = []
    for side in ('long', 'short'):
        lv = a['bull_lv'] if side == 'long' else a['bear_lv']
        if lv is None:
            continue
        pats = [p for p in a['pats'] if (('ΚΑΤΩ' not in p and 'BD20' not in p and 'top' not in p)
                                         if side == 'long' else
                                         ('ΚΑΤΩ' in p or 'BD20' in p or 'top' in p))]
        if side == 'long':
            conv_ok, conv_b = a['bull'] >= 5, a['bull'] >= 4
            rsi_ok = 45 <= a['rsi'] <= 70
            vol_ok = volx is None or volx >= 1.2
            ext_ok = 0 <= a['ext'] <= 2
        else:
            conv_ok, conv_b = a['bull'] <= 1, a['bull'] <= 2
            rsi_ok = 30 <= a['rsi'] <= 55
            vol_ok = volx is None or volx >= 1.1
            ext_ok = -2.5 <= a['ext'] <= 0
        if cls not in ('fx', 'idx', 'cmd') and dv_usd < 80e6:
            continue
        fails = [name for name, ok in (('σύγκλιση', conv_ok), ('RSI', rsi_ok), ('όγκος', vol_ok),
                                        ('extension', ext_ok)) if not ok]
        if not conv_b:
            continue
        if not fails:
            g = 'A'
        elif len(fails) == 1:
            g = 'B'
        else:
            continue
        # Επίπεδα: limit στο retest του επιπέδου που έσπασε, SL 1,2×ATR, TP 3×ATR
        atr, last = a['atr'], a['last']
        if side == 'long':
            entry = lv if last - lv > 0.5 * atr else last
            sl, tp = entry - 1.2 * atr, entry + 3 * atr
        else:
            entry = lv if lv - last > 0.5 * atr else last
            sl, tp = entry + 1.2 * atr, entry - 3 * atr
        risk, reward = abs(entry - sl), abs(tp - entry)
        cost, cr = cost_r(sym, cls, entry, risk)
        net_rr = (reward - cost) / (risk + cost)
        if net_rr < (2.0 if g == 'A' else 1.5):
            continue
        # earnings
        earn_txt = 'earnings: μη επαληθευμένο'
        if earn is not None and cls in ('stock', 'etf'):
            d = earn.get(sym)
            today = NOW.astimezone(ATH).date()
            if d and 0 <= (d - today).days <= 7:
                continue  # ποτέ κράτηση μέσα από earnings
            earn_txt = f'earnings: {d.strftime("%d/%m")}' if d else 'earnings: κανένα σε 3 μήνες'
        out.append({
            'grade': g, 'side': side, 'sym': sym, 'cls': cls, 'last': last, 'entry': entry,
            'sl': sl, 'tp': tp, 'cost_r': cr, 'net_rr': net_rr, 'fails': fails,
            'pats': '; '.join(pats) or '-', 'conv': a['conv'], 'bull': a['bull'], 'rsi': a['rsi'],
            'volx': volx, 'ext': a['ext'], 'frac': frac, 'earn': earn_txt, 'atrp': a['atrp'],
        })
    return out


def fmt(x):
    return f'{x:,.2f}' if x >= 100 else f'{x:.4g}' if x >= 1 else f'{x:.5g}'


def notify(title, body, prio=4, tags=None):
    topic = os.environ.get('NTFY_TOPIC', '').strip()
    if not topic:
        print('NTFY_TOPIC λείπει: καμία ειδοποίηση')
        return
    try:
        requests.post('https://ntfy.sh/', timeout=15, json={
            'topic': topic, 'title': title, 'message': body, 'priority': prio, 'tags': tags or []})
    except Exception as e:
        print('ntfy error', e)


# ---------------------------------------------------------------- κύριο
def main():
    os.makedirs(STATE, exist_ok=True)
    scope = os.environ.get('SCOPE', 'all')
    if scope == 'crypto':
        syms = list(GROUPS['crypto'])
    else:
        syms = [s for g in GROUPS.values() for s in g]
        syms += screeners()
    syms = list(dict.fromkeys(syms))

    data = download_all(syms)

    def work(s):
        d = data.get(s)
        if not d:
            return s, None
        try:
            return s, (d, analyse(d['bars']))
        except Exception as e:
            print('analyse error', s, e)
            return s, None

    res = [work(s) for s in syms]
    ok = [(s, r) for s, r in res if r]
    fails = [s for s, r in res if not r]
    earn = load_earnings() if scope != 'crypto' else None

    sigs = []
    for s, (d, a) in ok:
        cls = asset_class(s)
        dv = a['last'] * a['avgv'] * usd_factor(d['cur'])
        frac = session_fraction(cls, a['last_ts'])
        sigs += grade(s, cls, a, dv, frac, earn)

    # αποφυγή διπλών ειδοποιήσεων: μία ανά ημέρα/σύμβολο/κατεύθυνση (ξανά μόνο αν B→A)
    npath = os.path.join(STATE, 'notified.json')
    seen = json.load(open(npath)) if os.path.exists(npath) else {}
    today = NOW.astimezone(ATH).strftime('%Y-%m-%d')
    seen = {k: v for k, v in seen.items() if k[:10] >= (NOW - dt.timedelta(days=10)).strftime('%Y-%m-%d')}
    new = []
    for sg in sorted(sigs, key=lambda x: (x['grade'], -x['net_rr'])):
        key = f"{today}|{sg['sym']}|{sg['side']}"
        if key in seen and not (seen[key] == 'B' and sg['grade'] == 'A'):
            continue
        seen[key] = sg['grade']
        new.append(sg)

    log = os.path.join(STATE, 'signals.csv')
    first = not os.path.exists(log)
    with open(log, 'a', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        if first:
            w.writerow(['time_athens', 'grade', 'side', 'symbol', 'class', 'last', 'entry', 'sl', 'tp',
                        'net_rr', 'cost_r', 'bull6', 'rsi', 'volx', 'patterns', 'missing', 'earnings'])
        for sg in new:
            w.writerow([NOW.astimezone(ATH).strftime('%Y-%m-%d %H:%M'), sg['grade'], sg['side'],
                        sg['sym'], sg['cls'], fmt(sg['last']), fmt(sg['entry']), fmt(sg['sl']),
                        fmt(sg['tp']), f"{sg['net_rr']:.2f}", f"{sg['cost_r']:.2f}", sg['bull'],
                        f"{sg['rsi']:.0f}", '' if sg['volx'] is None else f"{sg['volx']:.1f}",
                        sg['pats'], ','.join(sg['fails']), sg['earn']])
    json.dump(seen, open(npath, 'w'), ensure_ascii=False, indent=0)

    cap = CONFIG.get('max_push_per_run', 5)
    push = [x for x in new if x['grade'] == 'A' or CONFIG.get('push_b', False)]
    rest = [x for x in new if x not in push[:cap]]
    new_push = push[:cap]
    if rest:
        notify(f'trade1: +{len(rest)} ακόμα σήματα (B ή επιπλέον A)',
               ', '.join(f"{x['grade']} {x['side']} {x['sym']}" for x in rest[:40]), prio=2)
    for sg in new_push:
        arrow ='LONG' if sg['side'] == 'long' else 'SHORT'
        intraday = sg['frac'] is not None and sg['frac'] < 1
        conv = sg['bull'] if sg['side'] == 'long' else 6 - sg['bull']
        vol_txt = 'n/a' if sg['volx'] is None else f"{sg['volx']:.1f}x"
        body = (
            f"Τιμή {fmt(sg['last'])} | Limit {fmt(sg['entry'])} | SL {fmt(sg['sl'])} | TP {fmt(sg['tp'])}\n"
            f"Καθαρό R:R {sg['net_rr']:.1f} | Κόστος {sg['cost_r']:.2f}R\n"
            f"Pattern: {sg['pats']}\n"
            f"Σύγκλιση {conv}/6: {sg['conv']}\n"
            f"RSI14 {sg['rsi']:.0f} | Όγκος {vol_txt}"
            f" | Ext {sg['ext']:.1f} ATR | {sg['earn']}\n"
            + (f"Λείπει: {', '.join(sg['fails'])} (μισό ρίσκο)\n" if sg['grade'] == 'B' else '')
            + ("Ενδοσυνεδριακό: θέλει επιβεβαίωση στο κλείσιμο.\n" if intraday else '')
            + "Γράψε «trade1 " + sg['sym'] + "» στο Claude για έλεγχο ειδήσεων/γεγονότων.")
        notify(f"{sg['grade']} {arrow} {sg['sym']} (trade1)", body,
               prio=5 if sg['grade'] == 'A' else 3, tags=['chart_with_upwards_trend'
                                                          if sg['side'] == 'long' else
                                                          'chart_with_downwards_trend'])

    ath = NOW.astimezone(ATH)
    summary = (f"{ath:%d/%m %H:%M} | {scope} | σύμβολα {len(syms)}, ΟΚ {len(ok)}, αποτυχίες {len(fails)} "
               f"| σήματα {len(sigs)}, νέα {len(new)}")
    print(summary)
    if fails:
        print('FAILS:', ' '.join(fails[:80]))
    open(os.path.join(STATE, 'last_run.txt'), 'w', encoding='utf-8').write(
        summary + '\n' + ('FAILS: ' + ' '.join(fails) if fails else '') + '\n')

    if os.environ.get('HEARTBEAT') == '1':
        notify('Σαρωτής trade1: λειτουργεί', summary, prio=2, tags=['white_check_mark'])
    if len(ok) < 0.5 * len(syms):
        notify('Σαρωτής trade1: πρόβλημα δεδομένων',
               f'Μόνο {len(ok)}/{len(syms)} σύμβολα κατέβηκαν. Μάλλον μπλοκάρισμα Yahoo.', prio=3,
               tags=['warning'])


if __name__ == '__main__':
    main()
