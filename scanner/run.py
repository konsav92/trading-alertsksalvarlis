"""Κεντρική σάρωση: trade1 (swing), trade3 (position), trade2 (intraday) → ειδοποιήσεις ntfy."""
import csv
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan as S  # noqa: E402
import events as EV  # noqa: E402
import t2  # noqa: E402
import t3  # noqa: E402
import tracker  # noqa: E402
from universe import GROUPS, asset_class, etoro_symbol, etoro_url  # noqa: E402

LABEL = {'trade1': 'trade1 · swing < 1 εβδομάδα',
         'trade2': 'trade2 · intraday, κλείσιμο ίδια μέρα',
         'trade3': 'trade3 · position 1–4 εβδομάδες'}
HEADER = ['time_athens', 'routine', 'grade', 'side', 'symbol', 'class', 'last', 'entry', 'sl', 'tp',
          'net_rr', 'cost_r', 'bull6', 'rsi', 'volx', 'setup', 'missing', 'earnings', 'yahoo', 'events']


def body_of(sg):
    vol_txt = 'n/a' if sg['volx'] is None else f"{sg['volx']:.1f}x"
    lines = [LABEL[sg['routine']],
             f"Τιμή {S.fmt(sg['last'])} | Είσοδος {S.fmt(sg['entry'])} | SL {S.fmt(sg['sl'])} | TP {S.fmt(sg['tp'])}",
             f"Καθαρό R:R {sg['net_rr']:.1f} | Κόστος {sg['cost_r']:.2f}R",
             f"Setup: {sg['pats']}"]
    if sg['conv']:
        conv = sg['bull'] if sg['side'] == 'long' else 6 - sg['bull']
        lines.append(f"Σύγκλιση {conv}/6: {sg['conv']}")
    rsi_lbl = 'RSI14(5m)' if sg['routine'] == 'trade2' else 'RSI14'
    lines.append(f"{rsi_lbl} {sg['rsi']:.0f} | Όγκος {vol_txt}"
                 + (f" | Ext {sg['ext']:.1f} ATR" if sg['routine'] != 'trade2' else '')
                 + (f" | {sg['earn']}" if sg['earn'] else ''))
    if sg.get('extra'):
        lines.append(sg['extra'])
    if sg['grade'] == 'B':
        lines.append(f"Λείπει: {', '.join(sg['fails'])} (μισό ρίσκο)")
    if sg['routine'] == 'trade1' and sg['frac'] is not None and sg['frac'] < 1:
        lines.append('Ενδοσυνεδριακό: θέλει επιβεβαίωση στο κλείσιμο.')
    if sg['routine'] == 'trade3':
        lines.append('Καλύτερα επιβεβαίωση με κλεισμένο ημερήσιο/εβδομαδιαίο κερί.')
    lines.append(f"Γράψε «{sg['routine']} {sg.get('display', sg['sym'])}» στο Claude για έλεγχο ειδήσεων/γεγονότων.")
    return '\n'.join(lines)


