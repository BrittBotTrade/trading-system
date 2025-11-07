"""
Advanced Database Manager with Trade Memory System

This module provides comprehensive database operations including:
- Price data storage
- Signal tracking
- Trade memory (for learning)
- Performance metrics
- Regime detection history
"""

import sqlite3
import json
from contextlib import contextmanager
from datetime import datetime
import config

# ============================================================================
# CONNECTION MANAGER
# ============================================================================

@contextmanager
def get_db_connection():
    """
    Context manager for safe database connection and transaction handling.
    Ensures connection is closed and committed/rolled back properly.
    """
    conn = None
    try:
        conn = sqlite3.connect(config.DATABASE_FILE)
        conn.row_factory = sqlite3.Row  # Allows accessing columns by name
        yield conn
        conn.commit()
    except sqlite3.Error as e:
        print(f"❌ Database Error: {e}")
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            conn.close()

# ============================================================================
# INITIALIZATION
# ============================================================================

def initialize_database():
    """
    Initializes the database schema with all necessary tables.
    Designed to support the full vision: trade memory, learning, regime detection.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # ====================================================================
        # 1. PRICE DATA (Time-series market data)
        # ====================================================================
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS price_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                price REAL NOT NULL,
                volume REAL,
                high REAL,
                low REAL,
                open REAL,
                UNIQUE(asset, timestamp)
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_price_asset_time ON price_data(asset, timestamp DESC);")

        # ====================================================================
        # 2. SIGNALS (AI/Brain output with technical indicators)
        # ====================================================================
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                signal_value REAL NOT NULL,
                strategy TEXT,
                sma_20 REAL,
                sma_50 REAL,
                rsi REAL,
                macd REAL,
                volatility REAL,
                sentiment_score REAL,
                regime TEXT,
                confidence REAL
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_signals_asset_time ON signals(asset, timestamp DESC);")

        # ====================================================================
        # 3. TRADE MEMORY (Complete trade records for learning)
        # ====================================================================
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trade_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_id TEXT UNIQUE NOT NULL,
                asset TEXT NOT NULL,
                strategy TEXT NOT NULL,
                side TEXT NOT NULL,
                entry_timestamp INTEGER NOT NULL,
                exit_timestamp INTEGER,
                entry_price REAL NOT NULL,
                exit_price REAL,
                quantity REAL NOT NULL,
                pnl REAL,
                pnl_pct REAL,
                duration_seconds INTEGER,
                stop_loss REAL,
                take_profit REAL,
                
                -- Signals at entry (JSON)
                signals_at_entry TEXT,
                
                -- Market context
                regime TEXT,
                volatility_at_entry REAL,
                
                -- Execution quality
                slippage REAL,
                fees REAL,
                
                -- Outcome classification
                outcome TEXT,  -- 'win', 'loss', 'breakeven'
                
                -- Metadata
                notes TEXT
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_trade_memory_asset ON trade_memory(asset);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_trade_memory_strategy ON trade_memory(strategy);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_trade_memory_outcome ON trade_memory(outcome);")

        # ====================================================================
        # 4. TRADE ACTIONS (Real-time trade log)
        # ====================================================================
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trade_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_id TEXT,
                asset TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                action TEXT NOT NULL,
                quantity REAL NOT NULL,
                price REAL NOT NULL,
                order_type TEXT,
                status TEXT DEFAULT 'pending',
                FOREIGN KEY (trade_id) REFERENCES trade_memory(trade_id)
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_trade_actions_asset_time ON trade_actions(asset, timestamp DESC);")

        # ====================================================================
        # 5. STRATEGY PERFORMANCE (Meta-learning tracking)
        # ====================================================================
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS strategy_performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                strategy TEXT NOT NULL,
                asset TEXT NOT NULL,
                regime TEXT,
                date TEXT NOT NULL,
                total_trades INTEGER DEFAULT 0,
                winning_trades INTEGER DEFAULT 0,
                total_pnl REAL DEFAULT 0.0,
                avg_win REAL,
                avg_loss REAL,
                win_rate REAL,
                expectancy REAL,
                sharpe_ratio REAL,
                max_drawdown REAL,
                confidence_score REAL,
                UNIQUE(strategy, asset, regime, date)
            );
        """)

        # ====================================================================
        # 6. SIGNAL WEIGHTS (Bayesian learning)
        # ====================================================================
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS signal_weights (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_name TEXT NOT NULL,
                asset TEXT,
                regime TEXT,
                alpha REAL DEFAULT 1.0,
                beta REAL DEFAULT 1.0,
                last_updated INTEGER,
                success_count INTEGER DEFAULT 0,
                failure_count INTEGER DEFAULT 0,
                UNIQUE(signal_name, asset, regime)
            );
        """)

        # ====================================================================
        # 7. REGIME HISTORY (Market condition tracking)
        # ====================================================================
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS regime_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                regime TEXT NOT NULL,
                volatility REAL,
                trend_strength REAL,
                confidence REAL
            );
        """)

        # ====================================================================
        # 8. SYSTEM METRICS (Daily performance tracking)
        # ====================================================================
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL UNIQUE,
                total_pnl REAL DEFAULT 0.0,
                total_trades INTEGER DEFAULT 0,
                winning_trades INTEGER DEFAULT 0,
                max_drawdown REAL,
                sharpe_ratio REAL,
                capital REAL,
                exposure_pct REAL
            );
        """)

        print(f"✅ Database initialized: {config.DATABASE_FILE}")

# ============================================================================
# PRICE DATA OPERATIONS
# ============================================================================

def insert_price_data(asset, timestamp, price, volume=None, high=None, low=None, open_price=None):
    """Inserts or updates a single price data point."""
    try:
        with get_db_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO price_data 
                (asset, timestamp, price, volume, high, low, open) 
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (asset, timestamp, price, volume, high, low, open_price))
    except Exception as e:
        print(f"❌ Error inserting price data: {e}")

def fetch_latest_prices(asset, limit=100):
    """Fetches the latest price data for a given asset."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM price_data 
            WHERE asset = ? 
            ORDER BY timestamp DESC 
            LIMIT ?
        """, (asset, limit))
        return cursor.fetchall()

def get_latest_price(asset):
    """Gets the most recent price for an asset."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        result = cursor.execute("""
            SELECT price, timestamp FROM price_data 
            WHERE asset = ? 
            ORDER BY timestamp DESC 
            LIMIT 1
        """, (asset,)).fetchone()
        return dict(result) if result else None

# ============================================================================
# SIGNAL OPERATIONS
# ============================================================================

def insert_signal(asset, timestamp, signal_value, strategy=None, **kwargs):
    """
    Inserts a trading signal with technical indicators.
    kwargs can include: sma_20, sma_50, rsi, macd, volatility, sentiment_score, regime, confidence
    """
    try:
        with get_db_connection() as conn:
            conn.execute("""
                INSERT INTO signals 
                (asset, timestamp, signal_value, strategy, sma_20, sma_50, 
                 rsi, macd, volatility, sentiment_score, regime, confidence) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                asset, timestamp, signal_value, strategy,
                kwargs.get('sma_20'), kwargs.get('sma_50'),
                kwargs.get('rsi'), kwargs.get('macd'),
                kwargs.get('volatility'), kwargs.get('sentiment_score'),
                kwargs.get('regime'), kwargs.get('confidence')
            ))
    except Exception as e:
        print(f"❌ Error inserting signal: {e}")

