"""Λίστα συμβόλων (Yahoo) που σαρώνονται. Ίδια με τη βασική λίστα του scan-universe."""

IDX = ['ES=F', 'NQ=F', 'YM=F', 'RTY=F', '^GDAXI', '^FTSE', '^FCHI', '^STOXX50E', '^N225', '^HSI']
CMD = ['GC=F', 'SI=F', 'PL=F', 'HG=F', 'CL=F', 'BZ=F', 'NG=F']
FX = ['EURUSD=X', 'GBPUSD=X', 'USDJPY=X', 'AUDUSD=X', 'NZDUSD=X', 'USDCAD=X', 'USDCHF=X',
      'EURGBP=X', 'EURJPY=X', 'GBPJPY=X', 'AUDJPY=X', 'EURCHF=X']
CRYPTO = ['BTC-USD', 'ETH-USD', 'SOL-USD', 'XRP-USD', 'BNB-USD', 'DOGE-USD', 'ADA-USD', 'AVAX-USD',
          'LINK-USD', 'DOT-USD', 'TRX-USD', 'LTC-USD', 'BCH-USD', 'SHIB-USD', 'XLM-USD', 'ATOM-USD',
          'ETC-USD', 'FIL-USD', 'HBAR-USD', 'AAVE-USD', 'NEAR-USD', 'ICP-USD', 'UNI7083-USD',
          'SUI20947-USD', 'APT21794-USD', 'ARB11841-USD', 'OP-USD', 'INJ-USD', 'ALGO-USD', 'XTZ-USD']
ETF = ['SPY', 'QQQ', 'IWM', 'DIA', 'XLE', 'XLF', 'XLK', 'XLV', 'XLI', 'XLY', 'XLP', 'XLU', 'XLB', 'XLRE',
       'XLC', 'SMH', 'SOXX', 'XBI', 'KRE', 'GLD', 'SLV', 'USO', 'UNG', 'TLT', 'HYG', 'EEM', 'FXI', 'EWZ',
       'EWJ', 'ARKK', 'GDX', 'IBIT']
NDX = ['AAPL', 'MSFT', 'NVDA', 'AMZN', 'GOOGL', 'META', 'TSLA', 'AVGO', 'COST', 'NFLX', 'AMD', 'PEP', 'ADBE',
       'CSCO', 'TMUS', 'LIN', 'INTU', 'QCOM', 'TXN', 'AMGN', 'ISRG', 'CMCSA', 'HON', 'AMAT', 'BKNG', 'VRTX',
       'ADP', 'PANW', 'SBUX', 'GILD', 'ADI', 'MU', 'LRCX', 'MELI', 'REGN', 'KLAC', 'MDLZ', 'SNPS', 'CDNS',
       'PYPL', 'INTC', 'CRWD', 'ASML', 'CTAS', 'MAR', 'ORLY', 'CEG', 'ABNB', 'FTNT', 'MRVL', 'CSX', 'WDAY',
       'PCAR', 'ADSK', 'DASH', 'ROP', 'CPRT', 'NXPI', 'CHTR', 'PAYX', 'MNST', 'AEP', 'ODFL', 'FAST', 'KDP',
       'ROST', 'EA', 'KHC', 'BKR', 'VRSK', 'EXC', 'XEL', 'CTSH', 'GEHC', 'DDOG', 'TTWO', 'IDXX', 'ON', 'LULU',
       'ZS', 'CSGP', 'TEAM', 'DXCM', 'FANG', 'BIIB', 'CDW', 'WBD', 'MDB', 'GFS', 'ARM', 'PLTR', 'APP', 'SHOP',
       'AZN', 'TTD', 'MSTR', 'AXON']
