"""
Market Data Feeder

Polls real-time price data from Alpaca (stocks) and Binance (crypto)
and stores it in the database for analysis.
"""

import time
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from core.database import insert_price_data
from core.api_clients import get_stock_client, get_crypto_client

# ============================================================================
# INITIALIZE API CLIENTS
# ============================================================================

# These will be initialized on first use to avoid import-time failures
_stock_client = None
_crypto_client = None

def get_initialized_stock_client():
    """Lazy initialization of stock client."""
    global _stock_client
    if _stock_client is None and config.STOCK_TRADING_ENABLED:
        _stock_client = get_stock_client()
    return _stock_client

def get_initialized_crypto_client():
    """Lazy initialization of crypto client."""
    global _crypto_client
    if _crypto_client is None and config.CRYPTO_TRADING_ENABLED:
        _crypto_client = get_crypto_client()
    return _crypto_client

# ============================================================================
# PRICE FETCHING
# ============================================================================

def fetch_stock_prices():
    """
    Fetches current prices for all configured stock symbols.
    Uses Alpaca API.
    """
    if not config.STOCK_TRADING_ENABLED:
        return
    
    client = get_initialized_stock_client()
    if not client or not client.is_connected():
        print("⚠️  Stock client not available - skipping stock price fetch")
        return
    
    current_time = int(time.time())
    
    for symbol in config.STOCK_SYMBOLS:
        try:
            # Note: client.get_current_price returns a dict with 'price' and 'timestamp'
            price_data = client.get_current_price(symbol)
            
            if price_data:
                # Alpaca data client gives a timestamp, but we use the system time for the DB 
                # insertion here to match the polling time across all assets.
                insert_price_data(
                    asset=symbol,
                    timestamp=current_time,
                    price=price_data['price']
                )
                print(f"   ✅ {symbol}: ${price_data['price']:.2f}")
            else:
                print(f"   ⚠️  {symbol}: No price data available")
                
        except Exception as e:
            print(f"   ❌ {symbol}: Error fetching price - {e}")
            continue

def fetch_crypto_prices():
    """
    Fetches current prices for all configured crypto symbols.
    Uses Binance API.
    """
    if not config.CRYPTO_TRADING_ENABLED:
        return
    
    client = get_initialized_crypto_client()
    if not client or not client.is_connected():
        print("⚠️  Crypto client not available - skipping crypto price fetch")
        return
    
    current_time = int(time.time())
    
    for symbol in config.CRYPTO_SYMBOLS:
        try:
            price_data = client.get_current_price(symbol)
            
            if price_data:
                # Store with simplified symbol (BTC instead of BTCUSDT)
                asset_name = symbol.replace('USDT', '')
                
                insert_price_data(
                    asset=asset_name,
                    timestamp=current_time,
                    price=price_data['price']
                )
                print(f"   ✅ {asset_name}: ${price_data['price']:,.2f}")
            else:
                print(f"   ⚠️  {symbol}: No price data available")
                
        except Exception as e:
            print(f"   ❌ {symbol}: Error fetching price - {e}")
            continue

# ============================================================================
# MAIN EXECUTION
# ============================================================================

def fetch_and_store_data():
    """
    Main function to fetch and store all market data.
    Called by the scheduler at regular intervals.
    """
    current_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
    print(f"\n{'='*60}")
    print(f"📊 Data Feeder Running - {current_time}")
    print(f"{'='*60}")
    
    # Fetch stock prices
    if config.STOCK_TRADING_ENABLED:
        print("\n📈 Fetching Stock Prices...")
        try:
            fetch_stock_prices()
        except Exception as e:
            print(f"❌ Error in stock price fetch: {e}")
    
    # Fetch crypto prices
    if config.CRYPTO_TRADING_ENABLED:
        print("\n₿ Fetching Crypto Prices...")
        try:
            fetch_crypto_prices()
        except Exception as e:
            print(f"❌ Error in crypto price fetch: {e}")
    
    print(f"\n{'='*60}\n")

# ============================================================================
# TESTING
# ============================================================================

if __name__ == '__main__':
    print("\n🧪 Testing Price Feeder...")
    print("="*60)
    
    # Initialize database if needed
    from core.database import initialize_database
    initialize_database()
    
    # Run a test fetch
    fetch_and_store_data()
    
    # Show what was stored
    print("\n📊 Checking stored data...")
    from core.database import get_latest_price
    
    # Check a stock symbol and a crypto symbol defined in config
    test_assets = ['AAPL', 'BTC']
    for asset in test_assets:
        price_data = get_latest_price(asset)
        if price_data:
            timestamp_str = time.strftime('%Y-%m-%d %H:%M:%S', 
                                         time.localtime(price_data['timestamp']))
            print(f"   {asset}: ${price_data['price']:.2f} @ {timestamp_str}")
        else:
            print(f"   {asset}: No data stored (ensure asset is enabled in config)")
    
    print("\n" + "="*60)