def get_latest_signal(asset, strategy=None):
    """Gets the most recent signal for an asset and strategy."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if strategy:
            result = cursor.execute("""
                SELECT * FROM signals 
                WHERE asset = ? AND strategy = ?
                ORDER BY timestamp DESC 
                LIMIT 1
            """, (asset, strategy)).fetchone()
        else:
            result = cursor.execute("""
                SELECT * FROM signals 
                WHERE asset = ? 
                ORDER BY timestamp DESC 
                LIMIT 1
            """, (asset,)).fetchone()
        return dict(result) if result else None

# ============================================================================
# TRADE MEMORY OPERATIONS (Critical for learning)
# ============================================================================

def create_trade_memory(trade_id, asset, strategy, side, entry_timestamp, 
                       entry_price, quantity, signals_at_entry, **kwargs):
    """
    Creates a new trade memory record.
    signals_at_entry should be a dictionary that will be stored as JSON.
    """
    try:
        with get_db_connection() as conn:
            conn.execute("""
                INSERT INTO trade_memory 
                (trade_id, asset, strategy, side, entry_timestamp, entry_price, 
                 quantity, signals_at_entry, regime, volatility_at_entry, 
                 stop_loss, take_profit) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trade_id, asset, strategy, side, entry_timestamp, entry_price,
                quantity, json.dumps(signals_at_entry),
                kwargs.get('regime'), kwargs.get('volatility_at_entry'),
                kwargs.get('stop_loss'), kwargs.get('take_profit')
            ))
    except Exception as e:
        print(f"❌ Error creating trade memory: {e}")

def close_trade_memory(trade_id, exit_timestamp, exit_price, pnl, pnl_pct, outcome):
    """Updates a trade memory record when the trade is closed."""
    try:
        with get_db_connection() as conn:
            # Calculate duration
            trade = conn.execute(
                "SELECT entry_timestamp FROM trade_memory WHERE trade_id = ?",
                (trade_id,)
            ).fetchone()
            
            if trade:
                duration = exit_timestamp - trade['entry_timestamp']
                conn.execute("""
                    UPDATE trade_memory 
                    SET exit_timestamp = ?, exit_price = ?, pnl = ?, 
                        pnl_pct = ?, duration_seconds = ?, outcome = ?
                    WHERE trade_id = ?
                """, (exit_timestamp, exit_price, pnl, pnl_pct, duration, outcome, trade_id))
    except Exception as e:
        print(f"❌ Error closing trade memory: {e}")

