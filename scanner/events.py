"""Φίλτρο γεγονότων-ρίσκου (skill trade1-events) και earnings.

trade1: καμία είσοδος 24 ώρες πριν ή 4 ώρες μετά από σχετικό γεγονός· γεγονός μέσα στο κράτημα
        (έως 5 ημερολογιακές μέρες) → μισό μέγεθος, κλείσιμο ή breakeven πριν. Earnings της μετοχής
        μέσα στο κράτημα → απόρριψη.
trade3: καμία είσοδος 24 ώρες πριν ή 4 ώρες μετά· earnings σε 21 μέρες → απόρριψη (στο t3.py).
trade2: καμία νέα θέση 15′ πριν έως 15′ μετά από σχετικό γεγονός.
"""
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
_EV = json.load(open(os.path.join(HERE, 'events.json'), encoding='utf-8'))
NY, FRA, ATH = ZoneInfo('America/New_York'), ZoneInfo('Europe/Berlin'), ZoneInfo('Europe/Athens')


def _parse(lst, tz, group):
    out = []
    for t, name in lst:
        out.append((dt.datetime.strptime(t, '%Y-%m-%d %H:%M').replace(tzinfo=tz), name, group))
    return out


EVENTS = _parse(_EV['us'], NY, 'us') + _parse(_EV['ecb'], FRA, 'ecb')
EU_IDX = {'^GDAXI', '^FCHI', '^STOXX50E'}


def relevant(group, sym, cls):
    if group == 'us':
        return cls != 'jp'
    # ΕΚΤ: ευρωπαϊκά assets, δείκτες Ευρώπης, ζεύγη με EUR, χρυσός
    return cls == 'eu' or sym in EU_IDX or 'EUR' in sym or sym == 'GC=F'


def check(routine, sym, cls, now):
    """Επιστρέφει (block: bool, note: str)."""
    notes = []
    for t, name, group in EVENTS:
        if not relevant(group, sym, cls):
            continue
        d = (t - now).total_seconds() / 3600  # ώρες μέχρι το γεγονός
        when = t.astimezone(ATH).strftime('%a %d/%m %H:%M')
        if routine == 'trade2':
            if -0.25 <= d <= 0.25:
                return True, f'{name} {when}'
            continue
        if -4 <= d <= 24:
            return True, f'{name} {when}'
        horizon = 5 * 24 if routine == 'trade1' else 21 * 24
        if 24 < d <= horizon:
            notes.append(f'{name} {when}')
    if notes and routine == 'trade1':
        return False, 'Γεγονός: ' + ', '.join(notes[:3]) + ' → μισό μέγεθος, κλείσιμο ή breakeven πριν'
    if notes and routine == 'trade3':
        return False, 'Γεγονότα στο διάστημα: ' + ', '.join(notes[:4])
    return False, ''


def days_left(now):
    last = max(t for t, _, _ in EVENTS)
    return (last - now).days


# ---------------------------------------------------------------- earnings (yfinance, cache ημέρας)
def load_earnings_yf(state_dir, syms, now):
    """{yahoo_symbol: date του επόμενου earnings}. Ανανέωση μία φορά την ημέρα."""
    path = os.path.join(state_dir, 'earnings_yf.json')
    today = now.astimezone(ATH).strftime('%Y-%m-%d')
    cache = json.load(open(path)) if os.path.exists(path) else {}
    if cache.get('_date') != today:
        import yfinance as yf
        from concurrent.futures import ThreadPoolExecutor

        def one(s):
            try:
                cal = yf.Ticker(s).calendar
                ds = cal.get('Earnings Date') if isinstance(cal, dict) else None
                if ds:
                    d = min(ds)
                    return s, (d if isinstance(d, dt.date) else d.date()).isoformat()
            except Exception:
                pass
            return s, None

        with ThreadPoolExecutor(8) as ex:
            res = dict(ex.map(one, syms))
        cache = {'_date': today, **{k: v for k, v in res.items() if v}}
        json.dump(cache, open(path, 'w'), indent=0)
    return {k: dt.date.fromisoformat(v) for k, v in cache.items() if k != '_date'}
