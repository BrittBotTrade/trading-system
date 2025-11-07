"""
Crypto Trading Engine

Executes cryptocurrency trades based on signals from the brain,
with risk management specific to crypto volatility.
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
from core.api_clients import get_crypto_client
from core.risk_manager import (
    can_execute_trade, 
    position_tracker, 
    emergency_stop
)

# ============================================================================
# INITIALIZE CLIENT
# ============================================================================

_crypto_client = None

def get_initialized_client():
    """Lazy initialization of crypto client."""
    global _crypto_client
    if _crypto_client is None:
        _crypto_client = get_crypto_client()
    return _crypto_client

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def format_quantity(symbol, quantity):
    """
    Format quantity according to exchange precision requirements.
    
    NOTE: In a real system, this should query exchange info for the symbol.
    We are using a simplified heuristic here.
    """
    if 'BTC' in symbol:
        return round(quantity, 5)
    elif 'ETH' in symbol:
        return round(quantity, 4)
    else:
        # Default to 3 decimal places for most pairs
        return round(quantity, 3)

def get_binance_symbol(asset):
    """Convert simplified asset name (e.g., 'BTC') to trading pair (e.g., 'BTCUSDT')."""
    if 'USDT' not in asset and 'USD' not in asset:
        return f"{asset}USDT"
    return asset

def get_available_balance(client):
    """Get available USDT balance from the client."""
    if not client or not client.is_connected():
        return 0.0
    
    try:
        # Assuming the client has a method to fetch balance by asset
        balance = client.get_balance('USDT')
        if balance:
            # Assumes the balance structure has a 'free' field
            return balance.get('free', 0.0)
        return 0.0
    except Exception as e:
        print(f"❌ Error getting balance: {e}")
        return 0.0

def get_crypto_positions(client):
    """
    Get current crypto holdings from the API.
    Returns list of positions with asset, quantity, and value.
    """
    if not client or not client.is_connected():
        return []
    
    try:
        # Assuming client can return a list of holdings/balances
        account = client.get_account()
        if not account or 'balances' not in account:
            return []
        
        positions = []
        for balance in account['balances']:
            # Filter assets with positive balance, excluding the quote asset (USDT)
            if balance.get('total', 0) > 0 and balance['asset'] not in ['USDT', 'USD']:
                asset = balance['asset']
                symbol = get_binance_symbol(asset)
                
                # Get current price for valuation
                price_data = client.get_current_price(symbol)
                
                if price_data and price_data.get('price', 0) > 0:
                    price = price_data['price']
                    qty = balance['total']
                    value = qty * price
                    
                    positions.append({
                        'symbol': asset, # Base asset name (e.g., BTC)
                        'qty': qty,
                        'market_value': value,
                        'avg_entry_price': price # Simplified average entry price for this mock, should be retrieved from API
                    })
        return positions
        
    except Exception as e:
        print(f"❌ Error getting crypto positions: {e}")
        traceback.print_exc()
        return []

# ============================================================================
# POSITION MANAGEMENT
# ============================================================================

def check_and_close_crypto_positions():
    """
    Check tracked open positions for SL/TP hits and execute closure.
    """
    client = get_initialized_client()
    if not client or not client.is_connected():
        return
        
    # Iterate over tracked positions (which holds SL/TP data and trade_id)
    tracked_assets = list(position_tracker.positions.keys())
    
    for asset in tracked_assets:
        try:
            entry_data = position_tracker.positions.get(asset)
            if not entry_data or entry_data.get('status') != 'open':
                continue
            
            # Get current price
            price_data = get_latest_price(asset)
            if not price_data:
                continue
            
            current_price = price_data['price']
            
            # Update position tracker with current data and check exit conditions
            update = position_tracker.update_position(asset, current_price)
            
            if update and update['should_close']:
                close_reason = update['close_reason']
                print(f"\n🎯 Closing position {asset}: {close_reason}")
                
                # Crypto symbol and precision check
                binance_symbol = get_binance_symbol(asset)
                quantity = format_quantity(binance_symbol, entry_data['quantity'])
                close_side = 'sell' 
                
                # Execute the closing order
                order_result = client.place_order(
                    symbol=binance_symbol,
                    quantity=quantity,
                    side=close_side
                )
                
                if order_result:
                    pnl = update['pnl']
                    pnl_pct = (pnl / (entry_data['entry_price'] * entry_data['quantity'])) * 100
                    outcome = 'win' if pnl > 0 else ('loss' if pnl < 0 else 'breakeven')
                    
                    # Log the exit using the original trade ID
                    trade_id = entry_data['trade_id']
                    insert_trade_action(
                        trade_id=trade_id,
                        asset=asset,
                        timestamp=int(time.time()),
                        action=close_side.upper(),
                        quantity=quantity,
                        price=current_price,
                        status='executed'
                    )
                    
                    # Finalize trade memory
                    close_trade_memory(
                        trade_id=trade_id,
                        exit_timestamp=int(time.time()),
                        exit_price=current_price,
                        pnl=pnl,
                        pnl_pct=pnl_pct,
                        outcome=outcome,
                        exit_reason=close_reason
                    )
                    
                    position_tracker.remove_position(asset)
                    print(f"   ✅ Position closed: P&L ${pnl:.2f} ({pnl_pct:.2f}%) by {close_reason}")

        except Exception as e:
            print(f"❌ Error checking/closing position for {asset}: {e}")
            traceback.print_exc()

# ============================================================================
# TRADE EXECUTION
# ============================================================================

def execute_crypto_trade(asset, signal_data, capital):
    """
    Execute a crypto trade based on signal.
    """
    signal_value = signal_data['signal_value']
    confidence = signal_data.get('confidence', 1.0)
    
    # 1. Get current price
    price_data = get_latest_price(asset)
    if not price_data:
        print(f"   ⚠️  {asset}: No price data available")
        return
    
    current_price = price_data['price']
    
    # 2. Determine action
    # We rely on config thresholds, which can be adjusted for crypto volatility.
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
    
    # For now, only handle BUY orders (no shorting)
    if action == 'SELL':
        print(f"   ⏸️  {asset}: SELL signal received, but shorting is disabled.")
        return
    
    # 4. Prepare Order Parameters
    client = get_initialized_client()
    if not client or not client.is_connected():
        print(f"   ❌ {asset}: Client not connected")
        return
    
    # Use calculated values
    binance_symbol = get_binance_symbol(asset)
    raw_quantity = position_data['quantity']
    quantity = format_quantity(binance_symbol, raw_quantity)
    
    stop_loss = position_data['stop_loss']
    take_profit = position_data['take_profit']
    
    min_order_value = config.MIN_CRYPTO_ORDER_VALUE  # Assuming this is defined in config
    if quantity * current_price < min_order_value:
        print(f"   ⚠️  {asset}: Order value too small (min ${min_order_value})")
        return
    
    try:
        # 5. Place the Market Order
        order_result = client.place_order(
            symbol=binance_symbol,
            quantity=quantity,
            side='buy'
        )
        
        if order_result:
            # 6. Post-Execution Logging and Tracking
            trade_id = str(uuid.uuid4())
            
            insert_trade_action(
                trade_id=trade_id,
                asset=asset,
                timestamp=int(time.time()),
                action='BUY',
                quantity=quantity,
                price=current_price,
                status='executed'
            )
            
            signals_at_entry = {
                'signal_value': signal_value,
                'confidence': confidence,
                'sma_20': signal_data.get('sma_20'),
                'rsi': signal_data.get('rsi')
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
                trade_id=trade_id # Crucial for closure logging
            )
            
            print(f"   ✅ TRADE EXECUTED: BUY {quantity} {asset} @ ${current_price:,.2f}")
            print(f"      SL: ${stop_loss:,.2f} | TP: ${take_profit:,.2f}")
        
    except Exception as e:
        print(f"   ❌ Error executing trade for {asset}: {e}")
        traceback.print_exc()

# ============================================================================
# MAIN ENGINE LOOP
# ============================================================================

def run_crypto_engine():
    """
    Main crypto trading engine loop.
    Called by scheduler at regular intervals.
    """
    if not config.CRYPTO_TRADING_ENABLED:
        return
    
    current_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
    print(f"\n{'='*60}")
    print(f"₿ Crypto Engine Running - {current_time}")
    print(f"{'='*60}")
    
    client = get_initialized_client()
    if not client or not client.is_connected():
        print("❌ Crypto client not connected. Skipping all trade activity.")
        return
        
    # Get available balance (this is the available capital for the risk manager)
    capital = get_available_balance(client)
    
    # 1. Check emergency stop (must be the first check)
    emergency_stop.check_conditions(capital)
    if emergency_stop.is_active:
        print(f"🚨 Emergency stop active: {emergency_stop.reason}")
        return
    
    # 2. Check and close existing positions first (Risk Out)
    print("\n🔍 Checking open positions for SL/TP...")
    try:
        check_and_close_crypto_positions()
    except Exception as e:
        print(f"❌ Error during position closure checks: {e}")

    print(f"\n💰 Available USDT Capital: ${capital:,.2f}")
    
    if capital < config.MIN_CRYPTO_ORDER_VALUE:
        print(f"⚠️  Insufficient balance to trade (min ${config.MIN_CRYPTO_ORDER_VALUE})")
        return
    
    # 3. Process new signals (Risk In)
    crypto_assets = [s.replace('USDT', '').replace('USD', '') for s in config.CRYPTO_SYMBOLS]
    print(f"\n📊 Analyzing new entry signals for {len(crypto_assets)} cryptos...")
    
    for asset in crypto_assets:
        try:
            print(f"\n--- {asset} ---")
            
            signal_data = get_latest_signal(asset)
            
            if not signal_data:
                print(f"   ⚠️  No signal available")
                continue
            
            execute_crypto_trade(asset, signal_data, capital)
            
        except Exception as e:
            print(f"   ❌ Error processing {asset}: {e}")
            traceback.print_exc()
    
    print(f"\n{'='*60}\n")

# ============================================================================
# TESTING
# ============================================================================

if __name__ == '__main__':
    print("\n🧪 Testing Crypto Engine...")
    print("="*60)
    
    # Mock necessary dependencies for testing
    class MockCryptoClient:
        def is_connected(self): return True
        # Mock balance is $5,000 USDT
        def get_balance(self, asset): return {'free': 5000.0} if asset == 'USDT' else {'free': 0.0}
        # Mock prices: BTC $60,000, ETH $3,000
        def get_current_price(self, symbol): 
            if 'BTC' in symbol: return {'price': 60000.0}
            if 'ETH' in symbol: return {'price': 3000.0}
            return {'price': 0.0}
            
        def get_account(self): 
            # Mock account showing 0.1 BTC held
            return {'balances': [{'asset': 'USDT', 'total': 5000.0}, {'asset': 'BTC', 'total': 0.1}]}

        def place_order(self, symbol, quantity, side): 
            print(f"   [MOCK CRYPTO API] Order placed: {side} {quantity} {symbol}")
            return {'status': 'filled', 'symbol': symbol}

    # Override the global client initialization for testing
    _crypto_client = MockCryptoClient()

    # Initialize database (ensures tables exist)
    from core.database import initialize_database, insert_latest_signal, insert_latest_price
    initialize_database()
    
    # Test Asset
    test_asset = 'BTC'
    test_price = 60000.00
    
    insert_latest_price(test_asset, test_price)
    
    # Mock a strong BUY signal (Kelly size will be low as no trade history exists)
    insert_latest_signal(
        asset=test_asset, 
        signal_value=0.9, 
        confidence=0.9,
        strategy='mock_crypto_test'
    )
    
    # Temporarily set config symbols/values for testing
    config.CRYPTO_SYMBOLS = ['BTCUSDT', 'ETHUSDT']
    config.CRYPTO_TRADING_ENABLED = True
    config.BUY_SIGNAL_THRESHOLD = 0.7 
    config.SELL_SIGNAL_THRESHOLD = 0.3
    config.MIN_CRYPTO_ORDER_VALUE = 20.0
    config.KELLY_FRACTION = 0.5
    config.MAX_POSITION_SIZE_PCT = 0.05 # Max 5% risk per position

    # Run engine (should execute a trade)
    print("\n--- TEST CYCLE 1: Trade Entry ---")
    run_crypto_engine()
    
    # Simulate price movement for SL/TP check
    print("\n\n--- TEST CYCLE 2: Simulate price drop to hit Stop Loss ---")
    
    # Check if a position was tracked
    if test_asset in position_tracker.positions:
        tracked_sl = position_tracker.positions[test_asset]['stop_loss']
        print(f"   SL price set at: ${tracked_sl:,.2f}")
        
        # Drop price below SL
        new_price_sl = tracked_sl - 100 # Drop $100 below SL
        insert_latest_price(test_asset, new_price_sl)
        
        # Run engine again (should close the trade)
        run_crypto_engine()

        # Check final state
        if test_asset not in position_tracker.positions or position_tracker.positions[test_asset]['status'] == 'closed':
            print("\n✅ Position successfully closed and removed from tracker.")
        else:
            print("\n❌ Position was not closed.")
    else:
        print("\n❌ Entry trade failed or was too small to track.")
    
    print("\n" + "="*60)

