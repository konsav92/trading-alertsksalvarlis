"""trade3: position 1–4 εβδομάδων (εβδομαδιαίο + ημερήσιο), κατά το skill trade3-position.

Setups: (1) pullback σε εβδομαδιαία τάση (Elder Triple Screen), (2) σπάσιμο βάσης 6–12
εβδομάδων, (3) φρέσκο ημερήσιο pattern στην κατεύθυνση της εβδομαδιαίας τάσης.
A: όλα τα κριτήρια + καθαρό R:R ≥ 3. B: λείπει ένα + καθαρό R:R ≥ 2.
"""
import datetime as dt

import scan as S

NIGHTS3 = 15  # ~3 εβδομάδες κράτημα για το κόστος overnight


def weekly(bars):
    """Ημερήσια → εβδομαδιαία κεριά (ISO εβδομάδα). Το τελευταίο μπορεί να είναι μερικό."""
    out, key = [], None
    for x in bars:
        d = x['t'] if isinstance(x['t'], dt.date) else dt.date.fromtimestamp(x['t'])
        k = d.isocalendar()[:2]
        if k != key:
            out.append({'t': d, 'h': x['h'], 'l': x['l'], 'c': x['c'], 'v': x['v'], 'days': 1})
            key = k
        else:
            w = out[-1]
            w['h'], w['l'], w['c'] = max(w['h'], x['h']), min(w['l'], x['l']), x['c']
            w['v'] += x['v']
            w['days'] += 1
    return out


def ret(c, n):
    return c[-1] / c[-1 - n] - 1 if len(c) > n else 0.0


