"""Backtest «trade123 με κανόνες»: όσο πιο πιστά γίνεται στα skills, χωρίς το κομμάτι της κρίσης.

trade1 (setups-a-b, trade1-patterns, trade1-events):
  - φρέσκο σπάσιμο επιπέδου (BO20/BD20, double top/bottom, τρίγωνα/σφήνες/ορθογώνια) με κλείσιμο
    πέρα από το επίπεδο κατά min(1%, 0,5×ATR) (φίλτρο Murphy)
  - εβδομαδιαία τάση υπέρ (A) ή ουδέτερη (B)· ποτέ αντίθετη
  - ανοδικό σπάσιμο: όγκος ≥ 1,5x (A), 1,2–1,5x (B)· καθοδικό: όγκος όχι κρίσιμος
  - σύγκλιση ≥ 5/6 (A), 4/6 (B)
  - είσοδος ΜΟΝΟ με limit στο retest του επιπέδου (3 μέρες, αλλιώς ακύρωση)
  - stop 1×ATR πέρα από το επίπεδο· στόχος = μετρούμενος (ύψος 20 κεριών) προσαρμοσμένος στην
    κοντινότερη αντίσταση/στήριξη (pivot)· όχι αν ο στόχος έχει ήδη επιτευχθεί
  - καθαρό R:R ≥ 2 (A) / 1,5–2 (B)· B = λείπει ακριβώς ένα κριτήριο
  - γεγονότα: όχι είσοδος αν Fed/NFP/CPI πέφτει την επόμενη μέρα· γεγονός μέσα στο κράτημα = μισό μέγεθος
  - earnings της μετοχής μέσα σε 7 μέρες: όχι
  - χρονικό stop 4 κεριά
trade3: οι κανόνες του t3.py + ιστορικά earnings (21 μέρες) + γεγονότα + trailing EMA20 μετά το TP1.
trade2: replay του t2.py σε 5′ κεριά των τελευταίων ~60 ημερών (όσα δίνει το Yahoo).
"""
import csv
import datetime as dt
import json
import os
import sys
from collections import defaultdict
from multiprocessing import Pool
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan as S  # noqa: E402
import t2  # noqa: E402
import t3  # noqa: E402
from universe import GROUPS, asset_class, etoro_symbol  # noqa: E402

WIN = 300
NY = ZoneInfo('America/New_York')
DATA, BENCH, EARN = {}, {}, {}

# ---------------------------------------------------------------- ιστορικά γεγονότα
FOMC = ['2022-01-26', '2022-03-16', '2022-05-04', '2022-06-15', '2022-07-27', '2022-09-21', '2022-11-02',
        '2022-12-14', '2023-02-01', '2023-03-22', '2023-05-03', '2023-06-14', '2023-07-26', '2023-09-20',
        '2023-11-01', '2023-12-13', '2024-01-31', '2024-03-20', '2024-05-01', '2024-06-12', '2024-07-31',
        '2024-09-18', '2024-11-07', '2024-12-18', '2025-01-29', '2025-03-19', '2025-05-07', '2025-06-18',
        '2025-07-30', '2025-09-17', '2025-10-29', '2025-12-10', '2026-01-28', '2026-03-18', '2026-04-29',
        '2026-06-17', '2026-07-29', '2026-09-16', '2026-10-28', '2026-12-09']


def event_days():
    """{date: name}. Fed (ακριβείς), NFP (πρώτη Παρασκευή του μήνα), CPI (~2η Τετάρτη, προσέγγιση)."""
    ev = {dt.date.fromisoformat(d): 'Fed' for d in FOMC}
    for y in range(2021, 2027):
        for m in range(1, 13):
            d = dt.date(y, m, 1)
            fri = d + dt.timedelta(days=(4 - d.weekday()) % 7)
            ev.setdefault(fri, 'NFP')
            wed = d + dt.timedelta(days=(2 - d.weekday()) % 7 + 7)
            ev.setdefault(wed, 'CPI~')
    return ev


EVENTS = event_days()


