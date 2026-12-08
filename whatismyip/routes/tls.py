"""Certificate diagnostics; disabled by default and restricted to campus clients."""

import threading
import time
from collections import deque
from pathlib import Path

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
)
from werkzeug.exceptions import RequestEntityTooLarge

from whatismyip.db import log_metrics_event, log_page_view
from whatismyip.tls_diagnostics import (
    DiagnosticError,
    RestrictedDestination,
    inspect_certificate,
    normalize_target,
)
from whatismyip.utils import get_client_address, is_campus_ip

bp = Blueprint("tls", __name__)


class DiagnosticLimiter:
    """Bounded process-local rate and concurrency state, separate from DNS."""

    def __init__(self):
        self.lock = threading.Lock()
        self.clients = {}
        self.global_checks = deque()
        self.inflight = 0

    def acquire(
        self, client: str, per_client: int, global_limit: int, concurrent: int
    ) -> bool:
        now = time.monotonic()
        cutoff = now - 60
        with self.lock:
            while self.global_checks and self.global_checks[0] <= cutoff:
                self.global_checks.popleft()
            if len(self.global_checks) >= global_limit or self.inflight >= concurrent:
                return False
            if client not in self.clients and len(self.clients) >= 1024:
                self.clients = {
                    key: stamps
                    for key, stamps in self.clients.items()
                    if stamps[-1] > cutoff
                }
                if len(self.clients) >= 1024:
                    client = "overflow"
            stamps = self.clients.setdefault(client, deque())
            while stamps and stamps[0] <= cutoff:
                stamps.popleft()
            if len(stamps) >= per_client:
                return False
            stamps.append(now)
            self.global_checks.append(now)
            self.inflight += 1
            return True

    def release(self):
        with self.lock:
            self.inflight = max(0, self.inflight - 1)


def _client_address() -> str:
    """Select the client address exactly as the site's other campus gates do."""
    return (
        get_client_address(
            request.remote_addr, request.environ.get("HTTP_X_FORWARDED_FOR")
        )
        or ""
    )


def _allowed() -> bool:
    return current_app.config.get("TLS_DIAGNOSTICS_ENABLED", False) and is_campus_ip(
        _client_address()
    )


def _json(payload: dict, status: int = 200) -> Response:
    response = jsonify(payload)
    response.status_code = status
    response.cache_control.no_store = True
    response.cache_control.private = True
    return response


@bp.before_request
def restrict_diagnostics() -> Response | None:
    """Keep the information page public; authorize operations before DNS work."""
    enabled = current_app.config.get("TLS_DIAGNOSTICS_ENABLED", False)
    if enabled and (
        request.endpoint in {"tls.page", "tls.page_redirect"} or _allowed()
    ):
        return None
    status = 403 if enabled else 404
    if request.endpoint == "tls.check":
        if not enabled:
            message = "Certificate diagnostics is disabled."
        else:
            message = "Certificate diagnostics is available only to campus clients."
        return _json({"error": message}, status)
    abort(status)


@bp.get("/tls-diagnostics")
def page() -> Response:
    log_page_view("Certificates")
    script_version = (
        (
            Path(current_app.static_folder or current_app.root_path)
            / "js"
            / "tls-diagnostics.js"
        )
        .stat()
        .st_mtime_ns
    )
    response = current_app.make_response(
        render_template(
            "tls_diagnostics.html",
            tls_script_version=script_version,
            can_check=_allowed(),
            tls_ipv6_enabled=current_app.config.get(
                "TLS_DIAGNOSTICS_IPV6_ENABLED", False
            ),
            vpn_install_url=current_app.config.get("VPN_INSTALL_URL", ""),
        )
    )
    response.cache_control.no_store = True
    response.cache_control.private = True
    return response


@bp.get("/tls-diagnostics/")
def page_redirect() -> Response:
    return redirect("/tls-diagnostics", code=308)


@bp.post("/api/tls-diagnostics")
def check() -> Response:
    if not request.is_json:
        return _json({"error": "Send a JSON request body."}, 415)
    try:
        data = request.get_json(silent=True)
    except RequestEntityTooLarge:
        return _json({"error": "The certificate check request is too large."}, 413)
    if not isinstance(data, dict):
        return _json({"error": "Send a JSON object."}, 400)
    try:
        hostname, port = normalize_target(data.get("hostname"))
        family = data.get("family", "ipv4")
        if family not in ("ipv4", "ipv6"):
            raise DiagnosticError("Select IPv4 or IPv6.")
    except DiagnosticError as exc:
        return _json({"error": str(exc)}, 400)

    if family == "ipv6" and not current_app.config.get(
        "TLS_DIAGNOSTICS_IPV6_ENABLED", False
    ):
        return _json(
            {
                "error": "IPv6 certificate checks are not enabled on this server. Choose IPv4."
            },
            422,
        )

    limiter = current_app.extensions["tls_diagnostics_limiter"]
    if not limiter.acquire(
        str(_client_address() or request.remote_addr or "unknown"),
        current_app.config["TLS_DIAGNOSTICS_RATE_LIMIT"],
        current_app.config["TLS_DIAGNOSTICS_GLOBAL_RATE_LIMIT"],
        current_app.config["TLS_DIAGNOSTICS_MAX_CONCURRENT"],
    ):
        response = _json(
            {
                "error": "Certificate checks are busy or rate limited. Try again in one minute."
            },
            429,
        )
        response.headers["Retry-After"] = "60"
        return response
    outcome = "error"
    try:
        result = inspect_certificate(
            hostname,
            family,
            current_app.config["TLS_DIAGNOSTICS_TIMEOUT"],
            current_app.config["TLS_DIAGNOSTICS_CA_BUNDLE"],
            port,
        )
        status = result.get("validation", {}).get("status")
        if status in {"valid", "invalid"}:
            outcome = status
        return _json(result)
    except RestrictedDestination:
        return _json(
            {
                "error": f"{hostname}:{port} was blocked by the checker's destination policy."
            },
            422,
        )
    except DiagnosticError as exc:
        return _json({"error": str(exc)}, 422)
    finally:
        limiter.release()
        log_metrics_event(
            "tls_check",
            ip_version=6 if family == "ipv6" else 4,
            is_campus=True,
            tls_check_outcome=outcome,
        )
