import ccxt
import pandas as pd

# public market data endpoint, no auth required
exchange=ccxt.binance()

# get data from the free api and save to 
ohlcv=exchange.fetch_ohlcv('BTC/USDT', timeframe='1h', limit=500)

df=pd.DataFrame(ohlcv, columns=['timestamps', 'open', 'high', 'lower', 'close', 'volume'])

df['timestamps']=pd.to_datetime(df['timestamps'], units='ms')

# we create a new column because kronos wants an 'amount'(turnover) column too
df['amount'] = df['volume'] * df['close']

print(df.shape)

df.tail()