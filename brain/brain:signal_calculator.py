"""
Signal Calculator - Brain Module

Calculates trading signals using multiple technical analysis strategies:
- SMA Crossover (trend following)
- RSI (momentum)
- MACD (trend + momentum)
- Volatility indicators

Combines signals into a unified score (0.0 to 1.0)
"""

import sys
import os
import pandas as pd
import numpy as np
import time

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from core.database import fetch_latest_prices, insert_signal, get_latest_signal

# ============================================================================
# TECHNICAL INDICATORS
# ============================================================================

def calculate_sma(prices, period):
    """Calculate Simple Moving Average."""
    if len(prices) < period:
        return None
    return np.mean(prices[-period:])

def calculate_ema(prices, period):
    """Calculate Exponential Moving Average."""
    if len(prices) < period:
        return None
    
    # Convert to pandas series for EMA calculation
    series = pd.Series(prices)
    # Using 'adjust=False' to match traditional EMA calculation
    ema = series.ewm(span=period, adjust=False).mean()
    return ema.iloc[-1]

def calculate_rsi(prices, period=14):
    """
    Calculate Relative Strength Index (RSI).
    Returns value between 0-100.
    """
    if len(prices) < period + 1:
        return None
    
    # Use pandas Series for vectorized calculation
    series = pd.Series(prices)
    
    # Calculate price changes
    deltas = series.diff().dropna()
    
    # Separate gains and losses
    gains = deltas.where(deltas > 0, 0)
    losses = deltas.where(deltas < 0, 0).abs()
    
    # Calculate average gains and losses using RMA (Wilder's smoothing)
    # Traditional RSI uses a modified moving average (RMA/SMMA)
    # Pandas EWM with adjust=False approximates RMA with span=period
    avg_gain = gains.ewm(com=period - 1, adjust=False).mean()
    avg_loss = losses.ewm(com=period - 1, adjust=False).mean()
    
    if avg_loss.iloc[-1] == 0:
        return 100.0  # No losses means maximum RSI
    
    rs = avg_gain.iloc[-1] / avg_loss.iloc[-1]
    rsi = 100 - (100 / (1 + rs))
    
    return rsi

def calculate_macd(prices, fast=12, slow=26, signal_period=9):
    """
    Calculate MACD (Moving Average Convergence Divergence).
    Returns: (macd_line, signal_line, histogram)
    """
    if len(prices) < slow + signal_period:
        return None, None, None
    
    series = pd.Series(prices)
    
    # Calculate EMAs
    ema_fast = series.ewm(span=fast, adjust=False).mean()
    ema_slow = series.ewm(span=slow, adjust=False).mean()
    
    # MACD line
    macd_line = ema_fast - ema_slow
    
    # Signal line (EMA of MACD)
    signal_line = macd_line.ewm(span=signal_period, adjust=False).mean()
    
    # Histogram
    histogram = macd_line - signal_line
    
    # Return latest values
    return macd_line.iloc[-1], signal_line.iloc[-1], histogram.iloc[-1]

def calculate_bollinger_bands(prices, period=20, std_dev=2):
    """Calculate Bollinger Bands."""
    if len(prices) < period:
        return None, None, None
    
    sma = calculate_sma(prices, period)
    std = np.std(prices[-period:])
    
    upper_band = sma + (std * std_dev)
    lower_band = sma - (std * std_dev)
    
    return upper_band, sma, lower_band

def calculate_atr(prices, period=14):
    """
    Calculate Average True Range (ATR) - volatility indicator.
    Note: Simplified version using price ranges for close-only data.
    """
    if len(prices) < period + 1:
        return None
    
    # True Range (TR) calculation for close-only data: |Current Close - Previous Close|
    # Note: Full ATR requires High/Low/Close data, but we use the change in close price 
    # as a proxy for volatility here.
    ranges = np.abs(np.diff(prices))
    
    if len(ranges) < period:
        return None
    
    # Calculate Average True Range (EMA smoothing for ATR is common)
    series = pd.Series(ranges)
    # Use RMA smoothing (like RSI/MACD)
    atr = series.ewm(com=period - 1, adjust=False).mean().iloc[-1]
    return atr

