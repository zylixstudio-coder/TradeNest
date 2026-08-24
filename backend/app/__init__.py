import os
import sys
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask
from flask_cors import CORS

from .config import Settings
from .extensions import db, migrate
from .instrument_runtime import sync_enabled_symbols_to_config
from .routes import register_blueprints
from .services.kite_token_store import apply_runtime_kite_token
from .services.broker_provider_store import apply_runtime_broker_provider
from .services.upstox_token_store import apply_runtime_upstox_token
from .services.orchestrator import TradingOrchestrator


def _configure_logging(app: Flask) -> None:
    level_name = str(app.config.get("LOG_LEVEL", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")

    has_stream = any(isinstance(h, logging.StreamHandler) for h in root_logger.handlers)
    if not has_stream:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(level)
        stream_handler.setFormatter(fmt)
        root_logger.addHandler(stream_handler)

    log_path_cfg = app.config.get("LOG_FILE_PATH")
    if log_path_cfg:
        log_path = Path(str(log_path_cfg))
        if not log_path.is_absolute():
            backend_root = Path(__file__).resolve().parent.parent
            log_path = backend_root / log_path
        log_path.parent.mkdir(parents=True, exist_ok=True)
        has_same_file = any(
            isinstance(h, RotatingFileHandler) and Path(getattr(h, "baseFilename", "")).resolve() == log_path.resolve()
            for h in root_logger.handlers
        )
        if not has_same_file:
            file_handler = RotatingFileHandler(
                log_path,
                maxBytes=int(app.config.get("LOG_FILE_MAX_BYTES", 10 * 1024 * 1024)),
                backupCount=int(app.config.get("LOG_FILE_BACKUP_COUNT", 5)),
                encoding="utf-8",
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(fmt)
            root_logger.addHandler(file_handler)


def _config_bool(config: dict, key: str, default: bool = False) -> bool:
    raw = config.get(key, default)
    if isinstance(raw, bool):
        return raw
    return str(raw).lower() == "true"


def _warn_risky_runtime_config(app: Flask) -> None:
    if not _config_bool(app.config, "ENABLE_TRADE_EVAL", False):
        return
    logger = logging.getLogger("trading_bot.config")
    if _config_bool(app.config, "SANDBOX_MODE", False):
        logger.warning("CONFIG_WARNING SANDBOX_MODE=true while trade evaluation is enabled")
    if _config_bool(app.config, "V1_ALLOW_OUTSIDE_SESSION", False):
        logger.warning("CONFIG_WARNING V1_ALLOW_OUTSIDE_SESSION=true while trade evaluation is enabled")
    if _config_bool(app.config, "V1_GREEKS_SKIP_IF_MISSING", False):
        logger.warning("CONFIG_WARNING V1_GREEKS_SKIP_IF_MISSING=true; missing option Greeks will not block entries")
    max_trades = int(app.config.get("MAX_TRADES_PER_DAY", 3))
    if max_trades > 20:
        logger.warning("CONFIG_WARNING MAX_TRADES_PER_DAY=%s is unusually high", max_trades)


def create_app(debug: bool | None = None) -> Flask:
    app = Flask(__name__)
    if debug is not None:
        app.debug = debug
    app.config.from_mapping(Settings().as_dict())
    _configure_logging(app)
    _warn_risky_runtime_config(app)
    CORS(app)

    db.init_app(app)
    migrate.init_app(app, db)
    register_blueprints(app)

    with app.app_context():
        try:
            sync_enabled_symbols_to_config(db.session, app.config)
            db.session.commit()
        except Exception:
            db.session.rollback()
        apply_runtime_broker_provider(app.config)
        apply_runtime_kite_token(app.config)
        apply_runtime_upstox_token(app.config)

    orchestrator = TradingOrchestrator(app)
    app.extensions["trading_orchestrator"] = orchestrator
    # Flask debug reloader starts two processes; only run loop in child.
    is_reloader_child = os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    should_start_loop = is_reloader_child if app.debug else True
    if "db" not in sys.argv and should_start_loop:
        orchestrator.start_if_enabled()

    return app
