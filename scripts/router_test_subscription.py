#!/usr/bin/env python3
"""
Router-side subscription tester (runs ON THE ROUTER in Russia)
Downloads raw node pool from GitHub, tests ping from Russia + connectivity via proxy,
outputs final mix.txt for clients.

Usage:
    python router_test_subscription.py --raw-url https://raw.githubusercontent.com/Uranator/router-autoconfig/main/generated/raw-nodes.txt --output /www/mix.txt

Cron on router (every 30 minutes):
    */30 * * * * /usr/bin/python3 /path/to/router_test_subscription.py --raw-url https://raw.githubusercontent.com/Uranator/router-autoconfig/main/generated/raw-nodes.txt --output /www/mix.txt
"""

import argparse
import asyncio
import base64
import json
import os
import re
import socket
import sys
import urllib.parse
from dataclasses import dataclass
from typing import List, Optional, Set


# ──────────────────────────────────────────────────────────────
# Configuration (Router in Russia)
# ──────────────────────────────────────────────────────────────
MAX_NODES = 30
PING_TIMEOUT_MS = 1000
RUSSIA_TEST_TIMEOUT_S = 10
CONNECTIVITY_TEST_TIMEOUT_S = 10
CONCURRENT_TESTS = 20

SUPPORTED_PROTOCOLS = {"vless", "hysteria2", "shadowsocks", "trojan"}

# Russia accessibility test endpoints
RUSSIA_TEST_URLS = [
    "http://www.yandex.ru/robots.txt",
    "https://www.google.com/generate_204",
    "https://www.gosuslugi.ru/",
    "https://vk.com/",
]

# Basic connectivity test
CONNECTIVITY_TEST_URL = "http://www.gstatic.com/generate_204"

SUPPORTED_PROTOCOLS = {"vless", "hysteria2", "shadowsocks", "trojan"}

URL_PATTERNS = [
    (r"vless://([^\s]+)", "vless"),
    (r"hysteria2://([^\s]+)", "hysteria2"),
    (r"ss://([^\s]+)", "shadowsocks"),
    (r"trojan://([^\s]+)", "trojan"),
]


# ──────────────────────────────────────────────────────────────
# Data Classes
# ──────────────────────────────────────────────────────────────
@dataclass
class ProxyNode:
    name: str
    server: str
    port: int
    protocol: str
    uuid: Optional[str] = None
    password: Optional[str] = None
    auth: Optional[str] = None
    flow: Optional[str] = None
    tls: bool = True
    sni: Optional[str] = None
    reality: bool = False
    pbk: Optional[str] = None
    sid: Optional[str] = None
    fp: str = "chrome"
    type_: str = "tcp"
    path: Optional[str] = None
    host: Optional[str] = None
    obfs: Optional[str] = None
    raw: str = ""
    ping_ms: Optional[int] = None
    russia_ok: bool = False
    connectivity_ok: bool = False

    def to_url(self) -> str:
        if self.protocol == "vless":
            return self.to_vless_url()
        elif self.protocol == "hysteria2":
            return self.to_hysteria2_url()
        elif self.protocol == "shadowsocks":
            return self.to_shadowsocks_url()
        elif self.protocol == "trojan":
            return self.to_trojan_url()
        return ""

    def to_vless_url(self) -> str:
        params = {
            "type": self.type_, "security": "reality" if self.reality else ("tls" if self.tls else "none"),
            "flow": self.flow or "", "sni": self.sni or "", "fp": self.fp,
            "pbk": self.pbk or "", "sid": self.sid or "",
            "path": self.path or "", "host": self.host or "",
        }
        params = {k: v for k, v in params.items() if v}
        query = urllib.parse.urlencode(params)
        return f"vless://{self.uuid}@{self.server}:{self.port}?{query}#{urllib.parse.quote(self.name)}"

    def to_hysteria2_url(self) -> str:
        params = {"obfs": self.obfs or "salamander", "password": self.auth or self.password or "",
                  "sni": self.sni or "", "alpn": "h3"}
        params = {k: v for k, v in params.items() if v}
        query = urllib.parse.urlencode(params)
        auth = self.auth or self.password or ""
        return f"hysteria2://{auth}@{self.server}:{self.port}?{query}#{urllib.parse.quote(self.name)}"

    def to_shadowsocks_url(self) -> str:
        userinfo = base64.b64encode(f"{self.password}".encode()).decode()
        return f"ss://{userinfo}@{self.server}:{self.port}#{urllib.parse.quote(self.name)}"

    def to_trojan_url(self) -> str:
        params = {"security": "tls", "sni": self.sni or "", "fp": self.fp,
                  "type": self.type_, "path": self.path or "", "host": self.host or ""}
        params = {k: v for k, v in params.items() if v}
        query = urllib.parse.urlencode(params)
        return f"trojan://{self.password}@{self.server}:{self.port}?{query}#{urllib.parse.quote(self.name)}"