def next_trading_day(d):
    n = d + dt.timedelta(days=1)
    while n.weekday() >= 5:
        n += dt.timedelta(days=1)
    return n


def event_flags(day, cls, hold_days):
    """(block, half): block αν γεγονός την επόμενη συνεδρίαση· half αν μέσα στο κράτημα."""
    if cls == 'jp':
        return False, False
    nd = next_trading_day(day)
    if nd in EVENTS:
        return True, False
    for k in range(2, hold_days + 3):
        if day + dt.timedelta(days=k) in EVENTS:
            return False, True
    return False, False


def earnings_near(sym, day, days):
    for d in EARN.get(sym, []):
        if 0 <= (d - day).days <= days:
            return True
    return False


def load_earnings_hist(syms):
    path = os.path.join(S.STATE, 'earnings_hist.json')
    cache = json.load(open(path)) if os.path.exists(path) else {}
    todo = [s for s in syms if s not in cache]
    if todo:
        import yfinance as yf
        from concurrent.futures import ThreadPoolExecutor

        def one(s):
            try:
                df = yf.Ticker(s).get_earnings_dates(limit=28)
                return s, sorted({i.date().isoformat() for i in df.index}) if df is not None else []
            except Exception:
                return s, None

        with ThreadPoolExecutor(8) as ex:
            for s, v in ex.map(one, todo):
                if v is not None:
                    cache[s] = v
        json.dump(cache, open(path, 'w'))
    return {k: [dt.date.fromisoformat(x) for x in v] for k, v in cache.items()}


# ---------------------------------------------------------------- trade1 αυστηρό
def weekly_trend(win):
    wk = t3.weekly(win)
    if len(wk) < 30:
        return 0
    wc = [w['c'] for w in wk]
    e20, e13 = S.ema(wc, 20), S.ema(wc, 13)
    e12, e26 = S.ema(wc, 12), S.ema(wc, 26)
    macd = [a - b for a, b in zip(e12, e26)]
    sig = S.ema(macd, 9)
    h = [m - s for m, s in zip(macd, sig)]
    up = wc[-1] > e20[-1] and e20[-1] > e20[-2]
    dn = wc[-1] < e20[-1] and e20[-1] < e20[-2]
    imp_up = e13[-1] > e13[-2] and h[-1] > h[-2]
    imp_dn = e13[-1] < e13[-2] and h[-1] < h[-2]
    if up and not imp_dn:
        return 1
    if dn and not imp_up:
        return -1
    return 0


def pivots(b, k=3):
    hs, ls = [], []
    for i in range(k, len(b) - k):
        if all(b[i]['h'] > b[i - j]['h'] and b[i]['h'] > b[i + j]['h'] for j in range(1, k + 1)):
            hs.append(b[i]['h'])
        if all(b[i]['l'] < b[i - j]['l'] and b[i]['l'] < b[i + j]['l'] for j in range(1, k + 1)):
            ls.append(b[i]['l'])
    return hs, ls


