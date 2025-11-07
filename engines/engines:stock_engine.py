"""
Stock Trading Engine

Executes stock trades based on signals from the brain,
with risk management and position tracking.
"""

import sys
import os
import time
import uuid
import traceback

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from core.database import (
    get_latest_signal, get_latest_price, insert_trade_action,
    create_trade_memory, close_trade_memory
)
from core.api_clients import get_stock_client
from core.risk_manager import (
    can_execute_trade, 
    position_tracker, 
    emergency_stop
)

# ============================================================================
# INITIALIZE CLIENT
# ============================================================================

_stock_client = None

def get_initialized_client():
    """Lazy initialization of stock client."""
    global _stock_client
    if _stock_client is None:
        _stock_client = get_stock_client()
    return _stock_client

# ============================================================================
# POSITION MANAGEMENT
# ============================================================================

def check_and_close_positions():
    """
    Check all *tracked* open positions and close if stop loss or take profit hit.
    
    This function uses the in-memory PositionTracker for SL/TP data, 
    and interacts with the broker client to execute the closing order.
    """
    client = get_initialized_client()
    if not client or not client.is_connected():
        return
    
    # Iterate over a copy of the tracked positions to allow safe removal
    tracked_assets = list(position_tracker.positions.keys()) 
    
    for asset in tracked_assets:
        try:
            entry_data = position_tracker.positions.get(asset)
            if not entry_data or entry_data.get('status') != 'open':
                continue
                
            # Get current price
            price_data = get_latest_price(asset)
            if not price_data:
                print(f"   ⚠️  {asset}: No price data to check closure.")
                continue
            
            current_price = price_data['price']
            
            # Update position tracker with current data and check exit conditions
            update = position_tracker.update_position(asset, current_price)
            
            if update and update['should_close']:
                close_reason = update['close_reason']
                print(f"\n🎯 Closing position {asset}: {close_reason}")
                
                # Determine closing side (assuming only long trades are opened for now)
                # If side is 'buy' (long), we 'sell' to close.
                close_side = 'sell' 
                
                # Close the position via API
                order_result = client.place_order(
                    symbol=asset,
                    quantity=entry_data['quantity'], # Use the tracked quantity
                    side=close_side
                )
                
                if order_result:
                    pnl = update['pnl']
                    pnl_pct = (pnl / (entry_data['entry_price'] * entry_data['quantity'])) * 100
                    outcome = 'win' if pnl > 0 else ('loss' if pnl < 0 else 'breakeven')
                    
                    # Log the exit
                    insert_trade_action(
                        trade_id=entry_data['trade_id'], # Use original entry ID
                        asset=asset,
                        timestamp=int(time.time()),
                        action=close_side.upper(),
                        quantity=entry_data['quantity'],
                        price=current_price,
                        status='executed'
                    )
                    
                    # Finalize trade memory
                    close_trade_memory(
                        trade_id=entry_data['trade_id'],
                        exit_timestamp=int(time.time()),
                        exit_price=current_price,
                        pnl=pnl,
                        pnl_pct=pnl_pct,
                        outcome=outcome,
                        exit_reason=close_reason
                    )
                    
                    # Remove from tracker
                    position_tracker.remove_position(asset)
                    
                    print(f"   ✅ Position closed: P&L ${pnl:.2f} ({pnl_pct:.2f}%) by {close_reason}")

        except Exception as e:
            print(f"❌ Error checking/closing position for {asset}: {e}")
            traceback.print_exc()


# ============================================================================
# TRADE EXECUTION
# ============================================================================

