"""
API Client Wrappers for Alpaca (Stocks) and Binance (Crypto)

Provides unified interface for:
- Fetching market data
- Placing orders
- Checking positions
- Account information
"""

import time
from datetime import datetime
import config

# ============================================================================
# ALPACA CLIENT (Stocks)
# ============================================================================

class AlpacaClient:
    """Wrapper for Alpaca API (Stock Trading)"""
    
    def __init__(self):
        """Initialize Alpaca client with configuration."""
        try:
            from alpaca.trading.client import TradingClient
            from alpaca.data import StockHistoricalDataClient
            from alpaca.trading.requests import MarketOrderRequest
            from alpaca.trading.enums import OrderSide, TimeInForce
            
            self.trading_client = TradingClient(
                config.ALPACA_API_KEY,
                config.ALPACA_SECRET_KEY,
                paper=config.PAPER_MODE
            )
            
            self.data_client = StockHistoricalDataClient(
                config.ALPACA_API_KEY,
                config.ALPACA_SECRET_KEY
            )
            
            self.MarketOrderRequest = MarketOrderRequest
            self.OrderSide = OrderSide
            self.TimeInForce = TimeInForce
            
            print("✅ Alpaca client initialized (Paper mode)" if config.PAPER_MODE else "✅ Alpaca client initialized (LIVE mode)")
            
        except ImportError:
            print("❌ alpaca-py not installed. Run: pip install alpaca-py")
            self.trading_client = None
            self.data_client = None
        except Exception as e:
            print(f"❌ Error initializing Alpaca client: {e}")
            self.trading_client = None
            self.data_client = None
    
    def is_connected(self):
        """Check if client is properly initialized."""
        return self.trading_client is not None
    
    def get_account(self):
        """Get account information."""
        if not self.is_connected():
            return None
        
        try:
            account = self.trading_client.get_account()
            return {
                'cash': float(account.cash),
                'portfolio_value': float(account.portfolio_value),
                'buying_power': float(account.buying_power),
                'equity': float(account.equity)
            }
        except Exception as e:
            print(f"❌ Error getting Alpaca account: {e}")
            return None
    
    def get_current_price(self, symbol):
        """
        Get current price for a symbol.
        Returns: dict with price and timestamp, or None
        """
        if not self.is_connected():
            return None
        
        try:
            from alpaca.data.requests import StockLatestQuoteRequest
            
            request = StockLatestQuoteRequest(symbol_or_symbols=symbol)
            quote = self.data_client.get_stock_latest_quote(request)[symbol]
            
            # Alpaca timestamp is datetime, converting to Unix for DB consistency
            timestamp_unix = int(quote.timestamp.timestamp())
            
            return {
                'price': float(quote.ask_price),
                'bid': float(quote.bid_price),
                'ask': float(quote.ask_price),
                'timestamp': timestamp_unix
            }
        except Exception as e:
            print(f"❌ Error getting price for {symbol}: {e}")
            return None
    
    def place_order(self, symbol, quantity, side='buy'):
        """
        Place a market order.
        
        Args:
            symbol: Stock ticker (e.g., 'AAPL')
            quantity: Number of shares
            side: 'buy' or 'sell'
        
        Returns: Order object or None
        """
        if not self.is_connected():
            print("❌ Cannot place order - client not connected")
            return None
        
        try:
            order_side = self.OrderSide.BUY if side.lower() == 'buy' else self.OrderSide.SELL
            
            order_data = self.MarketOrderRequest(
                symbol=symbol,
                qty=quantity,
                side=order_side,
                time_in_force=self.TimeInForce.DAY
            )
            
            order = self.trading_client.submit_order(order_data)
            
            print(f"✅ Order placed: {side.upper()} {quantity} {symbol}")
            
            return {
                'order_id': order.id,
                'symbol': order.symbol,
                'qty': float(order.qty),
                'side': order.side.value,
                'status': order.status.value,
                'filled_avg_price': float(order.filled_avg_price) if order.filled_avg_price else None
            }
            
        except Exception as e:
            print(f"❌ Error placing order for {symbol}: {e}")
            return None
    
    def get_position(self, symbol):
        """Get current position for a symbol."""
        if not self.is_connected():
            return None
        
        try:
            position = self.trading_client.get_open_position(symbol)
            return {
                'symbol': position.symbol,
                'qty': float(position.qty),
                'market_value': float(position.market_value),
                'avg_entry_price': float(position.avg_entry_price),
                'unrealized_pl': float(position.unrealized_pl),
                'unrealized_plpc': float(position.unrealized_plpc)
            }
        except Exception as e:
            # Position doesn't exist (API raises an exception)
            return None
    
    def get_all_positions(self):
        """Get all open positions."""
        if not self.is_connected():
            return []
        
        try:
            positions = self.trading_client.get_all_positions()
            return [
                {
                    'symbol': p.symbol,
                    'qty': float(p.qty),
                    'market_value': float(p.market_value),
                    'avg_entry_price': float(p.avg_entry_price),
                    'unrealized_pl': float(p.unrealized_pl)
                }
                for p in positions
            ]
        except Exception as e:
            print(f"❌ Error getting positions: {e}")
            return []

