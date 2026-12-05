"""HTTP protections and configurable shared rate limiting."""

import os

from flask import jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from limits.errors import StorageError
from redis.exceptions import RedisError
from werkzeug.middleware.proxy_fix import ProxyFix


def configure_security(app):
    on_render = os.getenv("RENDER", "").lower() == "true"
    secure_cookies = os.getenv(
        "COOKIE_SECURE", "true" if on_render else "false"
    ).lower() == "true"
    if on_render and not secure_cookies:
        raise RuntimeError("Render deployments require COOKIE_SECURE=true.")
    app.config["SESSION_COOKIE_SECURE"] = secure_cookies

    # Trust only explicitly configured rightmost proxy values, never host headers.
    proxy_for = int(os.getenv("TRUSTED_PROXY_FOR", "0"))
    proxy_proto = int(os.getenv("TRUSTED_PROXY_PROTO", "0"))
    if proxy_for < 0 or proxy_proto < 0:
        raise ValueError("Trusted proxy counts must be non-negative.")
    app.wsgi_app = ProxyFix(
        app.wsgi_app, x_for=proxy_for, x_proto=proxy_proto,
        x_host=0, x_port=0, x_prefix=0,
    )

    storage_uri = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    if not storage_uri.startswith(("redis://", "rediss://")) and storage_uri != "memory://":
        raise ValueError("RATELIMIT_STORAGE_URI must use redis://, rediss:// or memory://.")
    if storage_uri == "memory://":
        app.logger.warning("Rate limits are per-process; configure Redis before scaling.")
    if on_render and proxy_for == 0:
        app.logger.warning("Client IP proxy trust is unset; verify Render's proxy chain.")

    limiter = Limiter(
        get_remote_address, app=app, storage_uri=storage_uri,
        strategy="moving-window", key_prefix="cybersec-attendance",
        default_limits=[], headers_enabled=True,
        swallow_errors=False, in_memory_fallback_enabled=False,
        storage_options=(
            {"socket_connect_timeout": 2, "socket_timeout": 2}
            if storage_uri != "memory://" else {}
        ),
    )

    @app.errorhandler(429)
    def rate_limit_exceeded(error):
        message = (
            "Too many attempts. Wait a minute and try again."
            if request.endpoint == "admin_login"
            else "Too many requests. Wait a minute and try again."
        )
        return jsonify(status="error", message=message), 429

    @app.errorhandler(StorageError)
    @app.errorhandler(RedisError)
    def rate_limit_unavailable(error):
        # Do not bypass limits or disclose the connection URL on Redis failure.
        app.logger.error("Rate limit storage unavailable")
        return jsonify(
            status="error", message="Service temporarily unavailable. Please try again."
        ), 503

    @app.after_request
    def protect_responses(response):
        if request.path.startswith(("/admin/", "/roster/", "/attendance/")) or request.path == "/submit":
            response.headers["Cache-Control"] = "no-store"
        # Render terminates TLS at its edge. Locally, only emit HSTS over HTTPS.
        if on_render or request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    return limiter