# ============================================================================
# STRATEGY SIGNALS
# ============================================================================

def sma_crossover_signal(prices):
    """
    SMA Crossover Strategy Signal.
    Returns signal value 0.0-1.0 based on relationship between short and long SMAs.
    1.0 = Strong Buy (Short > Long)
    0.0 = Strong Sell (Short < Long)
    """
    short_period = config.SMA_SHORT_PERIOD
    long_period = config.SMA_LONG_PERIOD
    
    if len(prices) < long_period:
        return 0.5, None, None  # Neutral if not enough data
    
    sma_short = calculate_sma(prices, short_period)
    sma_long = calculate_sma(prices, long_period)
    
    if sma_short is None or sma_long is None:
        return 0.5, None, None
    
    # Calculate signal based on distance between SMAs
    current_price = prices[-1]
    
    # Percentage difference between SMAs
    # Positive means bullish (short > long), negative means bearish
    diff_pct = (sma_short - sma_long) / current_price
    
    # Normalize diff_pct to the range [-1.0, 1.0] where max_diff is 1%
    max_diff = 0.01  
    normalized_diff = np.clip(diff_pct / max_diff, -1.0, 1.0)
    
    # Map [-1.0, 1.0] to [0.0, 1.0]
    signal = (normalized_diff + 1.0) / 2.0
    
    return signal, sma_short, sma_long

def rsi_signal(prices):
    """
    RSI Strategy Signal.
    RSI < 30: Oversold (buy signal, closer to 1.0)
    RSI > 70: Overbought (sell signal, closer to 0.0)
    """
    rsi = calculate_rsi(prices, period=14)
    
    if rsi is None:
        return 0.5, None
    
    if rsi <= 30:
        # Range 0 to 30 mapped to 1.0 to 0.5 (strong buy bias)
        signal = 1.0 - (rsi / 60.0) # 30 RSI -> 0.5, 0 RSI -> 1.0
    elif rsi >= 70:
        # Range 70 to 100 mapped to 0.5 to 0.0 (strong sell bias)
        signal = (100 - rsi) / 60.0 # 70 RSI -> 0.5, 100 RSI -> 0.0
    else:
        # Linear interpolation between 30-70 mapped to 0.5
        # 30 -> 0.5 + (0.5 * (30-30)/40) = 0.5
        # 70 -> 0.5 + (0.5 * (30-70)/40) = 0.5 + (-0.5) = 0.0 (too steep)
        
        # Simple neutral: 30-70 range is just 0.5
        signal = 0.5
    
    # A cleaner approach for 30-70 range:
    if 30 < rsi < 70:
        # Scale 30-70 to 1.0 to 0.0, then map 0.5 for neutral center
        # Rsi=30 -> 1.0, Rsi=70 -> 0.0
        # Linear map: (70 - rsi) / 40.0
        # We only apply a weak bias for non-extreme RSI
        if rsi < 50:
            signal = 0.5 + (50 - rsi) / 80.0 # 30 RSI -> 0.75
        else:
            signal = 0.5 - (rsi - 50) / 80.0 # 70 RSI -> 0.25
        
    signal = np.clip(signal, 0.0, 1.0)
    
    return signal, rsi

def macd_signal(prices):
    """
    MACD Strategy Signal.
    Positive Histogram: Bullish (closer to 1.0)
    Negative Histogram: Bearish (closer to 0.0)
    """
    macd_line, signal_line, histogram = calculate_macd(prices)
    
    if macd_line is None:
        return 0.5, None
    
    # Normalize histogram to signal
    current_price = prices[-1]
    histogram_pct = histogram / current_price
    
    # Scale to 0-1. max_histogram represents 0.5% difference
    max_histogram = 0.005  
    normalized = np.clip(histogram_pct / max_histogram, -1.0, 1.0)
    
    # Map [-1.0, 1.0] to [0.0, 1.0]
    signal = (normalized + 1.0) / 2.0
    
    return signal, histogram

