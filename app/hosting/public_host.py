"""Serves the outputs/ folder locally and tunnels it through ngrok so Instagram's
Graph API (which requires a public HTTPS video_url) can fetch the finished Reel
straight off this machine, no cloud storage account needed."""
import functools
import http.server
import threading
from pathlib import Path

from app.config import OUTPUTS_DIR, settings

_server_thread: threading.Thread | None = None
_public_base_url: str | None = None
_lock = threading.Lock()


def _start_file_server() -> None:
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(OUTPUTS_DIR)
    )
    httpd = http.server.ThreadingHTTPServer(("0.0.0.0", settings.local_file_server_port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()


def ensure_public_url() -> str:
    """Starts (once) a local static file server + ngrok tunnel, returns the https base URL."""
    global _server_thread, _public_base_url
    with _lock:
        if _public_base_url:
            return _public_base_url

        _start_file_server()

        from pyngrok import ngrok

        if settings.ngrok_authtoken:
            ngrok.set_auth_token(settings.ngrok_authtoken)

        tunnel = ngrok.connect(settings.local_file_server_port, "http")
        public_url = tunnel.public_url
        if public_url.startswith("http://"):
            public_url = "https://" + public_url[len("http://"):]

        _public_base_url = public_url
        return _public_base_url


def public_url_for_file(file_path: Path) -> str:
    base_url = ensure_public_url()
    relative = Path(file_path).resolve().relative_to(OUTPUTS_DIR.resolve()).as_posix()
    return f"{base_url}/{relative}"


def shutdown() -> None:
    global _public_base_url
    from pyngrok import ngrok

    ngrok.kill()
    _public_base_url = None
