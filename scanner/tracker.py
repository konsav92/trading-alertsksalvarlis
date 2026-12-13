"""Παρακολούθηση των σημάτων (εικονικά αποτελέσματα) και εβδομαδιαία αναφορά."""
import csv
import datetime as dt
import glob
import os
from zoneinfo import ZoneInfo

import sim
from universe import GROUPS, etoro_symbol

ATH = ZoneInfo('Europe/Athens')
RES_HEADER = ['key', 'time_athens', 'routine', 'grade', 'side', 'symbol', 'status', 'r', 'exit', 'bars']


def _reverse():
    m = {}
    for g in GROUPS.values():
        for s in g:
            e = etoro_symbol(s)
            if e:
                m.setdefault(e, s)
    return m


def _f(x):
    try:
        return float(str(x).replace(',', ''))
    except Exception:
        return None


def load_signals(state):
    rows = []
    for p in sorted(glob.glob(os.path.join(state, 'signals*.csv'))):
        with open(p, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r.get('routine') is None:  # πολύ παλιό format (μόνο trade1)
                    r['routine'] = 'trade1'
                rows.append(r)
    return rows


def load_results(state):
    p = os.path.join(state, 'results.csv')
    if not os.path.exists(p):
        return {}
    with open(p, encoding='utf-8') as f:
        return {r['key']: r for r in csv.DictReader(f)}


def update(state, data, now, fetch_5m=None):
    """data: {yahoo: {'bars': [...]}}. Ενημερώνει το results.csv για όσα σήματα δεν έχουν κλείσει."""
    rev = _reverse()
    res = load_results(state)
    t2_pending = []
    for r in load_signals(state):
        key = f"{r['time_athens']}|{r['routine']}|{r['symbol']}|{r['side']}"
        if key in res and res[key]['status'] in ('closed', 'unfilled'):
            continue
        y = r.get('yahoo') or rev.get(r['symbol']) or r['symbol']
        entry, sl, tp = _f(r['entry']), _f(r['sl']), _f(r['tp'])
        last, cost = _f(r['last']), _f(r['cost_r']) or 0.0
        if None in (entry, sl, tp, last):
            continue
        t_sig = dt.datetime.strptime(r['time_athens'], '%Y-%m-%d %H:%M').replace(tzinfo=ATH)
        if r['routine'] == 'trade2':
            t2_pending.append((key, r, y, entry, sl, tp, cost, t_sig))
            continue
        d = data.get(y)
        if not d:
            continue
        sig_day = t_sig.date()
        future = [b for b in d['bars'] if b['t'] > sig_day]
        out = sim.simulate(r['routine'], r['side'], entry, sl, tp, cost, last, future)
        if out:
            res[key] = {'key': key, 'time_athens': r['time_athens'], 'routine': r['routine'],
                        'grade': r['grade'], 'side': r['side'], 'symbol': r['symbol'], 'status': out['status'],
                        'r': '' if out.get('r') is None else f"{out['r']:.2f}", 'exit': out.get('exit', ''),
                        'bars': out.get('bars', '')}
    # trade2: αξιολόγηση μετά το τέλος της ημέρας του σήματος, με 5′ κεριά
    done_t2 = [p for p in t2_pending if now.astimezone(ATH).date() > p[7].date()
               or now.astimezone(ATH).hour >= 23]
    if done_t2 and fetch_5m:
        intr = fetch_5m(sorted({p[2] for p in done_t2}))
        for key, r, y, entry, sl, tp, cost, t_sig in done_t2:
            bars = intr.get(y, [])
            after = [b for b in bars if b['t'] > t_sig and b['t'].astimezone(ATH).date() == t_sig.date()]
            out = sim.simulate_intraday(r['side'], entry, sl, tp, cost, after)
            if out:
                res[key] = {'key': key, 'time_athens': r['time_athens'], 'routine': 'trade2',
                            'grade': r['grade'], 'side': r['side'], 'symbol': r['symbol'],
                            'status': out['status'], 'r': f"{out['r']:.2f}", 'exit': out.get('exit', ''),
                            'bars': out.get('bars', '')}
            elif (now - t_sig).days > 30:
                res[key] = {'key': key, 'time_athens': r['time_athens'], 'routine': 'trade2',
                            'grade': r['grade'], 'side': r['side'], 'symbol': r['symbol'],
                            'status': 'χωρίς δεδομένα', 'r': '', 'exit': '', 'bars': ''}
    with open(os.path.join(state, 'results.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=RES_HEADER)
        w.writeheader()
        for k in sorted(res):
            w.writerow({h: res[k].get(h, '') for h in RES_HEADER})
    return res


def summary(res, since=None):
    """Κείμενο σύνοψης ανά ρουτίνα/βαθμό για τα κλεισμένα σήματα (από την ημερομηνία since)."""
    groups = {}
    for r in res.values():
        if r['status'] != 'closed' or r['r'] == '':
            continue
        if since and r['time_athens'][:10] < since:
            continue
        groups.setdefault((r['routine'], r['grade']), []).append(float(r['r']))
    lines = []
    for (rt, g), rs in sorted(groups.items()):
        n = len(rs)
        wins = sum(1 for x in rs if x > 0)
        lines.append(f"{rt} {g}: {n} trades, επιτυχία {wins / n * 100:.0f}%, μέσο {sum(rs) / n:+.2f}R, "
                     f"σύνολο {sum(rs):+.1f}R")
    unf = sum(1 for r in res.values() if r['status'] == 'unfilled' and (not since or r['time_athens'][:10] >= since))
    opn = sum(1 for r in res.values() if r['status'] == 'open')
    lines.append(f'Δεν γέμισαν: {unf} | Ανοιχτά ακόμα: {opn}')
    return '\n'.join(lines) if groups else 'Κανένα κλεισμένο σήμα ακόμα.\n' + lines[-1]