def strict_t1(sym, cls, win, a, dv):
    if cls not in ('fx', 'idx', 'cmd') and dv < 80e6:
        return []
    wt = weekly_trend(win)
    last, atr, prev = a['last'], a['atr'], win[-2]['c']
    out = []
    for side, lv in (('long', a['bull_lv']), ('short', a['bear_lv'])):
        if lv is None:
            continue
        sgn = 1 if side == 'long' else -1
        if wt == -sgn:
            continue  # ποτέ αντίθετα στην εβδομαδιαία τάση
        filt = min(0.01 * lv, 0.5 * atr)
        if sgn * (last - lv) < filt or sgn * (prev - lv) >= filt:
            continue  # όχι έγκυρο ή όχι φρέσκο κλείσιμο πέρα από το επίπεδο
        volx = a['vol_today'] / a['avgv'] if a['avgv'] > 1000 else None
        fails = []
        if wt == 0:
            fails.append('εβδομαδιαία τάση ουδέτερη')
        conv = a['bull'] if sgn > 0 else 6 - a['bull']
        if conv < 4:
            continue
        if conv == 4:
            fails.append('σύγκλιση 4/6')
        if sgn > 0 and volx is not None:
            if volx < 1.2:
                continue
            if volx < 1.5:
                fails.append('όγκος')
        entry = lv + sgn * 0.1 * atr
        sl = lv - sgn * 1.0 * atr
        height = a['h20'] - a['l20']
        target = lv + sgn * height
        if sgn * (last - target) >= 0:
            continue  # ο στόχος έχει ήδη επιτευχθεί
        hs, ls = pivots(win[-250:])
        walls = [h for h in hs if h > entry * 1.002] if sgn > 0 else [x for x in ls if x < entry * 0.998]
        if walls:
            wall = min(walls) if sgn > 0 else max(walls)
            if sgn * (wall - target) < 0:
                target = wall - sgn * 0.1 * atr
        risk, reward = abs(entry - sl), sgn * (target - entry)
        if reward <= 0:
            continue
        sp, on = S.COST_OVERRIDE.get(sym, S.COSTS[cls])
        cost = entry * (2 * sp + 4 * on) / 100
        net = (reward - cost) / (risk + cost)
        if net < 1.5:
            continue
        if net < 2:
            fails.append('R:R 1,5–2')
        if len(fails) > 1:
            continue
        out.append({'routine': 'trade1', 'grade': 'A' if not fails else 'B', 'side': side, 'entry': entry,
                    'sl': sl, 'tp': target, 'cost_r': cost / risk, 'net_rr': net, 'last': last,
                    'setup': a['pats'][0].split('(')[0].split(':')[0].strip()[:30] if a['pats'] else '-',
                    'fails': fails})
    return out


# ---------------------------------------------------------------- προσομοίωση
def sim_t1(sg, future):
    sgn = 1 if sg['side'] == 'long' else -1
    entry, sl, tp = sg['entry'], sg['sl'], sg['tp']
    risk = abs(entry - sl)
    fill = None
    for i in range(min(3, len(future))):
        b = future[i]
        o = b.get('o')
        if o is not None and sgn * (o - entry) <= 0:  # άνοιξε ήδη στο/πέρα από το limit
            fill = o
        elif b['l'] <= entry <= b['h']:
            fill = entry
        if fill is not None:
            break
    if fill is None:
        return {'status': 'unfilled', 'bars': 3}
    if sgn * (fill - sl) <= 0:
        return {'status': 'unfilled', 'bars': i + 1}
    R = lambda px: sgn * (px - fill) / risk  # noqa: E731
    for k, b in enumerate(future[i:]):
        adv, fav = (b['l'], b['h']) if sgn > 0 else (b['h'], b['l'])
        if sgn * (adv - sl) <= 0:
            return {'status': 'closed', 'r': R(sl) - sg['cost_r'], 'exit': 'SL', 'bars': i + k + 1}
        if sgn * (fav - tp) >= 0:
            return {'status': 'closed', 'r': R(tp) - sg['cost_r'], 'exit': 'TP', 'bars': i + k + 1}
        if k + 1 >= 4:
            return {'status': 'closed', 'r': R(b['c']) - sg['cost_r'], 'exit': 'χρόνος', 'bars': i + k + 1}
    return {'status': 'open'}


