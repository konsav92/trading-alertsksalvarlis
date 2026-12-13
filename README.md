# trading-alertsksalvarlis

Αυτόματος σαρωτής **trade1** (swing < 1 εβδομάδα, ημερήσια κεριά) για τον Κώστα.

- Τρέχει στο GitHub Actions: καθημερινές κάθε 30 λεπτά 06:05–21:35 UTC, Σαββατοκύριακο μόνο crypto κάθε 3 ώρες.
- Σαρώνει ~680 σύμβολα του eToro (δείκτες, εμπορεύματα, FX, crypto, ETF, ΗΠΑ, Ευρώπη, Ιαπωνία) + Yahoo screeners.
- Λογική: patterns (BO20/BD20, double top/bottom, τρίγωνα/σφήνες/ορθογώνια με σπάσιμο) + σύγκλιση 6 δεικτών
  (EMA20, EMA20>EMA50, Elder Impulse, MACD, ±DI, OBV) + RSI14 + όγκος + extension, με τα φίλτρα A/B του trade1.
- Κόστος eToro (spread + overnight για 4 νύχτες) και **καθαρό R:R**: A ≥ 2, B ≥ 1,5.
- Ειδοποίηση στο iPhone μέσω **ntfy** (κανάλι στο `config.json`). Μία ειδοποίηση ανά σύμβολο/κατεύθυνση την ημέρα, ξανά μόνο αν γίνει B→A.
- Όλα τα σήματα γράφονται στο `state/signals.csv` (για τα εικονικά αποτελέσματα του journal).

**Μόνο δείκτες.** Δεν ελέγχει ειδήσεις, X ή γεγονότα. Earnings ΗΠΑ ελέγχονται μόνο αν υπάρχει secret `AV_KEY` (Alpha Vantage).
Τα επίπεδα (limit στο retest, SL 1,2×ATR, TP 3×ATR) είναι ενδεικτικά. Ανάλυση, όχι σύσταση· η εκτέλεση είναι χειροκίνητη.

Χειροκίνητο τρέξιμο: Actions → trade1 scan → Run workflow.