def volatility_signal(prices):
    """
    Volatility-based signal component.
    Returns volatility percentage (ATR/Price) and raw ATR.
    """
    atr = calculate_atr(prices, period=14)
    
    if atr is None:
        return 0.0, None # 0.0 volatility if N/A
    
    current_price = prices[-1]
    # Volatility is ATR expressed as a percentage of the current price
    volatility_pct = atr / current_price
    
    return volatility_pct, atr

# ============================================================================
# REGIME DETECTION
# ============================================================================

def detect_regime(prices):
    """
    Detect market regime: 'bull', 'bear', 'sideways'.
    Based on trend (SMA slope) and volatility.
    """
    # Need sufficient data for a 50-period SMA
    if len(prices) < 60:
        return 'unknown'
    
    # 1. Trend component (50-period SMA slope)
    sma_50 = calculate_sma(prices, 50)
    # Check 10 periods ago to determine slope
    sma_50_old = calculate_sma(prices[-60:-10], 50)
    
    if sma_50 is None or sma_50_old is None:
        return 'unknown'
    
    trend_change = (sma_50 - sma_50_old) / sma_50_old
    
    # 2. Volatility component
    volatility_pct, _ = volatility_signal(prices)
    
    # Define thresholds
    trend_threshold = 0.015  # 1.5% change in SMA over the period
    volatility_threshold = 0.01 # 1% ATR/Price is high volatility
    
    # Classify regime
    if trend_change > trend_threshold:
        return 'bull'
    elif trend_change < -trend_threshold:
        return 'bear'
    elif volatility_pct < volatility_threshold:
        return 'range-bound' # Low volatility sideways
    else:
        return 'sideways' # Normal/high volatility sideways

# ============================================================================
# COMBINED SIGNAL
# ============================================================================

def generate_combined_signal(asset):
    """
    Generates a unified trading signal by combining multiple strategies.
    
    Returns: dict with signal components or None if insufficient data
    """
    # Fetch price data (limit to 100, assuming 50 is the longest period needed for SMA/Regime)
    data = fetch_latest_prices(asset, limit=100)
    
    # Ensure minimum required data (e.g., for the longest SMA or ATR)
    min_data_needed = max(config.SMA_LONG_PERIOD, 50)
    if len(data) < min_data_needed:
        print(f"⚠️  {asset}: Not enough data (need at least {min_data_needed}, have {len(data)})")
        return None
    
    # Prepare price array
    df = pd.DataFrame(data)
    df = df.sort_values(by='timestamp', ascending=True)
    prices = df['price'].values
    
    # Calculate individual signals
    sma_sig, sma_20, sma_50 = sma_crossover_signal(prices)
    rsi_sig, rsi = rsi_signal(prices)
    macd_sig, macd_hist = macd_signal(prices)
    volatility_pct, atr = volatility_signal(prices)
    
    # Detect regime
    regime = detect_regime(prices)
    
    # Combine signals with weights
    # Note: Using equal weights for simplicity now. Optimization is future work.
    weights = {
        'sma': 0.33,
        'rsi': 0.33,
        'macd': 0.34
    }
    
    combined_signal = (
        weights['sma'] * sma_sig +
        weights['rsi'] * rsi_sig +
        weights['macd'] * macd_sig
    )
    
    # Adjust confidence based on Volatility
    # High volatility (e.g., 2% ATR/Price) reduces confidence
    # 0.01 (1%) volatility -> 1.0 confidence
    # 0.03 (3%) volatility -> 0.5 confidence (max 50% reduction)
    max_vol_for_full_confidence = 0.01 
    max_vol_for_zero_confidence = 0.03 
    
    if volatility_pct <= max_vol_for_full_confidence:
        confidence_adjustment = 1.0
    elif volatility_pct >= max_vol_for_zero_confidence:
        confidence_adjustment = 0.5 # Floor confidence at 50% in extreme vol
    else:
        # Linear interpolation between 1.0 and 0.5 over the volatility range
        vol_range = max_vol_for_zero_confidence - max_vol_for_full_confidence
        vol_relative = volatility_pct - max_vol_for_full_confidence
        # Scale: 1.0 - (vol_relative / vol_range * 0.5)
        confidence_adjustment = 1.0 - (vol_relative / vol_range * 0.5)

    confidence = np.clip(confidence_adjustment, 0.5, 1.0)
    
    return {
        'signal_value': combined_signal,
        'confidence': confidence,
        'sma_20': sma_20,
        'sma_50': sma_50,
        'rsi': rsi,
        'macd': macd_hist,
        'volatility': volatility_pct,
        'regime': regime,
        'strategy': 'combined',
        'components': {
            'sma_signal': sma_sig,
            'rsi_signal': rsi_sig,
            'macd_signal': macd_sig
        }
    }