def sim_t3(sg, future, closes_before):
    """trade3 με TP1 (μισή), stop στην είσοδο, trailing: κλείσιμο πέρα από EMA20, TP2, χρονικά stops."""
    sgn = 1 if sg['side'] == 'long' else -1
    if not future:
        return {'status': 'open'}
    fill = future[0].get('o') or future[0]['c']
    sl, tp2 = sg['sl'], sg['tp']
    risk = abs(sg['entry'] - sl)
    if sgn * (fill - sl) <= 0:
        return {'status': 'unfilled', 'bars': 1}
    R = lambda px: sgn * (px - fill) / risk  # noqa: E731
    tp1 = fill + sgn * 2 * risk
    half, stop, best = False, sl, 0.0
    closes = list(closes_before[-60:])
    for k, b in enumerate(future):
        adv, fav = (b['l'], b['h']) if sgn > 0 else (b['h'], b['l'])
        if sgn * (adv - stop) <= 0:
            r = (1.0 + 0.5 * R(stop)) if half else R(stop)
            return {'status': 'closed', 'r': r - sg['cost_r'], 'exit': 'trailing/BE' if half else 'SL', 'bars': k + 1}
        if not half and sgn * (fav - tp1) >= 0:
            half, stop = True, fill
        if half and sgn * (fav - tp2) >= 0:
            return {'status': 'closed', 'r': 1.0 + 0.5 * R(tp2) - sg['cost_r'], 'exit': 'TP2', 'bars': k + 1}
        closes.append(b['c'])
        e20 = S.ema(closes, 20)[-1]
        if half and sgn * (b['c'] - e20) < 0:
            return {'status': 'closed', 'r': 1.0 + 0.5 * R(b['c']) - sg['cost_r'], 'exit': 'κλείσιμο πέρα από EMA20',
                    'bars': k + 1}
        best = max(best, R(fav))
        if (k + 1 >= 10 and best < 1 and not half) or k + 1 >= 20:
            r = (1.0 + 0.5 * R(b['c'])) if half else R(b['c'])
            return {'status': 'closed', 'r': r - sg['cost_r'], 'exit': 'χρόνος', 'bars': k + 1}
    return {'status': 'open'}


def bench_weekly(cls, day):
    ref = '^GDAXI' if cls == 'eu' else '^N225' if cls == 'jp' else 'SPY'
    b = BENCH.get(ref)
    if not b:
        return None
    return [w['c'] for w in t3.weekly([x for x in b if x['t'] <= day][-WIN:])]


def run_symbol(sym):
    d = DATA.get(sym)
    out = []
    if not d or not etoro_symbol(sym):
        return out
    bars, cls = d['bars'], asset_class(sym)
    nxt = {'trade1': 0, 'trade3': 0}
    for i in range(WIN, len(bars) - 1):
        win = bars[i - WIN + 1:i + 1]
        day = bars[i]['t']
        try:
            a = S.analyse(win)
        except Exception:
            continue
        dv = a['last'] * a['avgv'] * S.usd_factor(d['cur'])
        if i >= nxt['trade1'] and (a['bull_lv'] is not None or a['bear_lv'] is not None):
            for sg in strict_t1(sym, cls, win, a, dv):
                block, half = event_flags(day, cls, 4)
                if block or (cls in ('stock', 'eu', 'jp') and earnings_near(sym, day, 7)):
                    continue
                res = sim_t1(sg, bars[i + 1:])
                if res['status'] == 'open':
                    continue
                nxt['trade1'] = i + 1 + res.get('bars', 1)
                out.append(row(day, sym, cls, sg, res, half))
                break
        if i >= nxt['trade3'] and (cls in ('fx', 'idx', 'cmd') or dv >= 80e6):
            try:
                sigs = t3.evaluate(sym, cls, {'bars': win, 'cur': d['cur']}, a, bench_weekly(cls, day), None)
            except Exception:
                sigs = []
            for sg in sigs:
                block, _ = event_flags(day, cls, 1)
                if block or (cls in ('stock', 'eu', 'jp') and earnings_near(sym, day, 21)):
                    continue
                sg['setup'] = sg['pats'].split(':')[0].split('(')[0].strip()[:30]
                res = sim_t3(sg, bars[i + 1:], [x['c'] for x in win])
                if res['status'] == 'open':
                    continue
                nxt['trade3'] = i + 1 + res.get('bars', 1)
                out.append(row(day, sym, cls, sg, res, False))
                break
    return out


def row(day, sym, cls, sg, res, half):
    r = res.get('r')
    return {'date': day.isoformat(), 'routine': sg['routine'], 'grade': sg['grade'], 'side': sg['side'],
            'symbol': etoro_symbol(sym), 'class': cls, 'setup': sg.get('setup', '-'), 'status': res['status'],
            'r': '' if r is None else round(r, 3), 'r_sized': '' if r is None else round(r * (0.5 if half else 1), 3),
            'half_event': int(half), 'exit': res.get('exit', ''), 'bars': res.get('bars', 0),
            'net_rr': round(sg['net_rr'], 2), 'cost_r': round(sg['cost_r'], 3)}


