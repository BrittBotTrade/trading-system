"""
Configuration Management for Autonomous Trading System

SECURITY NOTICE:
- Add this file to .gitignore IMMEDIATELY
- Never commit API keys to GitHub
- Use environment variables in production
"""

import os

# ============================================================================
# API CREDENTIALS
# ============================================================================

# Alpaca (Stock Trading)
ALPACA_API_KEY = os.getenv('AK4I5SWTVDS3WMLZYG2Y4WUTXD')
ALPACA_SECRET_KEY = os.getenv('HohkEwfb9PYtQ1972Sz7KrVUh8y69jC6L3ugGKtPxYe5')
ALPACA_BASE_URL = os.getenv('https://api.alpaca.markets')
# For live trading: 'https://api.alpaca.markets'

# Binance (Crypto Trading)
BINANCE_API_KEY = os.getenv('арОрYpGjdрRscqЗlА1jtBwQQk41c00ZhAZpAхmDfUDgoN 6tkq8МхТ3Xu9zjhjI4j')
BINANCE_SECRET_KEY = os.getenv('rbG5CHl19rXLtx0BUgV03tVETbFatdtBrqLewKEDi3zyK4WE HgsFvY8qyApPOxdD')
BINANCE_TESTNET = False  # Set to False for live trading

# ============================================================================
# TRADING CONFIGURATION
# ============================================================================

# Assets to trade
STOCK_SYMBOLS = ['AAPL', 'MSFT', 'GOOGL', 'TSLA']
CRYPTO_SYMBOLS = ['BTCUSDT', 'ETHUSDT']

# Risk Management
MAX_POSITION_SIZE_PCT = 0.20  # Max 20% of capital per position
MAX_DAILY_LOSS_PCT = 0.05     # Stop trading if down 5% in a day
KELLY_FRACTION = 0.25         # Use 25% of Kelly criterion (conservative)

# Trading Hours (Stock market only)
STOCK_TRADING_ENABLED = True
CRYPTO_TRADING_ENABLED = True

# Paper Trading Mode (KEEP TRUE UNTIL FULLY TESTED)
PAPER_MODE = False

# ============================================================================
# STRATEGY PARAMETERS
# ============================================================================

# SMA Crossover Strategy
SMA_SHORT_PERIOD = 20
SMA_LONG_PERIOD = 50

# Turtle Breakout Strategy
TURTLE_ENTRY_PERIOD = 20      # Breakout period
TURTLE_EXIT_PERIOD = 10       # Exit period
TURTLE_ATR_PERIOD = 20        # ATR period for position sizing

# Signal Thresholds
BUY_SIGNAL_THRESHOLD = 0.75   # Signal must be > 0.75 to buy
SELL_SIGNAL_THRESHOLD = 0.25  # Signal must be < 0.25 to sell

# ============================================================================
# SYSTEM CONFIGURATION
# ============================================================================

# Database
DATABASE_FILE = 'trading_data.db'

# Scheduler Intervals (in seconds)
DATA_FEED_INTERVAL = 5        # Poll market data every 5 seconds
BRAIN_UPDATE_INTERVAL = 10    # Recalculate signals every 10 seconds
STOCK_ENGINE_INTERVAL = 30    # Execute stock trades every 30 seconds
CRYPTO_ENGINE_INTERVAL = 30   # Execute crypto trades every 30 seconds

# Logging
LOG_LEVEL = 'INFO'  # DEBUG, INFO, WARNING, ERROR
LOG_FILE = 'trading_system.log'

# Dashboard
DASHBOARD_PORT = 5000
DASHBOARD_DEBUG = False  # Set to False in production

# ============================================================================
# ADVANCED FEATURES (Future Implementation)
# ============================================================================

# Sentiment Analysis
SENTIMENT_ENABLED = False
TWITTER_API_KEY = os.getenv('TWITTER_API_KEY', '')

# Machine Learning
ML_ENABLED = False
MODEL_RETRAIN_INTERVAL = 86400  # Retrain models daily (in seconds)

# Backtesting
BACKTEST_START_DATE = '2023-01-01'
BACKTEST_END_DATE = '2024-12-31'

# ============================================================================
# VALIDATION
# ============================================================================

def validate_config():
    """Validates critical configuration settings."""
    errors = []
    
    # Check API keys
    if ALPACA_API_KEY == 'YOUR_ALPACA_KEY_HERE':
        errors.append("Alpaca API key not set")
    
    if BINANCE_API_KEY == 'YOUR_BINANCE_KEY_HERE':
        errors.append("Binance API key not set")
    
    # Check risk parameters
    if MAX_POSITION_SIZE_PCT > 0.5:
        errors.append("MAX_POSITION_SIZE_PCT too high (> 50%)")
    
    if KELLY_FRACTION > 1.0:
        errors.append("KELLY_FRACTION should be <= 1.0")
    
    # Check thresholds
    if BUY_SIGNAL_THRESHOLD <= SELL_SIGNAL_THRESHOLD:
        errors.append("BUY_SIGNAL_THRESHOLD must be > SELL_SIGNAL_THRESHOLD")
    
    if errors:
        print("â ï¸  Configuration Warnings:")
        for error in errors:
            print(f"   - {error}")
        
        if not PAPER_MODE:
            raise ValueError("Cannot run in live mode with configuration errors!")
    
    return len(errors) == 0

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def get_alpaca_config():
    """Returns Alpaca configuration dictionary."""
    return {
        'api_key': ALPACA_API_KEY,
        'secret_key': ALPACA_SECRET_KEY,
        'base_url': ALPACA_BASE_URL
    }

def get_binance_config():
    """Returns Binance configuration dictionary."""
    return {
        'api_key': BINANCE_API_KEY,
        'secret_key': BINANCE_SECRET_KEY,
        'testnet': BINANCE_TESTNET
    }

def is_trading_enabled():
    """Returns True if any trading is enabled."""
    return STOCK_TRADING_ENABLED or CRYPTO_TRADING_ENABLED

# Run validation on import
if __name__ == '__main__':
    print("Configuration Validation:")
    print("=" * 50)
    if validate_config():
        print("â Configuration is valid")
    else:
        print("â Configuration has errors")
    
    print(f"\nPaper Mode: {PAPER_MODE}")
    print(f"Stock Trading: {STOCK_TRADING_ENABLED}")
    print(f"Crypto Trading: {CRYPTO_TRADING_ENABLED}")