# ============================================================================
# MAIN UPDATE FUNCTION
# ============================================================================

def update_brain():
    """
    Main function to calculate and store signals for all assets.
    Called by the scheduler at regular intervals.
    """
    current_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
    print(f"\n{'='*60}")
    print(f"🧠 Brain Update Running - {current_time}")
    print(f"{'='*60}")
    
    # Get all tradeable assets
    stock_assets = [s for s in config.STOCK_SYMBOLS if config.STOCK_TRADING_ENABLED]
    crypto_assets = [s.replace('USDT', '') for s in config.CRYPTO_SYMBOLS if config.CRYPTO_TRADING_ENABLED]
    assets = stock_assets + crypto_assets
    
    for asset in assets:
        try:
            print(f"\n📊 Analyzing {asset}...")
            
            signal_data = generate_combined_signal(asset)
            
            if signal_data:
                # Store signal in database
                insert_signal(
                    asset=asset,
                    timestamp=int(time.time()),
                    signal_value=round(signal_data['signal_value'], 4),
                    strategy=signal_data['strategy'],
                    sma_20=round(signal_data['sma_20'], 4) if signal_data['sma_20'] else None,
                    sma_50=round(signal_data['sma_50'], 4) if signal_data['sma_50'] else None,
                    rsi=round(signal_data['rsi'], 2) if signal_data['rsi'] else None,
                    macd=round(signal_data['macd'], 4) if signal_data['macd'] else None,
                    volatility=round(signal_data['volatility'], 4) if signal_data['volatility'] else None,
                    regime=signal_data['regime'],
                    confidence=round(signal_data['confidence'], 4)
                )
                
                # Print summary
                signal_val = signal_data['signal_value']
                
                # Determine signal type
                if signal_val > 0.6:
                    signal_type = "🟢 BUY"
                elif signal_val < 0.4:
                    signal_type = "🔴 SELL"
                else:
                    signal_type = "⚪ NEUTRAL"
                
                print(f"   {signal_type} Signal: {signal_val:.4f} (Confidence: {signal_data['confidence']:.2f})")
                print(f"   Regime: {signal_data['regime']}")
                print(f"   RSI: {signal_data['rsi']:.1f}" if signal_data['rsi'] else "   RSI: N/A")
            
        except Exception as e:
            print(f"❌ Error analyzing {asset}: {e}")
            import traceback
            traceback.print_exc()
    
    print(f"\n{'='*60}\n")

# ============================================================================
# TESTING
# ============================================================================

if __name__ == '__main__':
    print("\n🧪 Testing Signal Calculator...")
    print("="*60)
    
    # Initialize database if needed
    from core.database import initialize_database
    initialize_database()
    
    # Run a test calculation
    update_brain()
    
    # Show stored signals
    print("\n📊 Checking stored signals...")
    test_assets = ['AAPL', 'BTC']
    for asset in test_assets:
        signal = get_latest_signal(asset)
        if signal:
            print(f"\n{asset}:")
            print(f"   Signal: {signal['signal_value']:.4f}")
            print(f"   Regime: {signal.get('regime', 'N/A')}")
            print(f"   Confidence: {signal.get('confidence', 0):.2f}")
            print(f"   RSI: {signal.get('rsi', 'N/A')}")
        else:
            print(f"\n{asset}: No signal data")
    
    print("\n" + "="*60)