# ---------------------------------------------------------------- trade2 replay
T2_STOCKS = ['AAPL', 'MSFT', 'NVDA', 'AMZN', 'GOOGL', 'META', 'TSLA', 'AVGO', 'AMD', 'NFLX', 'PLTR', 'COIN',
             'MU', 'SMCI', 'MSTR', 'HOOD', 'UBER', 'JPM', 'BA', 'INTC']


def replay_t2():
    import yfinance as yf
    syms = list(t2.CORE) + T2_STOCKS
    out = []
    try:
        df = yf.download(syms, period='60d', interval='5m', group_by='ticker', threads=True, progress=False,
                         auto_adjust=False, prepost=False)
    except Exception as e:
        print('t2 replay download error', e)
        return out
    for s in syms:
        cls = t2.CORE.get(s, 'stock')
        try:
            d = df[s].dropna(subset=['Close', 'High', 'Low'])
        except Exception:
            continue
        bars = [{'t': idx.to_pydatetime(), 'h': float(r['High']), 'l': float(r['Low']), 'c': float(r['Close']),
                 'v': float(r['Volume'] or 0)} for idx, r in d.iterrows()]
        if len(bars) < 200:
            continue
        # RVOL ημέρας για μετοχές: σωρευτικός όγκος μέχρι τώρα / μέσος σωρευτικός της ίδιας ώρας 10 ημερών
        by_day = defaultdict(list)
        for i, b in enumerate(bars):
            by_day[b['t'].date()].append(i)
        days = sorted(by_day)
        busy = {}
        for i in range(200, len(bars)):
            b = bars[i]
            now = b['t'] + dt.timedelta(minutes=5)
            day = b['t'].date()
            if busy.get(day, 0) >= 1:  # ένα trade ανά σύμβολο και ημέρα
                continue
            rv = None
            if cls == 'stock':
                pos = by_day[day].index(i)
                cum = sum(bars[j]['v'] for j in by_day[day][:pos + 1])
                prevs = [sum(bars[j]['v'] for j in by_day[pd][:pos + 1]) for pd in days if pd < day][-10:]
                rv = cum / (sum(prevs) / len(prevs)) if prevs and sum(prevs) > 0 else None
            if any(abs((now - t).total_seconds()) <= 900 for t in ev_times_near(now)):
                continue
            try:
                sigs = t2.evaluate(s, cls, bars[max(0, i - 400):i + 1], now.astimezone(dt.timezone.utc), rv)
            except Exception:
                continue
            for sg in sigs:
                after = [x for x in bars[i + 1:] if x['t'].date() == day]
                import sim
                res = sim.simulate_intraday(sg['side'], sg['entry'], sg['sl'], sg['tp'], sg['cost_r'], after)
                if not res:
                    continue
                busy[day] = busy.get(day, 0) + 1
                sg['setup'] = sg['pats'].split('(')[0].strip()[:30]
                out.append(row(day, s, cls, sg, res, False))
    return out


def ev_times_near(now):
    d = now.astimezone(NY).date()
    ts = []
    for k in (d, d + dt.timedelta(days=1)):
        name = EVENTS.get(k)
        if name == 'Fed':
            ts.append(dt.datetime(k.year, k.month, k.day, 14, 0, tzinfo=NY))
        elif name:
            ts.append(dt.datetime(k.year, k.month, k.day, 8, 30, tzinfo=NY))
    return ts


# ---------------------------------------------------------------- αναφορά
def stats(rows, key, col='r'):
    g = defaultdict(list)
    for r in rows:
        if r['status'] == 'closed' and r[col] != '':
            g[key(r)].append(float(r[col]))
    lines = ['| Ομάδα | Trades | Επιτυχία | Μέσο R | Σύνολο R |', '|---|---|---|---|---|']
    for k in sorted(g, key=str):
        rs = g[k]
        w = sum(1 for x in rs if x > 0)
        lines.append(f'| {k} | {len(rs)} | {w / len(rs) * 100:.0f}% | {sum(rs) / len(rs):+.2f} | {sum(rs):+.1f} |')
    return '\n'.join(lines)


