#!/usr/bin/env python3
"""Zero-buffering Tailscale-only TCP forwarder: <tailscale-ip>:8080 -> 127.0.0.1:8080.
Keeps qflash bound strictly to loopback (zero Wi-Fi/LAN exposure) while exposing the full
streaming OpenAI API (/v1/*), /health, and /showcase to your private Tailnet."""
import os
import socket
import subprocess
import sys
import threading

BIND_PORT = int(os.environ.get("TAILSCALE_PORT", "8080"))
UPSTREAM_HOST = os.environ.get("UPSTREAM_HOST", "127.0.0.1")
UPSTREAM_PORT = int(os.environ.get("UPSTREAM_PORT", "8080"))


def detect_tailscale_ip() -> str:
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        return sys.argv[1]
    env_host = os.environ.get("TAILSCALE_HOST", "").strip()
    if env_host:
        return env_host
    try:
        out = subprocess.check_output(["tailscale", "ip", "-4"], text=True, timeout=3.0).strip()
        if out:
            return out.splitlines()[0].strip()
    except Exception:
        pass
    raise SystemExit(
        "Could not detect Tailscale IPv4 address. Pass it as an argument "
        "(e.g. python3 tailscale_proxy.py 100.x.y.z) or set TAILSCALE_HOST."
    )


def pipe(src: socket.socket, dst: socket.socket):
    try:
        while True:
            data = src.recv(16384)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def handle(client: socket.socket):
    client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    try:
        upstream = socket.create_connection((UPSTREAM_HOST, UPSTREAM_PORT), timeout=5.0)
        upstream.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        client.close()
        return
    t1 = threading.Thread(target=pipe, args=(client, upstream), daemon=True)
    t2 = threading.Thread(target=pipe, args=(upstream, client), daemon=True)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    client.close()
    upstream.close()


def main():
    bind_host = detect_tailscale_ip()
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((bind_host, BIND_PORT))
    srv.listen(64)
    print(f"Tailscale-only proxy listening on {bind_host}:{BIND_PORT} -> {UPSTREAM_HOST}:{UPSTREAM_PORT}", flush=True)
    while True:
        c, _ = srv.accept()
        threading.Thread(target=handle, args=(c,), daemon=True).start()


if __name__ == "__main__":
    main()
