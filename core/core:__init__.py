# Core trading system modules

from .database import (
    initialize_database,
    get_db_connection,
    insert_price_data,
    fetch_latest_prices,
    get_latest_price,
    insert_signal,
    get_latest_signal,
    create_trade_memory,
    close_trade_memory,
    get_trade_statistics,
    insert_trade_action,
    get_dashboard_summary
)

from .api_clients import (
    get_stock_client,
    get_crypto_client,
    AlpacaClient,
    BinanceClient
)

from .risk_manager import (
    kelly_criterion,
    calculate_position_size,
    calculate_stop_loss,
    calculate_take_profit,
    can_execute_trade,
    position_tracker,
    emergency_stop
)

__all__ = [
    'initialize_database',
    'get_db_connection',
    'get_stock_client',
    'get_crypto_client',
    'kelly_criterion',
    'calculate_position_size',
    'can_execute_trade',
    'get_dashboard_summary'
]

