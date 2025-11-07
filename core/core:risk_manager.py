"""
Risk Manager

Implements risk management strategies:
- Kelly Criterion position sizing
- Maximum position limits
- Daily loss limits
- Emergency stops
"""

import sys
import os
import numpy as np
import time

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from core.database import get_trade_statistics, get_db_connection

# ============================================================================
# POSITION SIZING
# ============================================================================

def kelly_criterion(win_rate, avg_win, avg_loss):
    """
    Calculate Kelly Criterion for position sizing.
    
    Formula: f* = (bp - q) / b
    where:
        b = odds (ratio of gain to loss)
        p = win probability
        q = 1 - p
    
    Returns: fraction of capital to risk (0-1)
    """
    if win_rate <= 0 or win_rate >= 1:
        # Avoid division by zero or nonsensical results
        return 0.0
    
    # We use absolute values for risk calculation
    abs_avg_loss = abs(avg_loss)
    if abs_avg_loss == 0:
        return 0.0
    
    # b = ratio of average win to average loss
    b = avg_win / abs_avg_loss
    
    # p = win probability, q = loss probability
    p = win_rate
    q = 1 - p
    
    # Kelly formula
    kelly = (b * p - q) / b
    
    # Apply fractional Kelly (more conservative) and clip to [0, MAX_KELLY_RISK]
    fractional_kelly = np.clip(kelly * config.KELLY_FRACTION, 0.0, config.MAX_KELLY_RISK)
    
    return max(0, fractional_kelly)

def calculate_position_size(asset, capital, current_price, signal_confidence=1.0):
    """
    Calculate optimal position size based on:
    - Kelly Criterion (from historical performance)
    - Signal confidence
    - Risk limits from config
    
    Returns: dict with position details
    """
    # Get historical performance stats
    stats = get_trade_statistics(asset=asset, days=30)
    
    # Set minimum sample size requirement for Kelly
    if stats and stats['total_trades'] >= 10:  
        kelly_fraction = kelly_criterion(
            stats['win_rate'],
            stats['avg_win'],
            abs(stats['avg_loss'])
        )
    else:
        # Default to conservative sizing if no history (e.g., 2% of capital)
        kelly_fraction = 0.02 * config.KELLY_FRACTION
    
    # Adjust for signal confidence (e.g., 80% confidence scales the risk down by 20%)
    adjusted_fraction = kelly_fraction * signal_confidence
    
    # Apply maximum position size limit from config
    max_fraction = config.MAX_POSITION_SIZE_PCT
    final_fraction = min(adjusted_fraction, max_fraction)
    
    # Calculate position value and quantity
    position_value = capital * final_fraction
    
    # Handle zero price case defensively
    if current_price <= 0:
        quantity = 0
    else:
        quantity = position_value / current_price
    
    return {
        'kelly_fraction': kelly_fraction,
        'adjusted_fraction': adjusted_fraction,
        'final_fraction': final_fraction,
        'position_value': position_value,
        'quantity': quantity,
        'capital': capital
    }

# ============================================================================
# STOP LOSS & TAKE PROFIT
# ============================================================================

def calculate_stop_loss(entry_price, side, atr=None, risk_pct=None):
    """
    Calculate stop loss price.
    
    Args:
        entry_price: The price at which the trade is entered.
        side: 'buy' for long, 'sell' for short.
        atr: Average True Range (optional, preferred method).
        risk_pct: Percentage-based stop (used if ATR is None).
    """
    if risk_pct is None:
        risk_pct = config.DEFAULT_RISK_PER_TRADE
        
    if atr and atr > 0:
        # ATR-based stop: 2x ATR is a common setting
        stop_distance = 2 * atr
    else:
        # Percentage-based stop
        stop_distance = entry_price * risk_pct
    
    if side.lower() == 'buy':
        # Long position: stop is below entry
        stop_loss = entry_price - stop_distance
    elif side.lower() == 'sell':
        # Short position: stop is above entry
        stop_loss = entry_price + stop_distance
    else:
        # Neutral/error
        return entry_price
    
    # Ensure stop loss is positive
    return round(max(0.01, stop_loss), 5) 