# ============================================================================
# BINANCE CLIENT (Crypto)
# ============================================================================

class BinanceClient:
    """Wrapper for Binance API (Crypto Trading)"""
    
    def __init__(self):
        """Initialize Binance client with configuration."""
        try:
            from binance.client import Client
            from binance.exceptions import BinanceAPIException
            
            if config.BINANCE_TESTNET:
                # Testnet URLs
                self.client = Client(
                    config.BINANCE_API_KEY,
                    config.BINANCE_SECRET_KEY,
                    testnet=True
                )
                print("✅ Binance client initialized (Testnet mode)")
            else:
                self.client = Client(
                    config.BINANCE_API_KEY,
                    config.BINANCE_SECRET_KEY
                )
                print("✅ Binance client initialized (LIVE mode)")
            
            self.BinanceAPIException = BinanceAPIException
            
        except ImportError:
            print("❌ python-binance not installed. Run: pip install python-binance")
            self.client = None
        except Exception as e:
            print(f"❌ Error initializing Binance client: {e}")
            self.client = None
    
    def is_connected(self):
        """Check if client is properly initialized."""
        return self.client is not None
    
    def get_account(self):
        """Get account information."""
        if not self.is_connected():
            return None
        
        try:
            account = self.client.get_account()
            
            # Calculate total balance in USDT
            total_usdt = 0.0
            balances = []
            
            for balance in account['balances']:
                free = float(balance['free'])
                locked = float(balance['locked'])
                total = free + locked
                
                if total > 0:
                    balances.append({
                        'asset': balance['asset'],
                        'free': free,
                        'locked': locked,
                        'total': total
                    })
                    
                    # Approximate USDT value (would need price conversion in real system)
                    if balance['asset'] == 'USDT':
                        total_usdt += total
            
            return {
                'balances': balances,
                'total_usdt_approximate': total_usdt,
                'can_trade': account['canTrade'],
                'can_withdraw': account['canWithdraw']
            }
            
        except Exception as e:
            print(f"❌ Error getting Binance account: {e}")
            return None
    
    def get_current_price(self, symbol):
        """
        Get current price for a symbol.
        
        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
        
        Returns: dict with price and timestamp, or None
        """
        if not self.is_connected():
            return None
        
        try:
            # Use Ticker price for speed/simplicity
            ticker = self.client.get_symbol_ticker(symbol=symbol)
            
            return {
                'price': float(ticker['price']),
                'symbol': ticker['symbol'],
                'timestamp': int(time.time()) # Use system time as ticker endpoint doesn't always provide timestamp
            }
        except Exception as e:
            print(f"❌ Error getting price for {symbol}: {e}")
            return None
    
    def place_order(self, symbol, quantity, side='buy', order_type='market'):
        """
        Place an order on Binance.
        
        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            quantity: Amount to trade
            side: 'buy' or 'sell'
            order_type: 'market' or 'limit'
        
        Returns: Order object or None
        """
        if not self.is_connected():
            print("❌ Cannot place order - client not connected")
            return None
        
        try:
            if order_type.lower() == 'market':
                if side.lower() == 'buy':
                    order = self.client.order_market_buy(
                        symbol=symbol,
                        quantity=quantity
                    )
                else:
                    order = self.client.order_market_sell(
                        symbol=symbol,
                        quantity=quantity
                    )
            else:
                print("❌ Only market orders supported currently")
                return None
            
            print(f"✅ Order placed: {side.upper()} {quantity} {symbol}")
            
            # Binance returns a different structure, adapting here
            return {
                'order_id': order['orderId'],
                'symbol': order['symbol'],
                'side': order['side'],
                'type': order['type'],
                'quantity': float(order['origQty']),
                'status': order['status'],
                'filled_qty': float(order.get('executedQty', 0)),
                'avg_price': float(order.get('cummulativeQuoteQty', 0)) / float(order.get('executedQty', 1)) if float(order.get('executedQty', 1)) > 0 else None
            }
            
        except Exception as e:
            print(f"❌ Error placing order for {symbol}: {e}")
            return None
    
    def get_balance(self, asset='USDT'):
        """Get balance for a specific asset."""
        if not self.is_connected():
            return None
        
        try:
            balance = self.client.get_asset_balance(asset=asset)
            return {
                'asset': balance['asset'],
                'free': float(balance['free']),
                'locked': float(balance['locked']),
                'total': float(balance['free']) + float(balance['locked'])
            }
        except Exception as e:
            print(f"❌ Error getting balance for {asset}: {e}")
            return None
    
    def get_open_orders(self, symbol=None):
        """Get all open orders."""
        if not self.is_connected():
            return []
        
        try:
            if symbol:
                orders = self.client.get_open_orders(symbol=symbol)
            else:
                orders = self.client.get_open_orders()
            
            return [
                {
                    'order_id': o['orderId'],
                    'symbol': o['symbol'],
                    'side': o['side'],
                    'price': float(o['price']),
                    'quantity': float(o['origQty']),
                    'status': o['status']
                }
                for o in orders
            ]
        except Exception as e:
            print(f"❌ Error getting open orders: {e}")
            return []