SPX = ['BRK-B', 'JPM', 'V', 'MA', 'UNH', 'XOM', 'JNJ', 'PG', 'HD', 'MRK', 'ABBV', 'CVX', 'KO', 'WMT', 'BAC',
       'CRM', 'ORCL', 'ACN', 'MCD', 'ABT', 'TMO', 'DHR', 'WFC', 'DIS', 'PM', 'CAT', 'IBM', 'GE', 'NOW', 'VZ',
       'T', 'SPGI', 'GS', 'MS', 'AXP', 'BLK', 'RTX', 'NEE', 'LOW', 'UNP', 'UPS', 'DE', 'LMT', 'BA', 'SCHW',
       'C', 'PLD', 'SYK', 'ELV', 'CI', 'MDT', 'CB', 'MMC', 'SO', 'DUK', 'BMY', 'PFE', 'MO', 'TJX', 'ZTS',
       'NKE', 'ITW', 'EOG', 'COP', 'SLB', 'OXY', 'PSX', 'VLO', 'MPC', 'CVS', 'USB', 'PNC', 'TGT', 'GM', 'F',
       'UBER', 'HCA', 'BSX', 'APH', 'KKR', 'ANET', 'DELL', 'VRT', 'VST', 'NRG', 'FICO', 'LLY', 'NVO', 'TSM',
       'SAP', 'TM', 'SONY', 'BABA', 'PDD', 'JD', 'BIDU', 'UL', 'BP', 'SHEL', 'TTE', 'RIO', 'BHP', 'GOLD',
       'NEM', 'FCX', 'AA', 'CLF', 'MOS', 'CF', 'ADM', 'DOW', 'LYB', 'STT', 'BK', 'COF', 'MET', 'PRU', 'AIG',
       'PGR', 'TRV', 'ALL', 'ICE', 'CME', 'MCO', 'MSCI', 'SPOT', 'SNOW', 'NET', 'HOOD', 'COIN', 'SOFI',
       'RBLX', 'ROKU', 'DKNG', 'RCL', 'CCL', 'NCLH', 'DAL', 'UAL', 'AAL', 'LUV', 'EXPE', 'EBAY', 'ETSY',
       'PINS', 'SNAP', 'ZM', 'DOCU', 'OKTA', 'TWLO', 'PATH', 'AFRM', 'UPST', 'CVNA', 'CHWY', 'HPQ', 'HPE',
       'SMCI', 'WDC', 'STX', 'NTAP', 'KEYS', 'GLW', 'MPWR', 'TER', 'ENPH', 'FSLR', 'RIVN', 'LCID', 'NIO',
       'XPEV', 'LI', 'CRWV', 'NBIS', 'IREN', 'CIFR', 'IONQ', 'RGTI', 'OKLO', 'SMR', 'ASTS', 'RKLB', 'CELH',
       'ELF', 'HIMS', 'DUOL', 'FRO', 'DHT', 'PBF', 'CMG', 'YUM', 'DPZ', 'LVS', 'WYNN', 'MGM', 'HLT', 'GEV',
       'PWR', 'ETN', 'EMR', 'PH', 'GD', 'NOC', 'LHX', 'HII', 'TDG', 'HWM', 'CARR', 'JCI', 'TT', 'LEN', 'DHI',
       'PHM', 'NVR', 'AMT', 'EQIX', 'O', 'SPG', 'PSA', 'WELL', 'DLR', 'CCI', 'MRNA', 'ILMN', 'PODD', 'EW',
       'ALGN', 'HUM', 'CNC', 'MCK', 'COR', 'CAH', 'LH', 'DGX', 'A', 'WAT', 'MTD', 'IQV']
EU = ['SAP.DE', 'SIE.DE', 'ALV.DE', 'DTE.DE', 'RHM.DE', 'MBG.DE', 'BMW.DE', 'VOW3.DE', 'BAS.DE', 'BAYN.DE',
      'IFX.DE', 'DBK.DE', 'ADS.DE', 'AIR.PA', 'MC.PA', 'OR.PA', 'TTE.PA', 'SAN.PA', 'BNP.PA', 'RMS.PA',
      'SU.PA', 'KER.PA', 'NESN.SW', 'NOVN.SW', 'ROG.SW', 'UBSG.SW', 'SHEL.L', 'AZN.L', 'HSBA.L', 'BP.L',
      'ULVR.L', 'RIO.L', 'GSK.L', 'BARC.L', 'LLOY.L', 'NOVO-B.CO', 'ASML.AS', 'INGA.AS', 'ENEL.MI',
      'ISP.MI', 'UCG.MI', 'ITX.MC', 'SAN.MC', 'IBE.MC']