def calculate_take_profit(entry_price, side, stop_loss, reward_ratio=None):
    """
    Calculate take profit price based on risk/reward ratio.
    
    Default: 2:1 reward/risk ratio
    """
    if reward_ratio is None:
        reward_ratio = config.DEFAULT_REWARD_RISK_RATIO
        
    # Risk is the distance between entry and stop loss
    risk = abs(entry_price - stop_loss)
    reward = risk * reward_ratio
    
    if side.lower() == 'buy':
        # Long position: take profit is above entry
        take_profit = entry_price + reward
    elif side.lower() == 'sell':
        # Short position: take profit is below entry
        take_profit = entry_price - reward
    else:
        return entry_price
        
    # Ensure take profit is positive
    return round(max(0.01, take_profit), 5)

# ============================================================================
# RISK CHECKS
# ============================================================================

def check_daily_loss_limit(starting_capital):
    """
    Check if daily loss limit has been exceeded.
    
    Returns: (can_trade: bool, current_loss: float)
    """
    try:
        with get_db_connection() as conn:
            # Get today's date (assuming system_metrics tracks daily performance)
            today = time.strftime('%Y-%m-%d')
            
            # Retrieve today's realized PnL
            result = conn.execute("""
                SELECT total_pnl FROM system_metrics 
                WHERE date = ?
            """, (today,)).fetchone()
            
            today_pnl = result['total_pnl'] if result else 0.0
            
            # Check if loss exceeds limit
            if today_pnl < 0:
                loss_pct = abs(today_pnl) / starting_capital
                
                if loss_pct >= config.MAX_DAILY_LOSS_PCT:
                    return False, today_pnl
            
            return True, today_pnl
            
    except Exception as e:
        print(f"⚠️  Error checking daily loss limit: {e}")
        # Err on the side of caution if database check fails
        return False, 0.0

def check_position_limits(asset, proposed_position_value, account_value, current_positions):
    """
    Check if proposed position would violate limits (single asset and total exposure).
    
    Args:
        asset: Asset symbol
        proposed_position_value: Value of new position (e.g., $1000)
        account_value: Total account value (e.g., $10000)
        current_positions: List of existing positions from the broker/tracker
    
    Returns: (can_trade: bool, reason: str)
    """
    # 1. Check if asset already has an open position
    existing_position = next((p for p in current_positions if p['symbol'] == asset and p['status'] == 'open'), None)
    
    if existing_position:
        return False, f"Already have an open position in {asset}"
    
    # 2. Check total exposure
    # Use absolute value for market_value as it covers both long and short exposure
    total_exposure = sum(abs(p.get('market_value', 0)) for p in current_positions)
    total_exposure += proposed_position_value
    
    exposure_limit = account_value * config.MAX_TOTAL_EXPOSURE_PCT
    
    if total_exposure > exposure_limit:
        exposure_pct = total_exposure / account_value
        return False, f"Total exposure limit exceeded: {exposure_pct:.1%} > {config.MAX_TOTAL_EXPOSURE_PCT:.1%}"
    
    return True, "OK"

def should_close_position(current_price, pos):
    """
    Check if a position should be closed based on stop loss or take profit.
    
    Args:
        current_price: Latest price for the asset
        pos: Position data dictionary (must contain 'stop_loss', 'take_profit', 'side')
        
    Returns: (should_close: bool, reason: str)
    """
    stop_loss = pos['stop_loss']
    take_profit = pos['take_profit']
    side = pos['side'].lower()
    
    if side == 'buy':
        # Long position: price drops below SL or rises above TP
        if current_price <= stop_loss:
            return True, "stop_loss"
        elif current_price >= take_profit:
            return True, "take_profit"
    elif side == 'sell':
        # Short position: price rises above SL or drops below TP
        if current_price >= stop_loss:
            return True, "stop_loss"
        elif current_price <= take_profit:
            return True, "take_profit"
    
    return False, None

# ============================================================================
# EMERGENCY STOPS
# ============================================================================

