"""
Flask Dashboard - Autonomous Trading System

Main application entry point with:
- Real-time dashboard UI
- Background scheduler for trading operations
- API endpoints for monitoring
"""

from flask import Flask, render_template_string, jsonify
import time
from apscheduler.schedulers.background import BackgroundScheduler

import config
from core.database import initialize_database, get_dashboard_summary
from data.price_feeder import fetch_and_store_data
from brain.signal_calculator import update_brain
from engines.stock_engine import run_stock_engine
from engines.crypto_engine import run_crypto_engine

# ============================================================================
# FLASK APP INITIALIZATION
# ============================================================================

app = Flask(__name__)
# IMPORTANT: Change this secret key in production!
app.config['SECRET_KEY'] = 'your-secret-key-change-this'

# ============================================================================
# SCHEDULER SETUP
# ============================================================================

scheduler = BackgroundScheduler()
scheduler_started = False

def start_scheduled_jobs():
    """
    Initializes and starts the background trading system jobs.
    """
    global scheduler_started
    
    if scheduler_started:
        print("⚠️  Scheduler already running")
        return
    
    print("\n" + "="*60)
    print("🚀 Starting Autonomous Trading System")
    print("="*60)
    print(f"Paper Mode: {config.PAPER_MODE}")
    print(f"Stock Trading: {config.STOCK_TRADING_ENABLED}")
    print(f"Crypto Trading: {config.CRYPTO_TRADING_ENABLED}")
    print("="*60 + "\n")
    
    try:
        # 1. Data Feeder: Poll prices frequently (e.g., every 5s)
        scheduler.add_job(
            fetch_and_store_data,
            'interval',
            seconds=config.DATA_FEED_INTERVAL,
            id='data_feeder',
            name='Market Data Poller'
        )
        print(f"✅ Data Feeder scheduled (every {config.DATA_FEED_INTERVAL}s)")
        
        # 2. Brain Update: Calculate signals (e.g., every 30s)
        scheduler.add_job(
            update_brain,
            'interval',
            seconds=config.BRAIN_UPDATE_INTERVAL,
            id='brain_update',
            name='Signal Calculator'
        )
        print(f"✅ Brain Update scheduled (every {config.BRAIN_UPDATE_INTERVAL}s)")
        
        # 3. Stock Trading Engine
        if config.STOCK_TRADING_ENABLED:
            scheduler.add_job(
                run_stock_engine,
                'interval',
                seconds=config.STOCK_ENGINE_INTERVAL,
                id='stock_engine',
                name='Stock Trading Engine'
            )
            print(f"✅ Stock Engine scheduled (every {config.STOCK_ENGINE_INTERVAL}s)")
        
        # 4. Crypto Trading Engine
        if config.CRYPTO_TRADING_ENABLED:
            scheduler.add_job(
                run_crypto_engine,
                'interval',
                seconds=config.CRYPTO_ENGINE_INTERVAL,
                id='crypto_engine',
                name='Crypto Trading Engine'
            )
            print(f"✅ Crypto Engine scheduled (every {config.CRYPTO_ENGINE_INTERVAL}s)")
        
        # Start the scheduler
        scheduler.start()
        scheduler_started = True
        
        print("\n🎯 All systems operational!\n")
        
    except Exception as e:
        print(f"❌ Error starting scheduler: {e}")
        import traceback
        traceback.print_exc()

# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================

print("Initializing database...")
initialize_database()

# Validate configuration (assuming this function is defined in config.py)
if hasattr(config, 'validate_config') and config.validate_config():
    print("✅ Configuration validated")
else:
    print("⚠️  Configuration has warnings (check config.py)")

# ============================================================================
# DASHBOARD HTML TEMPLATE
# ============================================================================

