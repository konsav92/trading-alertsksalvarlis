"""Backtest των κανόνων A/B του σαρωτή (trade1, trade3) σε ιστορικό ημερήσιων κεριών.

Για κάθε σύμβολο και κάθε ημέρα: τρέχει ακριβώς τον ίδιο κώδικα με τον σαρωτή πάνω στα κεριά μέχρι
εκείνη τη μέρα (κλεισμένο κερί), και προσομοιώνει την εξέλιξη κάθε σήματος με το sim.py.
Περιορισμοί: χωρίς φίλτρο γεγονότων και earnings (δεν υπάρχει ιστορικό), λίστα συμβόλων σημερινή
(survivorship bias), τιμές Yahoo αντί για τιμές eToro, ένα σήμα τη φορά ανά σύμβολο/ρουτίνα.
"""
import csv
import datetime as dt
import os
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan as S  # noqa: E402
import sim  # noqa: E402
import t3  # noqa: E402
from universe import GROUPS, asset_class, etoro_symbol  # noqa: E402

WIN = 300
DATA, BENCH = {}, {}


def bench_weekly(cls, day):
    ref = '^GDAXI' if cls == 'eu' else '^N225' if cls == 'jp' else 'SPY'
    b = BENCH.get(ref)
    if not b:
        return None
    sub = [x for x in b if x['t'] <= day][-WIN:]
    return [w['c'] for w in t3.weekly(sub)]


def run_symbol(sym):
    d = DATA.get(sym)
    out = []
    if not d or not etoro_symbol(sym):
        return out
    bars, cls = d['bars'], asset_class(sym)
    nxt = {'trade1': 0, 'trade3': 0}
    for i in range(WIN, len(bars) - 1):
        win = bars[i - WIN + 1:i + 1]
        try:
            a = S.analyse(win)
        except Exception:
            continue
        dv = a['last'] * a['avgv'] * S.usd_factor(d['cur'])
        sigs = []
        if i >= nxt['trade1']:
            sigs += S.grade(sym, cls, a, dv, 1.0, None)
        if i >= nxt['trade3'] and (cls in ('fx', 'idx', 'cmd') or dv >= 80e6):
            try:
                sigs += t3.evaluate(sym, cls, {'bars': win, 'cur': d['cur']}, a,
                                    bench_weekly(cls, bars[i]['t']), None)
            except Exception:
                pass
        for sg in sigs:
            if i < nxt[sg['routine']]:
                continue
            res = sim.simulate(sg['routine'], sg['side'], sg['entry'], sg['sl'], sg['tp'], sg['cost_r'],
                               sg['last'], bars[i + 1:])
            if not res or res['status'] == 'open':
                continue
            nxt[sg['routine']] = i + 1 + max(1, res.get('bars', 1))
            out.append({'date': bars[i]['t'].isoformat(), 'routine': sg['routine'], 'grade': sg['grade'],
                        'side': sg['side'], 'symbol': etoro_symbol(sym), 'class': cls,
                        'setup': sg['pats'].split(':')[0].split('(')[0].strip()[:40],
                        'status': res['status'], 'r': round(res['r'], 3), 'exit': res.get('exit', ''),
                        'bars': res.get('bars', 0), 'net_rr': round(sg['net_rr'], 2),
                        'cost_r': round(sg['cost_r'], 3)})
    return out


def _init(data, bench):
    DATA.update(data)
    BENCH.update(bench)


def stats(rows, key):
    g = defaultdict(list)
    for r in rows:
        if r['status'] == 'closed':
            g[key(r)].append(r['r'])
    lines = ['| Ομάδα | Trades | Επιτυχία | Μέσο R | Σύνολο R | Μέσο κέρδος | Μέση ζημιά |',
             '|---|---|---|---|---|---|---|']
    for k in sorted(g, key=lambda x: str(x)):
        rs = g[k]
        w = [x for x in rs if x > 0]
        lo = [x for x in rs if x <= 0]
        lines.append(f"| {k} | {len(rs)} | {len(w) / len(rs) * 100:.0f}% | {sum(rs) / len(rs):+.2f} | "
                     f"{sum(rs):+.1f} | {(sum(w) / len(w)) if w else 0:+.2f} | {(sum(lo) / len(lo)) if lo else 0:+.2f} |")
    return '\n'.join(lines)


def main():
    period = os.environ.get('BT_PERIOD', '5y')
    syms = [s for g in GROUPS.values() for s in g]
    data = S.download_all(syms, period=period)
    bench = {k: data[k]['bars'] for k in ('SPY', '^GDAXI', '^N225') if k in data}
    print('δεδομένα για', len(data), 'σύμβολα')
    _init(data, bench)  # με fork οι workers κληρονομούν τα δεδομένα
    with Pool(os.cpu_count() or 2) as p:
        parts = p.map(run_symbol, list(data), chunksize=4)
    rows = [r for part in parts for r in part]
    rows.sort(key=lambda r: r['date'])
    os.makedirs(S.STATE, exist_ok=True)
    with open(os.path.join(S.STATE, 'backtest_trades.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ['date'])
        w.writeheader()
        w.writerows(rows)
    closed = [r for r in rows if r['status'] == 'closed']
    first = rows[0]['date'] if rows else '-'
    last = rows[-1]['date'] if rows else '-'
    months = max(1, (dt.date.fromisoformat(last) - dt.date.fromisoformat(first)).days / 30.4) if rows else 1
    unf = sum(1 for r in rows if r['status'] == 'unfilled')
    md = [f'# Backtest σαρωτή ({dt.date.today():%d/%m/%Y})', '',
          f'Περίοδος σημάτων: {first} έως {last} ({months:.0f} μήνες), {len(data)} σύμβολα, δεδομένα {period}.',
          f'Σήματα: {len(rows)} (κλεισμένα {len(closed)}, δεν γέμισαν {unf}).',
          f"A ανά μήνα: trade1 {sum(1 for r in rows if r['routine'] == 'trade1' and r['grade'] == 'A') / months:.1f}, "
          f"trade3 {sum(1 for r in rows if r['routine'] == 'trade3' and r['grade'] == 'A') / months:.1f}.",
          'R μετά τα κόστη του eToro. Χωρίς φίλτρο γεγονότων/earnings, σημερινή λίστα συμβόλων, τιμές Yahoo.', '',
          '## Ανά ρουτίνα και βαθμό', stats(rows, lambda r: f"{r['routine']} {r['grade']}"), '',
          '## Ανά ρουτίνα, βαθμό και κατεύθυνση', stats(rows, lambda r: f"{r['routine']} {r['grade']} {r['side']}"), '',
          '## Ανά ρουτίνα και κατηγορία asset', stats(rows, lambda r: f"{r['routine']} {r['class']}"), '',
          '## Ανά setup', stats(rows, lambda r: f"{r['routine']} {r['setup']}"), '',
          '## Ανά έτος', stats(rows, lambda r: f"{r['routine']} {r['grade']} {r['date'][:4]}"), '',
          '## Έξοδοι', stats(rows, lambda r: f"{r['routine']} {r['exit']}")]
    open(os.path.join(S.STATE, 'backtest.md'), 'w', encoding='utf-8').write('\n'.join(md) + '\n')
    print('\n'.join(md))


if __name__ == '__main__':
    main()