class EmergencyStop:
    """
    Emergency stop mechanism to halt trading under extreme conditions.
    """
    
    def __init__(self):
        self.is_active = False
        self.reason = None
        self.activated_at = None
    
    def activate(self, reason):
        """Activate emergency stop."""
        if not self.is_active:
            self.is_active = True
            self.reason = reason
            self.activated_at = time.time()
            print(f"🚨 EMERGENCY STOP ACTIVATED: {reason}")
    
    def deactivate(self):
        """Deactivate emergency stop."""
        if self.is_active:
            self.is_active = False
            self.reason = None
            self.activated_at = None
            print("✅ Emergency stop deactivated")
    
    def check_conditions(self, starting_capital):
        """
        Check if emergency stop conditions are met. 
        This is typically called before every trade execution attempt.
        """
        if self.is_active:
            # If already active, don't re-check conditions unless auto-deactivation is implemented
            return 
            
        # 1. Check daily loss limit
        can_trade, loss = check_daily_loss_limit(starting_capital)
        if not can_trade:
            self.activate(f"Daily loss limit exceeded: ${loss:.2f}")
            return
        
        # 2. Check for extreme consecutive losses (Placeholder logic)
        # TODO: Implement a system to track consecutive losing trades
        
        # 3. Check for external API health issues (Placeholder logic)
        # if not is_broker_api_healthy():
        #     self.activate("Broker API connection failure.")
        
# Global emergency stop instance
emergency_stop = EmergencyStop()

# ============================================================================
# POSITION TRACKER (Simplified In-Memory Tracker)
# ============================================================================

class PositionTracker:
    """
    Tracks open positions and their P&L in real-time (in-memory simulation).
    In a real system, this would mirror the broker's portfolio.
    """
    
    def __init__(self):
        # {asset: {'entry_price': float, 'quantity': float, 'side': str, 'stop_loss': float, 'take_profit': float, 'market_value': float, 'status': 'open'}}
        self.positions = {}  
    
    def add_position(self, asset, entry_price, quantity, side, stop_loss, take_profit):
        """Add a new position to track."""
        self.positions[asset] = {
            'symbol': asset,
            'entry_price': entry_price,
            'quantity': quantity,
            'side': side,
            'stop_loss': stop_loss,
            'take_profit': take_profit,
            'entry_time': time.time(),
            'market_value': entry_price * quantity, # Initial value
            'status': 'open'
        }
        print(f"   ➕ POSITION ADDED: {asset} {quantity:.2f} @ ${entry_price:.2f}")
    
    def update_position(self, asset, current_price):
        """Update position with current price and check exit conditions."""
        if asset not in self.positions or self.positions[asset]['status'] != 'open':
            return None
        
        pos = self.positions[asset]
        pos['market_value'] = current_price * pos['quantity']
        
        # Calculate current P&L
        if pos['side'].lower() == 'buy':
            pnl = (current_price - pos['entry_price']) * pos['quantity']
        else: # 'sell' (short)
            pnl = (pos['entry_price'] - current_price) * pos['quantity']
        
        # Check if should close
        should_close, reason = should_close_position(current_price, pos)
        
        pos['pnl'] = pnl # Store PnL for reporting
        
        return {
            'pnl': pnl,
            'should_close': should_close,
            'close_reason': reason
        }
    
    def remove_position(self, asset):
        """Mark a position as closed."""
        if asset in self.positions:
            self.positions[asset]['status'] = 'closed'
            print(f"   ➖ POSITION CLOSED: {asset}")

# Global position tracker
position_tracker = PositionTracker()

# ============================================================================
# MASTER RISK CHECK FUNCTION
# ============================================================================

def can_execute_trade(asset, signal_value, signal_confidence, current_price, account_capital):
    """
    Master function to check if a trade can be executed.
    
    Args:
        asset: Asset symbol
        signal_value: Combined signal (0.0=Sell, 1.0=Buy, 0.5=Neutral)
        signal_confidence: Confidence score (0.0-1.0)
        current_price: Latest price
        account_capital: Current available cash capital (e.g., $10,000)
    
    Returns: (can_trade: bool, reason: str, position_size: dict)
    """
    # 1. Run emergency checks
    emergency_stop.check_conditions(account_capital)
    if emergency_stop.is_active:
        return False, f"Emergency stop active: {emergency_stop.reason}", None
    
    # 2. Determine trade direction based on signal
    side = None
    if signal_value >= config.BUY_SIGNAL_THRESHOLD:
        side = 'buy'
    elif signal_value <= config.SELL_SIGNAL_THRESHOLD:
        side = 'sell'
    else:
        return False, "Signal is neutral (within deadband)", None
        
    # 3. Calculate position size
    position_size = calculate_position_size(
        asset, account_capital, current_price, signal_confidence
    )
    
    # 4. Check position limits (using the global tracker for simulation)
    # Note: In a real system, current_positions would come from the broker API
    current_positions_list = list(position_tracker.positions.values())
    can_trade, reason = check_position_limits(
        asset, position_size['position_value'], account_capital, current_positions_list
    )
    
    if not can_trade:
        return False, reason, None
    
    # 5. Calculate trade parameters (SL/TP)
    # This requires volatility (ATR) from the signal calculator, which isn't 
    # available here directly. Placeholder for ATR integration:
    # We will assume ATR is 1% of the price for testing
    simulated_atr = current_price * 0.01 
    
    stop_loss = calculate_stop_loss(current_price, side, atr=simulated_atr)
    take_profit = calculate_take_profit(current_price, side, stop_loss)
    
    # Add SL/TP to the position size dict for the Executor
    position_size['side'] = side
    position_size['stop_loss'] = stop_loss
    position_size['take_profit'] = take_profit
    
    return True, "All checks passed", position_size