def main():
    period = os.environ.get('BT_PERIOD', '5y')
    syms = [s for g in GROUPS.values() for s in g]
    data = S.download_all(syms, period=period)
    bench = {k: data[k]['bars'] for k in ('SPY', '^GDAXI', '^N225') if k in data}
    eq = [s for s in data if asset_class(s) in ('stock', 'eu', 'jp')]
    EARN.update(load_earnings_hist(eq))
    print('δεδομένα', len(data), '| earnings ιστορικό για', sum(1 for s in eq if EARN.get(s)), 'από', len(eq))
    DATA.update(data)
    BENCH.update(bench)
    with Pool(os.cpu_count() or 2) as p:
        parts = p.map(run_symbol, list(data), chunksize=4)
    rows = [r for part in parts for r in part]
    t2rows = replay_t2()
    rows += t2rows
    rows.sort(key=lambda r: (r['routine'], r['date']))
    with open(os.path.join(S.STATE, 'strict_trades.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ['date'])
        w.writeheader()
        w.writerows(rows)
    d13 = [r for r in rows if r['routine'] != 'trade2']
    first = min((r['date'] for r in d13), default='-')
    last = max((r['date'] for r in d13), default='-')
    months = max(1, (dt.date.fromisoformat(last) - dt.date.fromisoformat(first)).days / 30.4) if d13 else 1
    cnt = lambda rt, g: sum(1 for r in rows if r['routine'] == rt and r['grade'] == g and r['status'] == 'closed')  # noqa: E731
    unf = defaultdict(int)
    for r in rows:
        if r['status'] == 'unfilled':
            unf[r['routine']] += 1
    md = [f'# Backtest «trade123 με κανόνες» ({dt.date.today():%d/%m/%Y})', '',
          f'trade1/trade3: σήματα {first} έως {last} ({months:.0f} μήνες), {len(data)} σύμβολα. '
          f'trade2: replay 5′ των τελευταίων ~60 ημερών, {len(t2.CORE) + len(T2_STOCKS)} όργανα.',
          f"Εκτελεσμένα ανά μήνα: trade1 A {cnt('trade1', 'A') / months:.1f}, B {cnt('trade1', 'B') / months:.1f} | "
          f"trade3 A {cnt('trade3', 'A') / months:.1f}, B {cnt('trade3', 'B') / months:.1f}.",
          f"Limit που δεν γέμισαν: trade1 {unf['trade1']}, trade3 {unf['trade3']}.",
          'Κανόνες: βλ. αρχή του scanner/strict.py. Γεγονότα: Fed ακριβή, NFP πρώτη Παρασκευή, CPI προσέγγιση. '
          'Earnings από το Yahoo (ιστορικό ~6 ετών). Χωρίς ειδήσεις/X/TradingView (κρίση).', '',
          '## Ανά ρουτίνα και βαθμό', stats(rows, lambda r: f"{r['routine']} {r['grade']}"), '',
          '## Με μισό μέγεθος όταν υπάρχει γεγονός στο κράτημα (trade1)',
          stats([r for r in rows if r['routine'] == 'trade1'], lambda r: f"trade1 {r['grade']}", 'r_sized'), '',
          '## Ανά κατεύθυνση', stats(rows, lambda r: f"{r['routine']} {r['grade']} {r['side']}"), '',
          '## Ανά κατηγορία', stats(rows, lambda r: f"{r['routine']} {r['class']}"), '',
          '## Ανά setup', stats(rows, lambda r: f"{r['routine']} {r['setup']}"), '',
          '## Ανά έτος', stats(rows, lambda r: f"{r['routine']} {r['date'][:4]}"), '',
          '## Έξοδοι', stats(rows, lambda r: f"{r['routine']} {r['exit']}")]
    open(os.path.join(S.STATE, 'strict_backtest.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