_JP = ('1332 1605 1721 1801 1802 1803 1808 1812 1925 1928 1963 2002 2269 2282 2413 2432 2501 2502 2503 '
       '2768 2801 2802 2871 2914 3086 3092 3099 3289 3382 3401 3402 3405 3407 3436 3659 3697 3861 3863 '
       '4004 4005 4021 4042 4043 4061 4063 4151 4183 4188 4208 4272 4452 4502 4503 4506 4507 4519 4523 '
       '4543 4568 4578 4631 4689 4704 4751 4755 4901 4902 4911 5019 5020 5101 5108 5201 5214 5232 5233 '
       '5301 5332 5333 5401 5406 5411 5541 5631 5703 5706 5707 5711 5713 5714 5801 5802 5803 5831 6098 '
       '6103 6113 6146 6178 6301 6302 6305 6326 6361 6367 6471 6472 6473 6479 6501 6503 6504 6506 6526 '
       '6594 6645 6701 6702 6723 6724 6752 6753 6758 6762 6857 6861 6902 6920 6952 6954 6971 6976 6981 '
       '7003 7004 7011 7012 7013 7186 7201 7202 7203 7211 7261 7267 7269 7270 7272 7731 7733 7741 7751 '
       '7752 7832 7911 7912 7951 7974 8001 8002 8015 8031 8035 8053 8058 8233 8252 8267 8304 8306 8308 '
       '8309 8316 8331 8354 8411 8591 8601 8604 8630 8697 8725 8750 8766 8795 8801 8802 8804 8830 9001 '
       '9005 9007 9008 9009 9020 9021 9022 9064 9101 9104 9107 9201 9202 9432 9433 9434 9503 9531 9532 '
       '9602 9735 9766 9983 9984')
JP = [c + '.T' for c in _JP.split()]

GROUPS = {'idx': IDX, 'cmd': CMD, 'fx': FX, 'crypto': CRYPTO, 'etf': ETF,
          'stock': NDX + SPX, 'eu': EU, 'jp': JP}


def asset_class(sym):
    for g, lst in GROUPS.items():
        if sym in lst:
            return g
    return 'stock'  # σύμβολα από τους screeners είναι μετοχές ΗΠΑ


# ---------------------------------------------------------------- eToro
# Επαληθευμένο στις 13/12/2026 με τη λίστα οργάνων του eToro (instrumentsmetadata).
ETORO_SPECIAL = {
    'ES=F': 'SPX500', 'NQ=F': 'NSDQ100', 'YM=F': 'DJ30', 'RTY=F': 'US2000', '^GDAXI': 'GER40',
    '^FTSE': 'UK100', '^FCHI': 'FRA40', '^STOXX50E': 'EUSTX50', '^N225': 'JPN225', '^HSI': 'HKG50',
    'GC=F': 'GOLD', 'SI=F': 'SILVER', 'PL=F': 'PLATINUM', 'CL=F': 'OIL', 'BZ=F': 'EuroOIL',
    'NG=F': 'NATGAS', 'SHIB-USD': 'SHIBxM', 'GOLD': 'B',
    'ADI': 'ADI.US', 'BP': 'BP.US', 'BSX': 'BSX.US', 'CLF': 'CLF.US', 'JD': 'JD.US', 'UL': 'UL.US',
}
# Δεν υπάρχουν στο eToro: τα σήματά τους δεν στέλνονται
NOT_ON_ETORO = {'HG=F', 'BK', 'MMC', 'ROG.SW', '3863.T', '4272.T', '4631.T', '5232.T', '5541.T',
                '5703.T', '5707.T', '6594.T', '7003.T', '^TNX', 'DX-Y.NYB'}


def etoro_symbol(sym):
    import re
    if sym in NOT_ON_ETORO:
        return None
    if sym in ETORO_SPECIAL:
        return ETORO_SPECIAL[sym]
    if sym.endswith('-USD'):
        return re.sub(r'\d+$', '', sym[:-4])
    if sym.endswith('=X'):
        return sym[:-2]
    s = sym.replace('.AS', '.NV').replace('.SW', '.ZU')
    if '.' not in s:
        s = s.replace('-', '.')
    return s.upper()


def etoro_url(sym):
    e = etoro_symbol(sym)
    return f'https://www.etoro.com/markets/{e.lower()}' if e else None