# ============================================================================
# FACTORY FUNCTIONS
# ============================================================================

def get_stock_client():
    """Returns an initialized Alpaca client."""
    return AlpacaClient()

def get_crypto_client():
    """Returns an initialized Binance client."""
    return BinanceClient()

# ============================================================================
# TESTING
# ============================================================================

if __name__ == '__main__':
    print("\n" + "="*60)
    print("Testing API Clients")
    print("="*60)
    
    # Test Alpaca
    print("\n📊 Testing Alpaca (Stocks)...")
    alpaca = get_stock_client()
    if alpaca.is_connected():
        account = alpaca.get_account()
        if account:
            print(f"   Portfolio Value: ${account['portfolio_value']:,.2f}")
        
        # Test current price for AAPL
        price = alpaca.get_current_price('AAPL')
        if price:
            print(f"   AAPL Price: ${price['price']:.2f} (Timestamp: {price['timestamp']})")
    
    # Test Binance
    print("\n₿ Testing Binance (Crypto)...")
    binance = get_crypto_client()
    if binance.is_connected():
        account = binance.get_account()
        if account:
            print(f"   Can Trade: {account['can_trade']}")
        
        # Test current price for BTCUSDT
        price = binance.get_current_price('BTCUSDT')
        if price:
            print(f"   BTC Price: ${price['price']:,.2f} (Timestamp: {price['timestamp']})")
    
    print("\n" + "="*60)