def execute_stock_trade(asset, signal_data, capital):
    """
    Execute a stock trade based on signal and risk management checks.
    
    Args:
        asset: Stock symbol
        signal_data: Dictionary with signal information
        capital: Available capital (buying power)
    """
    signal_value = signal_data['signal_value']
    confidence = signal_data.get('confidence', 1.0)
    
    # 1. Get current price
    price_data = get_latest_price(asset)
    if not price_data:
        print(f"   ⚠️  {asset}: No price data available")
        return
    
    current_price = price_data['price']
    
    # 2. Determine action (based on signal values which are also checked in can_execute_trade)
    if signal_value >= config.BUY_SIGNAL_THRESHOLD:
        action = 'BUY'
    elif signal_value <= config.SELL_SIGNAL_THRESHOLD:
        action = 'SELL'
    else:
        print(f"   ⏸️  {asset}: Signal {signal_value:.4f} is neutral")
        return

    # 3. Check risk and calculate sizing/SL/TP (Core Risk Manager Call)
    can_trade, reason, position_data = can_execute_trade(
        asset, signal_value, confidence, current_price, capital
    )
    
    if not can_trade:
        print(f"   ⛔ {asset}: Cannot trade - {reason}")
        return
    
    # For a simple stock engine, we only handle long BUY orders
    if action == 'SELL':
        print(f"   ⏸️  {asset}: SELL signal received, but shorting is disabled.")
        return
    
    # 4. Prepare Order Parameters
    client = get_initialized_client()
    if not client or not client.is_connected():
        print(f"   ❌ {asset}: Client not connected")
        return
    
    # Use the calculated risk management values
    quantity = int(position_data['quantity'])
    stop_loss = position_data['stop_loss']
    take_profit = position_data['take_profit']
    
    if quantity < 1:
        print(f"   ⚠️  {asset}: Position size too small (Value: ${position_data['position_value']:.2f})")
        return
    
    try:
        # 5. Place the Market Order
        order_result = client.place_order(
            symbol=asset,
            quantity=quantity,
            side='buy'
        )
        
        if order_result:
            # 6. Post-Execution Logging and Tracking
            trade_id = str(uuid.uuid4()) # Use UUID for a guaranteed unique trade ID
            
            insert_trade_action(
                trade_id=trade_id,
                asset=asset,
                timestamp=int(time.time()),
                action='BUY',
                quantity=quantity,
                price=current_price,
                status='executed'
            )
            
            # Prepare signal data for trade memory
            signals_at_entry = {
                'signal_value': signal_value,
                'confidence': confidence,
                'sma_20': signal_data.get('sma_20'),
                'sma_50': signal_data.get('sma_50'),
                'rsi': signal_data.get('rsi'),
                'macd': signal_data.get('macd')
            }
            
            create_trade_memory(
                trade_id=trade_id,
                asset=asset,
                strategy=signal_data.get('strategy', 'combined'),
                side='BUY',
                entry_timestamp=int(time.time()),
                entry_price=current_price,
                quantity=quantity,
                signals_at_entry=signals_at_entry,
                regime=signal_data.get('regime'),
                volatility_at_entry=signal_data.get('volatility'),
                stop_loss=stop_loss,
                take_profit=take_profit
            )
            
            # 7. Add to position tracker for real-time monitoring
            position_tracker.add_position(
                asset=asset,
                entry_price=current_price,
                quantity=quantity,
                side='BUY',
                stop_loss=stop_loss,
                take_profit=take_profit,
                trade_id=trade_id # Store the trade ID for closure logging
            )
            
            print(f"   ✅ TRADE EXECUTED: BUY {quantity} {asset} @ ${current_price:.2f}")
            print(f"      SL: ${stop_loss:.2f} | TP: ${take_profit:.2f} (Value: ${position_data['position_value']:.2f})")
        
    except Exception as e:
        print(f"   ❌ Error executing trade for {asset}: {e}")
        traceback.print_exc()

# ============================================================================
# MAIN ENGINE LOOP
# ============================================================================

