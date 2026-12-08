"""Pages blueprint — static informational pages, file serving, and error handlers."""

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    make_response,
    redirect,
    render_template,
    request,
    send_from_directory,
)

from whatismyip.db import log_page_view
from whatismyip.utils import get_client_address, is_campus_ip

bp = Blueprint("pages", __name__)


def _cacheable(template: str) -> Response:
    """Render a template with a short public Cache-Control header."""
    resp = make_response(render_template(template))
    resp.cache_control.public = True
    resp.cache_control.max_age = 300
    return resp


@bp.route("/health")
def health() -> Response:
    """Lightweight health check for Docker and OpenShift probes."""
    return current_app.response_class("OK\n", status=200, mimetype="text/plain")


@bp.route("/about")
def about() -> Response:
    """Display a basic webpage with about information."""
    log_page_view("About")
    return _cacheable("about.html")


@bp.route("/about/")
def about_redirect() -> Response:
    return redirect("/about", code=308)


@bp.route("/faq")
def faq() -> Response:
    """Display the FAQ page."""
    log_page_view("FAQ")
    return _cacheable("faq.html")


@bp.route("/faq/")
def faq_redirect() -> Response:
    return redirect("/faq", code=308)


@bp.route("/speedtest")
def speedtest() -> Response:
    """Display the dedicated speed test page."""
    log_page_view("Speed Test")
    return _cacheable("speedtest.html")


@bp.route("/speedtest/")
def speedtest_redirect() -> Response:
    return redirect("/speedtest", code=308)


@bp.route("/connectivity")
def connectivity() -> Response:
    """Display the connectivity test page."""
    log_page_view("Connectivity")
    targets = current_app.config.get("CONNECTIVITY_TARGETS", [])
    status_page_url = current_app.config.get("STATUS_PAGE_URL", "")
    resp = make_response(
        render_template(
            "connectivity.html",
            connectivity_targets=targets,
            status_page_url=status_page_url,
        )
    )
    resp.cache_control.public = True
    resp.cache_control.max_age = 300
    return resp


@bp.route("/connectivity/")
def connectivity_redirect() -> Response:
    return redirect("/connectivity", code=308)


@bp.route("/dns-lookup")
def dns_lookup() -> Response:
    """Display the DNS resolver comparison page."""
    if not current_app.config.get("DNS_LOOKUP_ENABLED", False):
        abort(404)

    client_address = get_client_address(
        request.remote_addr, request.environ.get("HTTP_X_FORWARDED_FOR")
    )
    if current_app.config.get(
        "DNS_LOOKUP_PAGE_CAMPUS_ONLY", False
    ) and not is_campus_ip(client_address or ""):
        abort(403)

    log_page_view("DNS Lookup")
    resp = make_response(
        render_template(
            "dns_lookup.html",
            record_types=current_app.config.get("DNS_LOOKUP_ALLOWED_TYPES", []),
        )
    )
    if current_app.config.get("DNS_LOOKUP_PAGE_CAMPUS_ONLY", False):
        resp.cache_control.no_store = True
        resp.cache_control.private = True
    else:
        resp.cache_control.public = True
        resp.cache_control.max_age = 300
    return resp


@bp.route("/dns-lookup/")
def dns_lookup_redirect() -> Response:
    return redirect("/dns-lookup", code=308)


@bp.route("/sitemap.xml")
def sitemap() -> Response:
    """List enabled public pages using the configured canonical site URL."""
    response = _cacheable("sitemap.xml")
    response.mimetype = "application/xml"
    return response


@bp.route("/robots.txt")
def robots() -> Response:
    """Point crawlers to this deployment's configured sitemap URL."""
    response = _cacheable("robots.txt")
    response.mimetype = "text/plain"
    return response


@bp.route("/favicon.ico")
def static_from_root() -> Response:
    """Serve root-level static files."""
    return send_from_directory(
        current_app.static_folder or current_app.root_path, request.path[1:]
    )


@bp.route("/<path:filename>")
def indexnow_key_file(filename: str) -> Response:
    """Serve the IndexNow key verification file from config.toml."""
    key = current_app.config.get("INDEXNOW_KEY", "")
    if key and filename == f"{key}.txt":
        return key, 200, {"Content-Type": "text/plain; charset=utf-8"}
    abort(404)


@bp.app_errorhandler(404)
def page_not_found(e: Exception) -> tuple[str, int]:
    return render_template("404.html"), 404


@bp.app_errorhandler(500)
def internal_server_error(e: Exception) -> tuple[str, int]:
    return render_template("500.html"), 500