def get_trade_statistics(asset=None, strategy=None, regime=None, days=30):
    """
    Retrieves trade statistics for learning and optimization.
    Returns: dict with win_rate, avg_win, avg_loss, expectancy, etc.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Build query based on filters
        query = "SELECT * FROM trade_memory WHERE exit_timestamp IS NOT NULL"
        params = []
        
        if asset:
            query += " AND asset = ?"
            params.append(asset)
        if strategy:
            query += " AND strategy = ?"
            params.append(strategy)
        if regime:
            query += " AND regime = ?"
            params.append(regime)
        
        # Time filter (last N days)
        import time
        cutoff = int(time.time()) - (days * 86400)
        query += " AND entry_timestamp >= ?"
        params.append(cutoff)
        
        trades = cursor.execute(query, params).fetchall()
        
        if not trades:
            return None
        
        # Calculate statistics
        total_trades = len(trades)
        winning_trades = [t for t in trades if t['outcome'] == 'win']
        losing_trades = [t for t in trades if t['outcome'] == 'loss']
        
        win_rate = len(winning_trades) / total_trades if total_trades > 0 else 0
        avg_win = sum(t['pnl'] for t in winning_trades) / len(winning_trades) if winning_trades else 0
        avg_loss = sum(t['pnl'] for t in losing_trades) / len(losing_trades) if losing_trades else 0
        
        # Expectancy = (Win% × AvgWin) + (Loss% × AvgLoss)
        expectancy = (win_rate * avg_win) + ((1 - win_rate) * avg_loss)
        
        return {
            'total_trades': total_trades,
            'winning_trades': len(winning_trades),
            'losing_trades': len(losing_trades),
            'win_rate': win_rate,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'expectancy': expectancy,
            'total_pnl': sum(t['pnl'] for t in trades)
        }

# ============================================================================
# TRADE ACTIONS (Quick logging)
# ============================================================================

def insert_trade_action(trade_id, asset, timestamp, action, quantity, price, order_type='market', status='executed'):
    """Inserts a trade action into the history."""
    try:
        with get_db_connection() as conn:
            conn.execute("""
                INSERT INTO trade_actions 
                (trade_id, asset, timestamp, action, quantity, price, order_type, status) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (trade_id, asset, timestamp, action, quantity, price, order_type, status))
    except Exception as e:
        print(f"❌ Error inserting trade action: {e}")

# ============================================================================
# DASHBOARD DATA
# ============================================================================

def get_dashboard_summary():
    """Fetches comprehensive data for the Flask dashboard."""
    summary = {}
    
    # Get all assets being tracked
    assets = config.STOCK_SYMBOLS + [s.replace('USDT', '') for s in config.CRYPTO_SYMBOLS]
    
    with get_db_connection() as conn:
        for asset in assets:
            # Latest Price
            latest_price = conn.execute("""
                SELECT price, timestamp FROM price_data 
                WHERE asset = ? 
                ORDER BY timestamp DESC 
                LIMIT 1
            """, (asset,)).fetchone()

            # Latest Signal
            latest_signal = conn.execute("""
                SELECT signal_value, sma_20, sma_50, strategy, regime, confidence 
                FROM signals 
                WHERE asset = ? 
                ORDER BY timestamp DESC 
                LIMIT 1
            """, (asset,)).fetchone()

            # Recent Trades
            trades = conn.execute("""
                SELECT timestamp, action, quantity, price 
                FROM trade_actions 
                WHERE asset = ? 
                ORDER BY timestamp DESC 
                LIMIT 10
            """, (asset,)).fetchall()

            # Performance Stats
            stats = get_trade_statistics(asset=asset, days=7)

            # Manually converting Row objects to dict for JSON serialization later
            price_data = dict(latest_price) if latest_price else None
            signal_data = dict(latest_signal) if latest_signal else None
            
            summary[asset] = {
                'price': price_data.get('price', 0.0) if price_data else 0.0,
                'timestamp': price_data.get('timestamp', 0) if price_data else 0,
                'signal': signal_data.get('signal_value', 0.5) if signal_data else 0.5,
                'strategy': signal_data.get('strategy', 'N/A') if signal_data else 'N/A',
                'regime': signal_data.get('regime', 'unknown') if signal_data else 'unknown',
                'confidence': signal_data.get('confidence', 0.0) if signal_data else 0.0,
                'sma_20': signal_data.get('sma_20') if signal_data else None,
                'sma_50': signal_data.get('sma_50') if signal_data else None,
                'trades': [dict(t) for t in trades],
                'stats': stats
            }
    
    return summary

# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    print("Initializing database...")
    initialize_database()
    print("✅ Database setup complete!")