def run_stock_engine():
    """
    Main stock trading engine loop.
    Called by scheduler at regular intervals.
    """
    if not config.STOCK_TRADING_ENABLED:
        return
    
    current_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
    print(f"\n{'='*60}")
    print(f"📈 Stock Engine Running - {current_time}")
    print(f"{'='*60}")
    
    # 1. Check emergency stop (must be the first check)
    client = get_initialized_client()
    if not client or not client.is_connected():
        print("❌ Stock client not connected. Skipping all trade activity.")
        return
        
    account = client.get_account()
    if not account:
        print("❌ Could not fetch account information.")
        return
        
    capital = account['buying_power']
    
    emergency_stop.check_conditions(capital) # Pass capital for accurate daily loss check
    if emergency_stop.is_active:
        print(f"🚨 Emergency stop active: {emergency_stop.reason}")
        return
    
    # 2. Check and close existing positions first (Risk Out)
    print("\n🔍 Checking open positions for SL/TP...")
    try:
        check_and_close_positions()
    except Exception as e:
        print(f"❌ Error during position closure checks: {e}")

    print(f"\n💰 Available Capital: ${capital:,.2f}")
    
    # 3. Process new signals (Risk In)
    print(f"\n📊 Analyzing new entry signals for {len(config.STOCK_SYMBOLS)} stocks...")
    
    for symbol in config.STOCK_SYMBOLS:
        try:
            print(f"\n--- {symbol} ---")
            
            signal_data = get_latest_signal(symbol)
            
            if not signal_data:
                print(f"   ⚠️  No signal available")
                continue
            
            execute_stock_trade(symbol, signal_data, capital)
            
        except Exception as e:
            print(f"   ❌ Error processing {symbol}: {e}")
            traceback.print_exc()
    
    print(f"\n{'='*60}\n")

# ============================================================================
# TESTING
# ============================================================================

if __name__ == '__main__':
    print("\n🧪 Testing Stock Engine...")
    print("="*60)
    
    # Mock necessary dependencies for testing
    class MockClient:
        def is_connected(self): return True
        def get_account(self): return {'buying_power': 10000.0}
        def get_all_positions(self): return []
        def place_order(self, symbol, quantity, side): 
            print(f"   [MOCK API] Order placed: {side} {quantity} {symbol}")
            return {'status': 'filled', 'symbol': symbol}

    # Override the global client initialization for testing
    _stock_client = MockClient()

    # Initialize database (ensures tables exist)
    from core.database import initialize_database
    initialize_database()
    
    # Create a mock signal and price for testing
    from core.database import insert_latest_signal, insert_latest_price
    
    test_asset = 'AAPL'
    test_price = 175.00
    
    insert_latest_price(test_asset, test_price)
    
    # Mock a strong BUY signal
    insert_latest_signal(
        asset=test_asset, 
        signal_value=0.9, 
        confidence=0.95,
        sma_20=170.0, 
        sma_50=165.0, 
        rsi=65.0,
        macd=1.5,
        regime='BULLISH',
        volatility=1.5, # Mock ATR
        strategy='mock_test'
    )
    
    # Temporarily set config symbols for testing
    config.STOCK_SYMBOLS = [test_asset]
    config.STOCK_TRADING_ENABLED = True
    config.BUY_SIGNAL_THRESHOLD = 0.7
    config.SELL_SIGNAL_THRESHOLD = 0.3
    config.KELLY_FRACTION = 0.5
    config.MAX_POSITION_SIZE_PCT = 0.10

    # Run engine (should execute a trade)
    run_stock_engine()
    
    # Simulate price movement for SL/TP check
    print("\n\n-- Simulating price drop to hit Stop Loss --")
    
    # Get the tracked position's SL
    tracked_sl = position_tracker.positions[test_asset]['stop_loss']
    print(f"   SL price set at: ${tracked_sl:.2f}")
    
    # Drop price below SL
    new_price_sl = tracked_sl - 0.50
    insert_latest_price(test_asset, new_price_sl)
    
    # Run engine again (should close the trade)
    run_stock_engine()

    # Check position tracker state
    if test_asset not in position_tracker.positions:
        print("\n✅ Position successfully closed and removed from tracker.")
    else:
        print("\n❌ Position was not closed.")
    
    print("\n" + "="*60)

