import os

from app import create_app


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


app = create_app(debug=_env_bool("APP_DEBUG", False))

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=app.debug,
        use_reloader=False,
        ssl_context="adhoc",
    )
