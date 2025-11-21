import ccxt
exchange = ccxt.binanceusdm()
exchange.load_markets()
print("Has fetchLiquidations:", exchange.has.get('fetchLiquidations'))
methods = [m for m in dir(exchange) if 'Force' in m]
print("Force methods:", methods)
fapi = [m for m in dir(exchange) if 'fapiPublicGet' in m]
print("fapiPublicGet methods:", fapi[:20])