# ──────────────────────────────────────────────────────────────
# Parsers
# ──────────────────────────────────────────────────────────────
URL_PATTERNS = [
    (r"vless://([^\s]+)", "vless"),
    (r"hysteria2://([^\s]+)", "hysteria2"),
    (r"ss://([^\s]+)", "shadowsocks"),
    (r"trojan://([^\s]+)", "trojan"),
]

SUPPORTED_PROTOCOLS = {"vless", "hysteria2", "shadowsocks", "trojan"}


def parse_vless_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "vless": return None
        userinfo = parsed.netloc
        if "@" not in userinfo: return None
        uuid, hostport = userinfo.split("@", 1)
        if ":" not in hostport: return None
        server, port_str = hostport.rsplit(":", 1)
        port = int(port_str)
        params = urllib.parse.parse_qs(parsed.query)
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"{server}:{port}"

        node = ProxyNode(name=name, server=server, port=port, protocol="vless", uuid=uuid, raw=url)
        node.flow = params.get("flow", [None])[0]
        security = params.get("security", ["tls"])[0]
        node.tls = security in ("tls", "reality")
        node.reality = security == "reality"
        node.sni = params.get("sni", [None])[0]
        node.pbk = params.get("pbk", [None])[0]
        node.sid = params.get("sid", [None])[0]
        node.fp = params.get("fp", ["chrome"])[0]
        node.type_ = params.get("type", ["tcp"])[0]
        node.path = params.get("path", [None])[0]
        node.host = params.get("host", [None])[0]
        return node
    except Exception:
        return None


def parse_hysteria2_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "hysteria2": return None
        userinfo = parsed.netloc
        if "@" not in userinfo: return None
        auth, hostport = userinfo.split("@", 1)
        if ":" not in hostport: return None
        server, port_str = hostport.rsplit(":", 1)
        port = int(port_str)
        params = urllib.parse.parse_qs(parsed.query)
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"{server}:{port}"

        node = ProxyNode(name=name, server=server, port=port, protocol="hysteria2", auth=auth, raw=url)
        node.sni = params.get("sni", [None])[0]
        node.obfs = params.get("obfs", ["salamander"])[0]
        return node
    except Exception:
        return None


def parse_shadowsocks_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "ss": return None
        userinfo = parsed.netloc
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else ""
        b64 = userinfo.split("@")[0] if "@" in userinfo else userinfo
        b64 += "=" * ((4 - len(b64) % 4) % 4)
        decoded = base64.b64decode(b64).decode("utf-8")

        if "@" in decoded:
            auth, hostport = decoded.rsplit("@", 1)
            method_password = auth.split(":", 1)
            password = method_password[1] if len(method_password) > 1 else auth
            server, port_str = hostport.rsplit(":", 1)
        else:
            method_password = decoded.split(":", 1)
            password = method_password[1] if len(method_password) > 1 else decoded
            if "@" in userinfo:
                hostport = userinfo.split("@", 1)[1]
                server, port_str = hostport.rsplit(":", 1)
            else:
                return None
        port = int(port_str)
        if not name: name = f"{server}:{port}"

        node = ProxyNode(name=name, server=server, port=port, protocol="shadowsocks", password=password, raw=url)
        return node
    except Exception:
        return None


