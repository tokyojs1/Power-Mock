"""
Command-Line Interface (CLI) entrypoint for power-mock.
Developed by Power Development.
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Optional, Sequence

import uvicorn

from power_mock import __author__, __title__, __version__
from power_mock.core.storage import RouteStorage, RouteStorageError
from power_mock.web.app import create_app


def resolve_port(cli_port: Optional[int]) -> int:
    """Resolve port from CLI flag or PORT environment variable, validating range."""
    if cli_port is not None:
        port = cli_port
    else:
        env_port = os.environ.get("PORT", "").strip()
        if env_port:
            try:
                port = int(env_port)
            except ValueError as exc:
                raise ValueError(f"قيمة متغير البيئة PORT غير صالحة: '{env_port}'") from exc
        else:
            port = 8000

    if not (1 <= port <= 65535):
        raise ValueError(f"رقم المنفذ غير صالح: {port}. يجب أن يكون بين 1 و 65535.")
    return port


def is_port_available(host: str, port: int) -> bool:
    """Check whether a TCP port can be bound on the given host."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def open_browser_safely(url: str, delay_seconds: float = 1.0) -> None:
    """Attempt to open the dashboard URL in the default browser without crashing on failure."""

    def _open() -> None:
        try:
            webbrowser.open(url, new=2)
        except Exception:
            pass

    timer = threading.Timer(delay_seconds, _open)
    timer.daemon = True
    timer.start()


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for power-mock."""
    parser = argparse.ArgumentParser(
        prog=__title__,
        description=f"Power Development v{__version__} — محاكي واجهات برمجة (API Mock Server)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="عنوان الاستضافة (الافتراضي: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="رقم المنفذ (الافتراضي: 8000 أو قيمة متغير البيئة PORT)",
    )
    parser.add_argument(
        "--routes",
        default="routes.json",
        help="مسار ملف المسارات JSON (الافتراضي: routes.json)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="تعطيل فتح لوحة التحكم تلقائياً في المتصفح عند التشغيل",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{__title__} {__version__} (Developed by {__author__})",
    )
    return parser


def print_banner(host: str, port: int, routes_path: Path) -> None:
    """Print startup banner with Power Development branding and URLs."""
    display_host = "127.0.0.1" if host == "0.0.0.0" else host
    base_url = f"http://{display_host}:{port}"
    print("=" * 64)
    print(f"  {__title__} v{__version__}  |  Developed by {__author__}")
    print("=" * 64)
    print(f"  * Mock Server   : {base_url}")
    print(f"  * Dashboard UI  : {base_url}/_power_mock/ui  (or {base_url}/_ui)")
    print(f"  * Routes File   : {routes_path}")
    print("=" * 64)
    print("  Press CTRL+C to stop the server.\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point for power-mock."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        port = resolve_port(args.port)
    except ValueError as exc:
        print(f"[خطأ] {exc}", file=sys.stderr)
        return 1

    routes_path = Path(args.routes).resolve()
    try:
        storage = RouteStorage(routes_path)
    except RouteStorageError as exc:
        print(f"[خطأ في ملف المسارات] {exc}", file=sys.stderr)
        return 1

    if not is_port_available(args.host, port):
        print(
            f"[خطأ] المنفذ {port} على العنوان {args.host} مستخدم بالفعل أو غير متاح. "
            "جرّب استخدام منفذ آخر عبر --port.",
            file=sys.stderr,
        )
        return 1

    app = create_app(storage)
    print_banner(args.host, port, routes_path)

    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    dashboard_url = f"http://{display_host}:{port}/_power_mock/ui"
    if not args.no_browser:
        open_browser_safely(dashboard_url)

    try:
        uvicorn.run(app, host=args.host, port=port, log_level="info")
    except OSError as exc:
        print(f"[خطأ في تشغيل الخادم] {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nتم إيقاف خادم Power Development بنجاح.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