DASHBOARD_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Autonomous Trading Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
        
        body {
            font-family: 'Inter', sans-serif;
            /* Vibrant Gradient Background */
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
        }
        
        .glass {
            background: rgba(255, 255, 255, 0.95);
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.3);
        }
        
        /* Signal Badges */
        .signal-strong-buy {
            background: linear-gradient(135deg, #10b981 0%, #059669 100%);
            color: white;
        }
        
        .signal-buy {
            background: linear-gradient(135deg, #34d399 0%, #10b981 100%);
            color: white;
        }
        
        .signal-neutral {
            background: linear-gradient(135deg, #fbbf24 0%, #f59e0b 100%);
            color: #1f2937;
        }
        
        .signal-sell {
            background: linear-gradient(135deg, #f87171 0%, #ef4444 100%);
            color: white;
        }
        
        .signal-strong-sell {
            background: linear-gradient(135deg, #ef4444 0%, #dc2626 100%);
            color: white;
        }
        
        /* Card Hover Effect */
        .stat-card {
            transition: transform 0.2s, box-shadow 0.2s;
        }
        
        .stat-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1);
        }
        
        .trade-buy { color: #10b981; font-weight: 600; }
        .trade-sell { color: #ef4444; font-weight: 600; }
        
        /* Live Indicator */
        .pulse {
            animation: pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        
        /* Regime Colors */
        .regime-bull { color: #10b981; }
        .regime-bear { color: #ef4444; }
        .regime-sideways { color: #f59e0b; }
    </style>
    <script>
        // Auto-refresh dashboard every 10 seconds
        setInterval(() => {
            // Note: In a production app, use fetch API to update data dynamically
            // For simplicity in a single file, we reload the whole page.
            location.reload();
        }, 10000);
    </script>
</head>
<body class="p-4 sm:p-8">
    <div class="max-w-7xl mx-auto">
        <!-- Header -->
        <div class="glass rounded-2xl shadow-2xl p-6 mb-8">
            <div class="flex flex-col sm:flex-row justify-between items-start sm:items-center">
                <div>
                    <h1 class="text-4xl font-bold text-gray-800">
                        🤖 Autonomous Trading System
                    </h1>
                    <p class="text-gray-600 mt-2">
                        {{ 'Paper Trading Mode' if paper_mode else '🔴 LIVE TRADING' }} | 
                        Last Updated: {{ current_time }}
                    </p>
                </div>
                <div class="text-left sm:text-right mt-4 sm:mt-0">
                    <div class="inline-block bg-green-100 text-green-800 px-4 py-2 rounded-full text-sm font-semibold">
                        <span class="pulse inline-block w-2 h-2 bg-green-500 rounded-full mr-2"></span>
                        System Operational
                    </div>
                </div>
            </div>
        </div>
        
        <!-- Asset Cards Grid -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {% for asset, data in summary.items() %}
            <div class="glass rounded-2xl shadow-2xl p-6 stat-card">
                <!-- Asset Header -->
                <div class="flex justify-between items-start mb-6">
                    <div>
                        <h2 class="text-3xl font-bold text-gray-800">{{ asset }}</h2>
                        <p class="text-gray-500 text-sm mt-1">{{ data.strategy }}</p>
                    </div>
                    
                    <!-- Signal Badge -->
                    {% set signal = data.signal | default(0) %}
                    {% set signal_class = 'signal-strong-buy' if signal >= 0.80 
                                     else ('signal-buy' if signal >= 0.60
                                     else ('signal-sell' if signal <= 0.40
                                     else ('signal-strong-sell' if signal <= 0.20
                                     else 'signal-neutral'))) %}
                    <div class="px-4 py-2 rounded-xl {{ signal_class }} shadow-lg text-center w-28">
                        <div class="text-xs font-semibold opacity-75">SIGNAL</div>
                        <div class="text-2xl font-bold">{{ (signal * 100) | round | int }}%</div>
                        <div class="text-xs mt-1">
                            {% if signal >= 0.75 %}
                                Strong Buy
                            {% elif signal >= 0.60 %}
                                Buy
                            {% elif signal >= 0.40 %}
                                Neutral
                            {% elif signal >= 0.25 %}
                                Sell
                            {% else %}
                                Strong Sell
                            {% endif %}
                        </div>
                    </div>
                </div>
                
                <!-- Price Info -->
                <div class="bg-gradient-to-r from-blue-50 to-indigo-50 rounded-xl p-4 mb-4">
                    <div class="text-sm text-gray-600 mb-1">Current Price</div>
                    <div class="text-4xl font-bold text-gray-800 font-mono">
                        ${{ '{:,.2f}'.format(data.price) if data.price and data.price < 1000 else ('{:,.0f}'.format(data.price) if data.price else 'N/A') }}
                    </div>
                    <div class="text-xs text-gray-500 mt-2">
                        Updated: {{ data.timestamp | format_timestamp }}
                    </div>
                </div>
                
                <!-- Technical Indicators -->
                <div class="grid grid-cols-2 gap-3 mb-4">
                    <div class="bg-gray-50 rounded-lg p-3">
                        <div class="text-xs text-gray-600 font-semibold mb-1">SMA 20</div>
                        <div class="text-lg font-bold text-gray-800">
                            ${{ '{:,.2f}'.format(data.sma_20) if data.sma_20 else 'N/A' }}
                        </div>
                    </div>
                    <div class="bg-gray-50 rounded-lg p-3">
                        <div class="text-xs text-gray-600 font-semibold mb-1">SMA 50</div>
                        <div class="text-lg font-bold text-gray-800">
                            ${{ '{:,.2f}'.format(data.sma_50) if data.sma_50 else 'N/A' }}
                        </div>
                    </div>
                </div>
                
                <!-- Market Regime & Confidence -->
                <div class="grid grid-cols-2 gap-3 mb-4">
                    <div class="bg-gray-50 rounded-lg p-3">
                        <div class="text-xs text-gray-600 font-semibold mb-1">Regime</div>
                        <div class="text-lg font-bold regime-{{ data.regime | lower | replace(' ', '') }}">
                            {{ data.regime.upper() if data.regime else 'N/A' }}
                        </div>
                    </div>
                    <div class="bg-gray-50 rounded-lg p-3">
                        <div class="text-xs text-gray-600 font-semibold mb-1">Confidence</div>
                        <div class="text-lg font-bold text-gray-800">
                            {{ (data.confidence * 100) | round | int }}%
                        </div>
                    </div>
                </div>
                
                <!-- Performance Stats -->
                {% if data.stats and data.stats.total_trades > 0 %}
                <div class="bg-gradient-to-r from-purple-50 to-pink-50 rounded-xl p-4 mb-4">
                    <div class="text-sm font-semibold text-gray-700 mb-3">Recent Performance</div>
                    <div class="grid grid-cols-3 gap-2 text-center">
                        <div>
                            <div class="text-2xl font-bold {{ 'text-green-600' if data.stats.win_rate > 0.5 else ('text-red-600' if data.stats.win_rate < 0.5 else 'text-gray-600') }}">
                                {{ (data.stats.win_rate * 100) | round | int }}%
                            </div>
                            <div class="text-xs text-gray-600">Win Rate</div>
                        </div>
                        <div>
                            <div class="text-2xl font-bold text-gray-800">
                                {{ data.stats.total_trades }}
                            </div>
                            <div class="text-xs text-gray-600">Trades</div>
                        </div>
                        <div>
                            <div class="text-2xl font-bold {{ 'text-green-600' if data.stats.total_pnl > 0 else 'text-red-600' }}">
                                ${{ '{:,.0f}'.format(data.stats.total_pnl) }}
                            </div>
                            <div class="text-xs text-gray-600">P&L</div>
                        </div>
                    </div>
                </div>
                {% endif %}
                
                <!-- Trade History -->
                <div>
                    <h3 class="text-sm font-semibold text-gray-700 mb-3 flex items-center">
                        <span class="mr-2">📊</span> Recent Trade Actions
                    </h3>
                    <div class="space-y-2 max-h-48 overflow-y-auto">
                        {% for trade in data.trades[:5] %}
                        <div class="flex justify-between items-center bg-gray-50 rounded-lg p-3 text-sm">
                            <span class="font-mono {{ 'trade-buy' if trade.action == 'BUY' else 'trade-sell' }}">
                                {{ trade.action }}
                            </span>
                            <span class="text-gray-700 font-semibold">
                                {{ '{:.4f}'.format(trade.quantity) }}
                            </span>
                            <span class="text-gray-600">
                                ${{ '{:,.2f}'.format(trade.price) }}
                            </span>
                            <span class="text-xs text-gray-500">
                                {{ trade.timestamp | format_timestamp_short }}
                            </span>
                        </div>
                        {% else %}
                        <div class="text-center text-gray-500 py-4 text-sm">
                            No recent trade actions recorded.
                        </div>
                        {% endfor %}
                    </div>
                </div>
            </div>
            {% endfor %}
        </div>
        
        <!-- Footer -->
        <div class="glass rounded-2xl shadow-2xl p-6 mt-8 text-center">
            <p class="text-sm text-gray-600">
                <strong>⚠️ Trading involves risk.</strong> 
                This system is for educational purposes. 
                Always use paper trading mode until thoroughly tested.
            </p>
            <p class="text-xs text-gray-500 mt-2">
                Dashboard auto-refreshes every 10 seconds
            </p>
        </div>
    </div>
</body>
</html>
"""

# ============================================================================
# CUSTOM JINJA FILTERS
# ============================================================================

def format_timestamp(timestamp):
    """Converts Unix timestamp to readable time string."""
    if timestamp:
        return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(timestamp))
    return "N/A"

def format_timestamp_short(timestamp):
    """Converts Unix timestamp to short time string."""
    if timestamp:
        return time.strftime('%H:%M:%S', time.localtime(timestamp))
    return "N/A"

app.jinja_env.filters['format_timestamp'] = format_timestamp
app.jinja_env.filters['format_timestamp_short'] = format_timestamp_short

# ============================================================================
# ROUTES
# ============================================================================

@app.route('/')
def dashboard():
    """Renders the main trading dashboard."""
    try:
        summary_data = get_dashboard_summary()
        current_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
        
        return render_template_string(
            DASHBOARD_TEMPLATE,
            summary=summary_data,
            paper_mode=config.PAPER_MODE,
            current_time=current_time
        )
    except Exception as e:
        error_msg = f"<h1>Dashboard Error</h1><p>{str(e)}</p>"
        import traceback
        error_msg += f"<pre>{traceback.format_exc()}</pre>"
        # Log the error, but show the user something responsive
        print(f"DASHBOARD CRITICAL ERROR: {e}")
        return error_msg, 500

@app.route('/api/status')
def api_status():
    """API endpoint for system status."""
    return jsonify({
        'status': 'operational',
        'paper_mode': config.PAPER_MODE,
        'stock_trading': config.STOCK_TRADING_ENABLED,
        'crypto_trading': config.CRYPTO_TRADING_ENABLED,
        'timestamp': int(time.time()),
        'scheduler_running': scheduler_started and scheduler.running
    })

@app.route('/api/summary')
def api_summary():
    """API endpoint for dashboard data (JSON)."""
    try:
        summary = get_dashboard_summary()
        return jsonify(summary)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ============================================================================
# STARTUP & SHUTDOWN
# ============================================================================

def shutdown_scheduler():
    """Gracefully shutdown the scheduler."""
    global scheduler_started
    if scheduler_started and scheduler.running:
        print("\n🛑 Shutting down scheduler...")
        scheduler.shutdown()
        scheduler_started = False
        print("✅ Scheduler stopped")

# Register the shutdown function to run when the app exits
import atexit
atexit.register(shutdown_scheduler)

# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    # Start the background jobs
    start_scheduled_jobs()
    
    # Run Flask app
    try:
        print(f"\n🌐 Starting dashboard on http://0.0.0.0:{config.DASHBOARD_PORT}")
        print("Press CTRL+C to stop\n")
        
        # Use use_reloader=False to prevent scheduler jobs from running twice
        app.run(
            host='0.0.0.0',
            port=config.DASHBOARD_PORT,
            debug=config.DASHBOARD_DEBUG,
            use_reloader=False 
        )
    except KeyboardInterrupt:
        print("\n👋 Shutting down gracefully...")
        # atexit will handle the scheduler shutdown