# ============================================================================
# TESTING
# ============================================================================

if __name__ == '__main__':
    print("\n🧪 Testing Risk Manager...")
    print("="*60)
    
    # Setup test variables
    CAPITAL = 10000.0
    TEST_ASSET = 'MSFT'
    TEST_PRICE = 350.0
    TEST_ATR = 3.5  # $3.50 volatility
    
    # --- Test Kelly and Sizing ---
    print("\n📊 Kelly Criterion & Sizing Test:")
    # Assume historical win rate of 55%, average gain $10, average loss $8
    kelly = kelly_criterion(win_rate=0.55, avg_win=10, avg_loss=-8)
    print(f"   Kelly fraction (55/8): {kelly:.2%}")
    
    pos_size = calculate_position_size(TEST_ASSET, CAPITAL, TEST_PRICE, signal_confidence=0.8)
    print(f"   Confidence 80%: {pos_size['adjusted_fraction']:.2%} of capital")
    print(f"   Value: ${pos_size['position_value']:.2f}, Quantity: {pos_size['quantity']:.2f}")
    
    # --- Test Stop Loss/Take Profit ---
    print("\n🎯 Stop Loss/Take Profit Test (Long):")
    entry = TEST_PRICE
    sl_buy = calculate_stop_loss(entry, side='buy', atr=TEST_ATR)
    tp_buy = calculate_take_profit(entry, side='buy', stop_loss=sl_buy, reward_ratio=2.0)
    risk_dollars = entry - sl_buy
    print(f"   Entry: ${entry}")
    print(f"   Stop Loss (2xATR): ${sl_buy:.2f} (Risk: ${risk_dollars:.2f})")
    print(f"   Take Profit (2R): ${tp_buy:.2f} (Reward: ${tp_buy - entry:.2f})")
    
    # --- Test Trade Execution Check ---
    print("\n⚙️  Master Trade Check Test:")
    
    # 1. Should succeed
    can_trade, reason, size_data = can_execute_trade(
        TEST_ASSET, signal_value=0.8, signal_confidence=0.9, current_price=TEST_PRICE, account_capital=CAPITAL
    )
    print(f"   Trade 1 (Strong Signal): {can_trade} - {reason}")
    if can_trade:
        print(f"     Side: {size_data['side']}, SL: ${size_data['stop_loss']:.2f}, TP: ${size_data['take_profit']:.2f}")

    # 2. Should fail (Neutral signal)
    can_trade, reason, _ = can_execute_trade(
        TEST_ASSET, signal_value=0.55, signal_confidence=0.9, current_price=TEST_PRICE, account_capital=CAPITAL
    )
    print(f"   Trade 2 (Neutral Signal): {can_trade} - {reason}")
    
    # 3. Simulate existing position (using in-memory tracker)
    if size_data:
        position_tracker.add_position(TEST_ASSET, TEST_PRICE, size_data['quantity'], 'buy', size_data['stop_loss'], size_data['take_profit'])
    
    can_trade, reason, _ = can_execute_trade(
        TEST_ASSET, signal_value=0.8, signal_confidence=0.9, current_price=TEST_PRICE, account_capital=CAPITAL
    )
    print(f"   Trade 3 (Existing Position): {can_trade} - {reason}")
    
    print("\n" + "="*60)