def parse_trojan_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "trojan": return None
        userinfo = parsed.netloc
        if "@" not in userinfo: return None
        password, hostport = userinfo.split("@", 1)
        if ":" not in hostport: return None
        server, port_str = hostport.rsplit(":", 1)
        port = int(port_str)
        params = urllib.parse.parse_qs(parsed.query)
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"{server}:{port}"

        node = ProxyNode(name=name, server=server, port=port, protocol="trojan", password=password, raw=url)
        node.tls = True
        node.sni = params.get("sni", [None])[0]
        node.fp = params.get("fp", ["chrome"])[0]
        node.type_ = params.get("type", ["tcp"])[0]
        node.path = params.get("path", [None])[0]
        node.host = params.get("host", [None])[0]
        return node
    except Exception:
        return None


def parse_proxy_line(line: str) -> Optional[ProxyNode]:
    line = line.strip()
    if not line or line.startswith("#"): return None
    for pattern, proto in URL_PATTERNS:
        match = re.match(pattern, line)
        if match:
            full_url = match.group(0)
            if proto == "vless": return parse_vless_url(full_url)
            elif proto == "hysteria2": return parse_hysteria2_url(full_url)
            elif proto == "shadowsocks": return parse_shadowsocks_url(full_url)
            elif proto == "trojan": return parse_trojan_url(full_url)
    return None


# ──────────────────────────────────────────────────────────────
# Network Tests (run on router in Russia)
# ──────────────────────────────────────────────────────────────
async def test_tcp_ping(host: str, port: int, timeout_ms: int = 1000) -> Optional[int]:
    """Test TCP handshake latency from router in Russia"""
    try:
        start = asyncio.get_event_loop().time()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout_ms / 1000.0)
        await asyncio.get_event_loop().sock_connect(sock, (host, port))
        elapsed = int((asyncio.get_event_loop().time() - start) * 1000)
        sock.close()
        return elapsed
    except (socket.timeout, ConnectionRefusedError, OSError, asyncio.TimeoutError):
        return None
    except Exception:
        return None


async def test_russia_access(proxy_url: str) -> bool:
    """Test if proxy can access Russian endpoints (yandex, gosuslugi, vk)"""
    for url in RUSSIA_TEST_URLS:
        try:
            cmd = [
                "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
                "--max-time", str(RUSSIA_TEST_TIMEOUT_S),
                "--connect-timeout", "5",
                "-x", proxy_url,
                url,
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=RUSSIA_TEST_TIMEOUT_S + 2)
            output = stdout.decode().strip()
            if output in ("200", "204", "301", "302", "403"):
                return True
        except Exception:
            continue
    return False


async def test_basic_connectivity(proxy_url: str) -> bool:
    """Test basic internet connectivity via proxy"""
    try:
        cmd = [
            "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
            "--max-time", "10",
            "--connect-timeout", "5",
            "-x", proxy_url,
            "http://www.gstatic.com/generate_204",
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=12)
        output = stdout.decode().strip()
        return output == "204"
    except Exception:
        return False


async def test_node(node: ProxyNode) -> ProxyNode:
    # 1. TCP Ping from Russia
    ping = await test_tcp_ping(node.server, node.port, PING_TIMEOUT_MS)
    node.ping_ms = ping

    if ping is None or ping >= PING_TIMEOUT_MS:
        return node

    # 2. Russia Accessibility Test (yandex, gosuslugi, vk)
    proxy_url = node.to_url()
    if proxy_url:
        node.russia_ok = await test_russia_access(proxy_url)

    # 3. Basic connectivity test
    if proxy_url:
        node.connectivity_ok = await test_basic_connectivity(proxy_url)

    return node