def evaluate(sym, cls, d, a, bench, earn):
    """a = αποτέλεσμα του S.analyse στα ημερήσια. bench = εβδομαδιαία κλεισίματα δείκτη αναφοράς."""
    b = d['bars']
    wk = weekly(b)
    if len(wk) < 45:
        return []
    wc = [w['c'] for w in wk]
    we10, we20, we40 = S.ema(wc, 10), S.ema(wc, 20), S.ema(wc, 40)
    e12, e26 = S.ema(wc, 12), S.ema(wc, 26)
    macd = [p - q for p, q in zip(e12, e26)]
    sig = S.ema(macd, 9)
    hist = [m - s for m, s in zip(macd, sig)]
    wrsi = S.rsi(wc)
    w_up = wc[-1] > we20[-1] and we20[-1] > we20[-2] and hist[-1] > hist[-2]
    w_dn = wc[-1] < we20[-1] and we20[-1] < we20[-2] and hist[-1] < hist[-2]
    if not (w_up or w_dn):
        return []
    side = 'long' if w_up else 'short'
    sgn = 1 if w_up else -1

    c = [x['c'] for x in b]
    last, atr = a['last'], a['atr']
    e20d, e50d = S.ema(c, 20), S.ema(c, 50)
    d_ok = (e20d[-1] > e50d[-1]) if w_up else (e20d[-1] < e50d[-1])

    setups = []
    # (1) pullback στον ημερήσιο EMA20/50 με σκανδάλη σήμερα
    touch = any(min(abs(x['l'] - e) if w_up else abs(x['h'] - e) for e in (e20d[i], e50d[i])) <= 0.3 * atr
                for i, x in zip(range(len(b) - 3, len(b)), b[-3:]))
    rsi_d = a['rsi']
    rsi_pb = 40 <= rsi_d <= 52 if w_up else 48 <= rsi_d <= 60
    vols = [x['v'] for x in b]
    vol_dry = sum(vols[-4:-1]) / 3 < sum(vols[-21:-1]) / 20 if vols[-21] else True
    trig = (last > b[-2]['h']) if w_up else (last < b[-2]['l'])
    if touch and rsi_pb and trig:
        setups.append(('pullback σε εβδομαδιαία τάση', vol_dry, None))
    # (2) σπάσιμο βάσης 6–12 εβδομάδων
    for L in range(12, 5, -1):
        base = wk[-1 - L:-1]
        bh, bl = max(w['h'] for w in base), min(w['l'] for w in base)
        if (bh - bl) / bh <= 0.15:
            wv = wk[-1]['v'] * 5 / max(1, wk[-1]['days'])
            av = sum(w['v'] for w in wk[-11:-1]) / 10
            volx = wv / av if av else None
            if w_up and wc[-1] > bh and wc[-2] <= bh:
                setups.append((f'σπάσιμο βάσης {L} εβδ. ({bl:.5g}–{bh:.5g})',
                               volx is None or volx >= 1.3, bh + (bh - bl)))
            if w_dn and wc[-1] < bl and wc[-2] >= bl:
                setups.append((f'σπάσιμο βάσης {L} εβδ. προς τα κάτω ({bl:.5g}–{bh:.5g})',
                               volx is None or volx >= 1.3, bl - (bh - bl)))
            break
    # (3) φρέσκο ημερήσιο pattern στην κατεύθυνση της τάσης
    lv = a['bull_lv'] if w_up else a['bear_lv']
    if lv is not None:
        # μόνο «μεγάλα» patterns (double top/bottom, τρίγωνα, σφήνες, ορθογώνια), όχι σκέτο BO20/BD20
        pats = [p for p in a['pats'] if 'BO20' not in p and 'BD20' not in p and
                (('ΚΑΤΩ' not in p and 'top' not in p) if w_up else ('ΚΑΤΩ' in p or 'top' in p))]
        if pats:
            setups.append(('pattern: ' + '; '.join(pats), True, None))
    if not setups:
        return []

    name, vol_ok, measured = setups[0]
    # Κριτήρια A
    rs4 = ret(wc, 4) - ret(bench, 4) if bench else 0
    rs13 = ret(wc, 13) - ret(bench, 13) if bench else 0
    rs_ok = (rs4 > 0 and rs13 > 0) if w_up else (rs4 < 0 and rs13 < 0)
    ext_ok = abs(a['ext']) <= 2
    wrsi_ok = wrsi < 75 if w_up else wrsi > 25
    entry = last
    sl = entry - sgn * 2 * atr
    risk = abs(entry - sl)
    tp1 = entry + sgn * 2 * risk
    tp2 = entry + sgn * 4 * risk
    if measured is not None and sgn * (measured - entry) > 3 * risk:
        tp2 = measured
    # επόμενη αντίσταση/στήριξη: υψηλό/χαμηλό 52 εβδομάδων
    hi52, lo52 = max(w['h'] for w in wk[-52:]), min(w['l'] for w in wk[-52:])
    wall = hi52 if w_up else lo52
    if sgn * (wall - entry) > 1.5 * risk and sgn * (tp2 - wall) > 0:
        tp2 = wall
    sp, on = S.COST_OVERRIDE.get(sym, S.COSTS[cls])
    cost = entry * (2 * sp + NIGHTS3 * on) / 100
    net_rr = (abs(tp2 - entry) - cost) / (risk + cost)

    earn_txt = 'earnings: μη επαληθευμένο'
    earn_ok = True
    if earn is not None and cls in ('stock', 'etf', 'eu', 'jp'):
        ed = earn.get(sym)
        today = S.NOW.astimezone(S.ATH).date()
        if ed and 0 <= (ed - today).days <= 21:
            earn_ok = False
            earn_txt = f'earnings {ed:%d/%m} μέσα στο παράθυρο'
        else:
            earn_txt = f'earnings: {ed:%d/%m}' if ed else 'earnings: κανένα σε 3 μήνες'
    if not earn_ok:
        return []  # ποτέ κράτηση μέσα από earnings

    fails = [n for n, ok in (('ημερήσια τάση', d_ok), ('σχετική δύναμη', rs_ok), ('extension', ext_ok),
                             ('εβδ. RSI', wrsi_ok), ('όγκος', vol_ok)) if not ok]
    if not fails and net_rr >= 3:
        g = 'A'
    elif len(fails) <= 1 and net_rr >= 2:
        g = 'B'
        if not fails:
            fails = ['R:R < 3']
    else:
        return []
    return [{
        'routine': 'trade3', 'grade': g, 'side': side, 'sym': sym, 'cls': cls, 'last': last,
        'entry': entry, 'sl': sl, 'tp': tp2, 'tp1': tp1, 'cost_r': cost / risk, 'net_rr': net_rr,
        'fails': fails, 'pats': name, 'bull': a['bull'], 'rsi': rsi_d, 'volx': None, 'ext': a['ext'],
        'frac': 1.0, 'earn': earn_txt, 'conv': a['conv'],
        'extra': (f"Εβδ.: τιμή {'>' if w_up else '<'} EMA20 ({we20[-1]:.5g}), MACD-hist {'↑' if w_up else '↓'}, "
                  f"RSI {wrsi:.0f} | RS 4εβδ {rs4 * 100:+.1f}%, 13εβδ {rs13 * 100:+.1f}%\n"
                  f"TP1 {S.fmt(tp1)} (2R, κλείσιμο μισής) | TP2 {S.fmt(tp2)} | χρονικό stop 10 συνεδριάσεις"),
    }]