def main():
    os.makedirs(S.STATE, exist_ok=True)
    now = S.NOW
    ath = now.astimezone(S.ATH)
    scope = os.environ.get('SCOPE', 'all')
    if scope == 'crypto':
        syms = list(GROUPS['crypto']) + ['SPY']
    else:
        syms = [s for g in GROUPS.values() for s in g] + S.screeners()
    syms = list(dict.fromkeys(syms))
    data = S.download_all(syms)
    an = {}
    for s in syms:
        d = data.get(s)
        if not d:
            continue
        try:
            an[s] = S.analyse(d['bars'])
        except Exception as e:
            print('analyse error', s, e)
    fails = [s for s in syms if s not in an]
    earn = None
    if scope != 'crypto':
        eq = [s for s in an if asset_class(s) in ('stock', 'eu', 'jp')]
        try:
            earn = EV.load_earnings_yf(S.STATE, eq, now)
        except Exception as e:
            print('earnings yf error', e)
        av = S.load_earnings()
        if av:
            earn = {**(earn or {}), **av}

    def bench_for(s, cls):
        ref = '^GDAXI' if cls == 'eu' else '^N225' if cls == 'jp' else 'SPY'
        d = data.get(ref)
        return [w['c'] for w in t3.weekly(d['bars'])] if d else None

    sigs, rvol = [], {}
    for s, a in an.items():
        d, cls = data[s], asset_class(s)
        dv = a['last'] * a['avgv'] * S.usd_factor(d['cur'])
        frac = S.session_fraction(cls, a['last_ts'])
        if frac is not None and a['avgv'] > 0 and cls == 'stock' and dv > 1e8:
            rvol[s] = a['vol_today'] / frac / a['avgv']
        if scope == 'crypto' and cls != 'crypto':
            continue
        try:
            sigs += S.grade(s, cls, a, dv, frac, earn)
        except Exception as e:
            print('t1 error', s, e)
        if cls in ('fx', 'idx', 'cmd') or dv >= 80e6:
            try:
                sigs += t3.evaluate(s, cls, d, a, bench_for(s, cls), earn)
            except Exception as e:
                print('t3 error', s, e)

    # trade2: βασικά όργανα + 20 μετοχές ΗΠΑ με τον μεγαλύτερο σχετικό όγκο
    t2_syms = {s: c for s, c in t2.CORE.items() if scope != 'crypto' or c == 'crypto'}
    if scope != 'crypto':
        for s in sorted(rvol, key=rvol.get, reverse=True)[:20]:
            t2_syms.setdefault(s, 'stock')
    live = [s for s, c in t2_syms.items() if t2.market_open(s, c, now)[0]]
    intraday = t2.fetch_5m(live)
    for s in live:
        try:
            sigs += t2.evaluate(s, t2_syms[s], intraday.get(s, []), now, rvol.get(s))
        except Exception as e:
            print('t2 error', s, e)

    # αποφυγή διπλών ειδοποιήσεων
    npath = os.path.join(S.STATE, 'notified.json')
    seen = json.load(open(npath)) if os.path.exists(npath) else {}
    today = ath.strftime('%Y-%m-%d')
    cutoff = (now - dt.timedelta(days=10)).strftime('%Y-%m-%d')
    seen = {(k if k.count('|') == 3 else k.replace('|', '|trade1|', 1)): v
            for k, v in seen.items() if k[:10] >= cutoff}
    t2_today = sum(1 for k in seen if k.startswith(today) and '|trade2|' in k)
    new = []
    order = {'A': 0, 'B': 1}
    sigs = [x for x in sigs if etoro_symbol(x['sym'])]
    # φίλτρο γεγονότων-ρίσκου
    kept = []
    for x in sigs:
        block, note = EV.check(x['routine'], x['sym'], x['cls'], now)
        if block:
            continue
        x['events'] = note
        if note:
            x['extra'] = (x.get('extra') + '\n' if x.get('extra') else '') + note
        kept.append(x)
    sigs = kept
    for x in sigs:
        x['display'] = etoro_symbol(x['sym'])
    for sg in sorted(sigs, key=lambda x: (order[x['grade']], -x['net_rr'])):
        key = f"{today}|{sg['routine']}|{sg['sym']}|{sg['side']}"
        if key in seen and not (seen[key] == 'B' and sg['grade'] == 'A'):
            continue
        if sg['routine'] == 'trade2':
            if t2_today >= S.CONFIG.get('max_trade2_per_day', 6):
                continue
            t2_today += 1
        seen[key] = sg['grade']
        new.append(sg)

    log = os.path.join(S.STATE, 'signals.csv')
    if os.path.exists(log):
        with open(log, encoding='utf-8') as f:
            if f.readline().strip().split(',') != HEADER:
                os.rename(log, os.path.join(S.STATE, f"signals_old_{ath:%Y%m%d%H%M}.csv"))
    first = not os.path.exists(log)
    with open(log, 'a', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        if first:
            w.writerow(HEADER)
        for sg in new:
            w.writerow([ath.strftime('%Y-%m-%d %H:%M'), sg['routine'], sg['grade'], sg['side'],
                        sg.get('display', sg['sym']), sg['cls'], S.fmt(sg['last']), S.fmt(sg['entry']),
                        S.fmt(sg['sl']), S.fmt(sg['tp']), f"{sg['net_rr']:.2f}", f"{sg['cost_r']:.2f}",
                        '' if sg['bull'] is None else sg['bull'], f"{sg['rsi']:.0f}",
                        '' if sg['volx'] is None else f"{sg['volx']:.1f}", sg['pats'],
                        ','.join(sg['fails']), sg['earn'], sg['sym'], sg.get('events', '')])
    json.dump(seen, open(npath, 'w'), ensure_ascii=False, indent=0)

    # ειδοποιήσεις: κάθε A ξεχωριστά (trade2 και B αν push_b), τα υπόλοιπα σε μία σύνοψη
    cap = S.CONFIG.get('max_push_per_run', 5)
    push = [x for x in new if x['grade'] == 'A' or S.CONFIG.get('push_b', False)][:cap]
    # τα B δεν στέλνονται (μόνο καταγραφή στο signals.csv)· σύνοψη μόνο για A πέρα από το όριο
    rest = [x for x in new if x not in push and x['grade'] == 'A']
    def send(sg, prefix=''):
        arrow = 'LONG' if sg['side'] == 'long' else 'SHORT'
        url = etoro_url(sg['sym'])
        S.notify(f"{prefix}{sg['routine']} · {sg['grade']} {arrow} {sg.get('display', sg['sym'])}", body_of(sg),
                 prio=5 if sg['grade'] == 'A' else 3,
                 tags=['chart_with_upwards_trend' if sg['side'] == 'long' else 'chart_with_downwards_trend'],
                 actions=[{'action': 'view', 'label': 'Άνοιγμα στο eToro', 'url': url, 'clear': False}]
                 if url else None)

    for sg in push:
        send(sg)
    if os.environ.get('TEST_ALERT') == '1':
        pool = sorted(sigs, key=lambda x: (order[x['grade']], -x['net_rr']))
        if pool:
            send(pool[0], prefix='ΤΕΣΤ · ')
        else:
            S.notify('ΤΕΣΤ · κανένα σήμα αυτή τη στιγμή', 'Δοκιμή κουμπιού: ανοίγει το BTC στο eToro.', prio=3,
                     actions=[{'action': 'view', 'label': 'Άνοιγμα στο eToro', 'url': etoro_url('BTC-USD')}])
    if rest:
        S.notify(f'+{len(rest)} ακόμα A',
                 '\n'.join(f"{x['routine']} · {x['grade']} {x['side']} {x.get('display', x['sym'])} "
                           f"(R:R {x['net_rr']:.1f})" for x in rest[:30]), prio=2)

    cnt = {r: sum(1 for x in new if x['routine'] == r) for r in LABEL}
    summary = (f"{ath:%d/%m %H:%M} | {scope} | σύμβολα {len(syms)}, ΟΚ {len(an)}, αποτυχίες {len(fails)} | "
               f"intraday {len(live)} | σήματα {len(sigs)}, νέα: trade1 {cnt['trade1']}, "
               f"trade2 {cnt['trade2']}, trade3 {cnt['trade3']}")
    print(summary)
    if fails:
        print('FAILS:', ' '.join(fails[:80]))
    open(os.path.join(S.STATE, 'last_run.txt'), 'w', encoding='utf-8').write(
        summary + '\n' + ('FAILS: ' + ' '.join(fails) if fails else '') + '\n')
    # εικονικά αποτελέσματα των σημάτων
    try:
        res = tracker.update(S.STATE, data, now, fetch_5m=t2.fetch_5m)
    except Exception as e:
        print('tracker error', e)
        res = None
    wk_path = os.path.join(S.STATE, 'weekly.txt')
    wk_last = open(wk_path).read().strip() if os.path.exists(wk_path) else ''
    if res is not None and ath.weekday() == 6 and ath.hour >= 10 and wk_last != today \
            and os.environ.get('SCHEDULED') == '1':
        open(wk_path, 'w').write(today)
        since = (ath - dt.timedelta(days=7)).strftime('%Y-%m-%d')
        S.notify('Εβδομαδιαία αναφορά σημάτων',
                 'Τελευταίες 7 μέρες:\n' + tracker.summary(res, since) +
                 '\n\nΑπό την αρχή:\n' + tracker.summary(res), prio=3, tags=['bar_chart'])

    hb_path = os.path.join(S.STATE, 'heartbeat.txt')
    hb_last = open(hb_path).read().strip() if os.path.exists(hb_path) else ''
    morning = os.environ.get('SCHEDULED') == '1' and ath.hour >= S.CONFIG.get('heartbeat_hour', 7) \
        and hb_last != today
    if morning:
        open(hb_path, 'w').write(today)
    if os.environ.get('HEARTBEAT') == '1' or morning:
        left = EV.days_left(now)
        warn = f'\nΠΡΟΣΟΧΗ: το ημερολόγιο γεγονότων τελειώνει σε {left} μέρες, θέλει ανανέωση.' if left < 45 else ''
        S.notify('Σαρωτής trade1/2/3: λειτουργεί', summary + warn, prio=3, tags=['white_check_mark'])
    if len(an) < 0.5 * len(syms):
        S.notify('Σαρωτής: πρόβλημα δεδομένων',
                 f'Μόνο {len(an)}/{len(syms)} σύμβολα κατέβηκαν. Μάλλον μπλοκάρισμα Yahoo.', prio=3,
                 tags=['warning'])


if __name__ == '__main__':
    main()