# ──────────────────────────────────────────────────────────────
# Main Pipeline (Router side)
# ──────────────────────────────────────────────────────────────
async def fetch_raw_pool(raw_url: str) -> List[str]:
    """Download raw node pool from GitHub"""
    import aiohttp
    print(f"📥 Downloading raw pool from {raw_url}...")
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(raw_url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status != 200:
                    raise Exception(f"HTTP {resp.status}")
                content = await resp.text()
        # Try base64 decode
        try:
            decoded = base64.b64decode(content).decode("utf-8")
            lines = [l.strip() for l in decoded.splitlines() if l.strip()]
        except Exception:
            lines = [l.strip() for l in content.splitlines() if l.strip()]
        print(f"Downloaded {len(lines)} raw nodes")
        return lines
    except Exception as e:
        print(f"❌ Failed to download raw pool: {e}")
        return []


async def main():
    parser = argparse.ArgumentParser(description="Router-side subscription tester (runs in Russia)")
    parser.add_argument("--raw-url", default="https://raw.githubusercontent.com/Uranator/router-autoconfig/main/generated/raw-nodes.txt", help="Raw nodes URL")
    parser.add_argument("-o", "--output", default="/www/mix.txt", help="Output file")
    parser.add_argument("--max-nodes", type=int, default=30, help="Max nodes in output")
    parser.add_argument("--concurrency", type=int, default=20, help="Concurrent tests")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    args = parser.parse_args()

    print("=" * 60)
    print("ROUTER-SIDE SUBSCRIPTION TESTER (Russia)")
    print("=" * 60)

    # 1. Download raw pool
    raw_lines = await fetch_raw_pool(args.raw_url)
    if not raw_lines:
        print("❌ Failed to download raw pool")
        sys.exit(1)

    # 2. Parse all URLs
    print("\n🔍 Parsing URLs...")
    all_nodes = []
    seen_ips: Set[str] = set()

    for url in raw_lines:
        node = parse_proxy_line(url)
        if node:
            try:
                resolved = await asyncio.get_event_loop().getaddrinfo(node.server, None, family=socket.AF_INET)
                ips = [r[4][0] for r in resolved]
                if ips:
                    node_ip = ips[0]
                    if node_ip in seen_ips:
                        continue
                    seen_ips.add(node_ip)
            except Exception:
                pass
            if node.protocol in SUPPORTED_PROTOCOLS:
                all_nodes.append(node)

    print(f"Parsed {len(all_nodes)} unique nodes (deduped by IP)")

    if not all_nodes:
        print("❌ No valid nodes found!")
        sys.exit(1)

    # 3. Test nodes (ping + Russia access + connectivity)
    print(f"\n🧪 Testing {len(all_nodes)} nodes from Russia (concurrency={args.concurrency})...")
    semaphore = asyncio.Semaphore(args.concurrency)

    async def test_with_semaphore(node: ProxyNode):
        async with semaphore:
            return await test_node(node)

    tasks = [test_with_semaphore(node) for node in all_nodes]
    tested_nodes = await asyncio.gather(*tasks)

    # 4. Filter: ping < 1000ms AND Russia access OK AND connectivity OK
    working = [n for n in tested_nodes if n.ping_ms is not None and n.ping_ms < PING_TIMEOUT_MS and n.russia_ok and n.connectivity_ok]
    print(f"\n✅ Working nodes (ping<{PING_TIMEOUT_MS}ms + Russia OK + connectivity OK): {len(working)}")

    if not working:
        print("❌ No working nodes found! Falling back to ping-only...")
        # Fallback: just ping
        working = [n for n in tested_nodes if n.ping_ms is not None and n.ping_ms < PING_TIMEOUT_MS]
        print(f"   Fallback working nodes (ping only): {len(working)}")

    if not working:
        print("❌ No working nodes found even with fallback!")
        sys.exit(1)

    # 5. Sort by ping
    working.sort(key=lambda n: n.ping_ms if n.ping_ms is not None else 9999)

    # 6. Take top N
    selected = working[:args.max_nodes]
    print(f"\n🏆 Selected top {len(selected)} nodes:")
    for i, node in enumerate(selected, 1):
        ru = "✅RU" if node.russia_ok else "❌RU"
        conn = "✅" if node.connectivity_ok else "❌"
        print(f"  {i:2d}. {node.name[:45]:45s} {node.ping_ms:4d}ms {ru} {conn} {node.server}:{node.port} ({node.protocol})")

    # 7. Output final mix.txt
    output_lines = [node.to_url() for node in selected]
    output_content = "\n".join(output_lines)
    encoded = base64.b64encode(output_content.encode("utf-8")).decode("ascii")

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w") as f:
        f.write(encoded)

    plain_output = args.output.replace(".txt", "_plain.txt")
    with open(plain_output, "w") as f:
        f.write("\n".join(output_lines))

    print(f"\n✅ Written {len(selected)} nodes to {args.output}")
    print(f"   Plain: {plain_output}")
    print(f"\n📋 Clients can use: {args.output} (Base64) or serve via local web server")


if __name__ == "__main__":
    import aiohttp
    import urllib.parse
    asyncio.run(main())