"""
web_main.py — Web server entry point for AIRefiner.

Usage:
    python web_main.py             # runs on http://localhost:5000
    python web_main.py --port 8080 # custom port
    python web_main.py --host 0.0.0.0  # expose on the LAN (no authentication!)

CLI mode is unchanged:
    python main.py
"""

import argparse

from web.app import create_app


def parse_args():
    parser = argparse.ArgumentParser(description='AIRefiner Web Server')
    parser.add_argument(
        '--host', default='127.0.0.1',
        help='Host to bind to (default: 127.0.0.1, this machine only). '
             'Use 0.0.0.0 to expose on the network — the API has no authentication.',
    )
    parser.add_argument('--port', type=int, default=5000, help='Port to listen on (default: 5000)')
    parser.add_argument('--debug', action='store_true', help='Enable Flask debug mode')
    return parser.parse_args()


_LOOPBACK_HOSTS = {'127.0.0.1', 'localhost', '::1'}


def warn_if_unsafe(host: str, debug: bool) -> None:
    """Warn loudly when the server is reachable beyond this machine."""
    if host in _LOOPBACK_HOSTS:
        return
    print(f"⚠️  Binding to {host}: anyone who can reach this machine can use your API keys "
          "(the web API has no authentication).")
    if debug:
        print("🚨 --debug on a non-loopback host exposes the Werkzeug debugger, which allows "
              "REMOTE CODE EXECUTION. Only do this on a trusted, isolated network.")


if __name__ == '__main__':
    args = parse_args()
    warn_if_unsafe(args.host, args.debug)
    app = create_app()
    print(f"\n🌐 AIRefiner Web UI starting at http://{args.host}:{args.port}")
    print("   CLI mode still works: python main.py\n")
    app.run(host=args.host, port=args.port, debug=args.debug)
