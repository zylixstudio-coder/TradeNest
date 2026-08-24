from flask import Flask

from .kite_auth import kite_auth_bp
from .upstox_auth import upstox_auth_bp
from .positions import positions_bp
from .health import health_bp
from .instrument_settings import instrument_settings_bp
from .regime import regime_bp
from .signals import signals_bp
from .system import system_bp
from .trading_logs import trading_bp


def register_blueprints(app: Flask) -> None:
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(kite_auth_bp, url_prefix="/api")
    app.register_blueprint(upstox_auth_bp, url_prefix="/api")
    app.register_blueprint(instrument_settings_bp, url_prefix="/api")
    app.register_blueprint(positions_bp, url_prefix="/api")
    app.register_blueprint(regime_bp, url_prefix="/api")
    app.register_blueprint(signals_bp, url_prefix="/api")
    app.register_blueprint(system_bp, url_prefix="/api")
    app.register_blueprint(trading_bp, url_prefix="/api")
