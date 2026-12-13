"""Προσομοίωση εξέλιξης ενός σήματος σε ημερήσια κεριά (κοινή για backtest και παρακολούθηση).

Κανόνες:
- Είσοδος: αν η είσοδος ≈ τιμή του σήματος → στο άνοιγμα του επόμενου κεριού. Αλλιώς limit:
  γεμίζει αν μέσα σε 3 κεριά η τιμή αγγίξει την είσοδο.
- Αν στο ίδιο κερί αγγίζονται SL και TP, μετράει το SL (συντηρητικά).
- trade1: χρονικό stop 5 κεριά από την είσοδο → έξοδος στο κλείσιμο.
- trade3: TP1 στα 2R κλείνει τη μισή και πάει το stop στην είσοδο· TP2 για την άλλη μισή·
  αν σε 10 κεριά δεν έχει δει +1R → έξοδος· μέγιστη διάρκεια 20 κεριά.
- Το κόστος (cost_r) αφαιρείται από το αποτέλεσμα σε R.
Επιστρέφει dict {status: filled/unfilled/open, r, exit_date, bars} ή None αν δεν υπάρχουν δεδομένα.
"""


def simulate(routine, side, entry, sl, tp, cost_r, sig_price, future):
    """future: κεριά ΜΕΤΑ το κερί του σήματος [{t,o,h,l,c}]."""
    sgn = 1 if side == 'long' else -1
    risk = abs(entry - sl)
    if risk <= 0:
        return None
    market = abs(entry - sig_price) / sig_price < 1e-4
    i, fill = 0, None
    if market:
        if not future:
            return {'status': 'open', 'r': None, 'bars': 0}
        fill = future[0].get('o') or future[0]['c']
        entry_eff = fill
    else:
        for i in range(min(3, len(future))):
            b = future[i]
            if b['l'] <= entry <= b['h'] or (sgn > 0 and b['o'] is not None and b['o'] < entry) or \
                    (sgn < 0 and b['o'] is not None and b['o'] > entry):
                fill = entry if b['l'] <= entry <= b['h'] else b['o']
                break
        if fill is None:
            return {'status': 'unfilled' if len(future) >= 3 else 'open', 'r': 0.0 if len(future) >= 3 else None,
                    'bars': 0}
        entry_eff = fill
    if sgn * (entry_eff - sl) <= 0:  # άνοιξε πέρα από το SL: η εντολή δεν θα στεκόταν
        return {'status': 'unfilled', 'r': 0.0, 'bars': 0}
    R = lambda px: sgn * (px - entry_eff) / risk  # noqa: E731
    bars = future[i:]
    if routine == 'trade1':
        for k, b in enumerate(bars):
            lo, hi = (b['l'], b['h']) if sgn > 0 else (b['h'], b['l'])
            if sgn * (lo - sl) <= 0:
                return {'status': 'closed', 'r': R(sl) - cost_r, 'exit': 'SL', 'bars': k + 1, 'date': b['t']}
            if sgn * (hi - tp) >= 0:
                return {'status': 'closed', 'r': R(tp) - cost_r, 'exit': 'TP', 'bars': k + 1, 'date': b['t']}
            if k + 1 >= 5:
                return {'status': 'closed', 'r': R(b['c']) - cost_r, 'exit': 'χρόνος', 'bars': k + 1,
                        'date': b['t']}
        return {'status': 'open', 'r': None, 'bars': len(bars)}
    # trade3
    tp1 = entry_eff + sgn * 2 * risk
    half_done, stop, best = False, sl, 0.0
    for k, b in enumerate(bars):
        lo, hi = (b['l'], b['h']) if sgn > 0 else (b['h'], b['l'])
        if sgn * (lo - stop) <= 0:
            r = (1.0 + 0.5 * R(stop)) if half_done else R(stop)
            return {'status': 'closed', 'r': r - cost_r, 'exit': 'SL' if not half_done else 'BE μετά TP1',
                    'bars': k + 1, 'date': b['t']}
        if not half_done and sgn * (hi - tp1) >= 0:
            half_done, stop = True, entry_eff
        if half_done and sgn * (hi - tp) >= 0:
            return {'status': 'closed', 'r': 1.0 + 0.5 * R(tp) - cost_r, 'exit': 'TP2', 'bars': k + 1,
                    'date': b['t']}
        best = max(best, R(hi))
        if (k + 1 >= 10 and best < 1 and not half_done) or k + 1 >= 20:
            r = (1.0 + 0.5 * R(b['c'])) if half_done else R(b['c'])
            return {'status': 'closed', 'r': r - cost_r, 'exit': 'χρόνος', 'bars': k + 1, 'date': b['t']}
    return {'status': 'open', 'r': None, 'bars': len(bars)}


def simulate_intraday(side, entry, sl, tp, cost_r, bars_after):
    """trade2: 5′ κεριά μετά το σήμα, ίδια μέρα. Έξοδος στο τελευταίο κερί αν δεν πιαστεί τίποτα."""
    sgn = 1 if side == 'long' else -1
    risk = abs(entry - sl)
    if risk <= 0 or not bars_after:
        return None
    for k, b in enumerate(bars_after):
        lo, hi = (b['l'], b['h']) if sgn > 0 else (b['h'], b['l'])
        if sgn * (lo - sl) <= 0:
            return {'status': 'closed', 'r': -1 - cost_r, 'exit': 'SL', 'bars': k + 1}
        if sgn * (hi - tp) >= 0:
            return {'status': 'closed', 'r': sgn * (tp - entry) / risk - cost_r, 'exit': 'TP', 'bars': k + 1}
        if k + 1 >= 18:  # χρονικό stop 90′
            return {'status': 'closed', 'r': sgn * (b['c'] - entry) / risk - cost_r, 'exit': 'χρόνος 90′',
                    'bars': k + 1}
    b = bars_after[-1]
    return {'status': 'closed', 'r': sgn * (b['c'] - entry) / risk - cost_r, 'exit': 'κλείσιμο ημέρας',
            'bars': len(bars_after)}
