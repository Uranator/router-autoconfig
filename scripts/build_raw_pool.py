#!/usr/bin/env python3
"""
Subscription Pipeline for Router-Autoconfig (GitHub Actions side)
Fetches VLESS/Hysteria2/Shadowsocks/Trojan configs from 10 public sources,
parses, validates protocol requirements, deduplicates by IP, outputs RAW candidate pool.

This runs in GitHub Actions (US/EU) - NO PING TESTS HERE.
Ping testing happens on the router in Russia.

Outputs:
- generated/raw-nodes.txt (Base64, all parsed valid nodes)
- generated/raw-nodes_plain.txt (plain text)

Usage:
    python scripts/build_raw_pool.py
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
import aiohttp


# ──────────────────────────────────────────────────────────────
# 10 Verified Sources
# ──────────────────────────────────────────────────────────────
SOURCES = [
    {"name": "0xRadikal-Verified", "url": "https://raw.githubusercontent.com/0xRadikal/Free-v2ray-Configs/main/verified/configs_base64.txt", "format": "base64"},
    {"name": "epodonios-v2ray", "url": "https://raw.githubusercontent.com/epodonios/v2ray-configs/main/All_Configs_Sub.txt", "format": "base64"},
    {"name": "free-nodes-v2rayfree", "url": "https://raw.githubusercontent.com/free-nodes/v2rayfree/main/v202602242", "format": "base64"},
    {"name": "pog7x-vpn-configs", "url": "https://raw.githubusercontent.com/pog7x/vpn-configs/main/vless.txt", "format": "plain"},
    {"name": "gfpcom-free-proxy", "url": "https://raw.githubusercontent.com/gfpcom/free-proxy-list/main/v2ray.txt", "format": "plain"},
    {"name": "mahdibland-V2RayAggregator", "url": "https://raw.githubusercontent.com/mahdibland/V2RayAggregator/master/sub/sub_merge_base64.txt", "format": "base64"},
    {"name": "ermaozi-get_subscribe", "url": "https://raw.githubusercontent.com/ermaozi/get_subscribe/main/subscribe/v2ray.txt", "format": "base64"},
    {"name": "aiboboxx-v2rayfree", "url": "https://raw.githubusercontent.com/aiboboxx/v2rayfree/main/v2", "format": "base64"},
    {"name": "Pawdroid-Free-servers", "url": "https://raw.githubusercontent.com/Pawdroid/Free-servers/main/sub", "format": "base64"},
    {"name": "w1770946466-Auto_proxy", "url": "https://raw.githubusercontent.com/w1770946466/Auto_proxy/main/Long_term_subscription_num", "format": "base64"},
]

# ──────────────────────────────────────────────────────────────
# Target Protocols & Parameters (User Requirements)
# ──────────────────────────────────────────────────────────────
SUPPORTED_PROTOCOLS = {"vless", "hysteria2", "shadowsocks", "trojan"}

URL_PATTERNS = [
    (r"vless://([^\s]+)", "vless"),
    (r"hysteria2://([^\s]+)", "hysteria2"),
    (r"ss://([^\s]+)", "shadowsocks"),
    (r"trojan://([^\s]+)", "trojan"),
]


# ──────────────────────────────────────────────────────────────
# Validation Functions
# ──────────────────────────────────────────────────────────────

def validate_vless_node(node: "ProxyNode") -> bool:
    """Validate VLESS node matches our requirements"""
    if node.protocol != "vless":
        return False
    
    # Must be Reality or TLS
    if not (node.reality or node.tls):
        return False
    
    # Transport must be tcp, grpc, or xhttp
    if node.type_ not in ["tcp", "grpc", "xhttp"]:
        return False
    
    # Reality must have pbk and sid
    if node.reality:
        if not node.pbk or not node.sid:
            return False
    
    # Flow should be xtls-rprx-vision for Reality
    if node.reality and node.flow not in ["xtls-rprx-vision", "xtls-rprx-vision-udp443"]:
        # Allow but warn
        pass
    
    # Fingerprint must be chrome/edge/safari/firefox for Reality
    if node.reality and node.fp not in ["chrome", "edge", "safari", "firefox"]:
        return False
    
    # Must have sni for Reality/TLS
    if not node.sni:
        return False
    
    return True


def validate_hysteria2_node(node: "ProxyNode") -> bool:
    """Validate Hysteria2 node"""
    if node.protocol != "hysteria2":
        return False
    # Must have auth/password
    if not (node.auth or node.password):
        return False
    # Must have sni for TLS
    if not node.sni:
        return False
    # ObFS should be salamander or none
    if node.obfs and node.obfs not in ["salamander", "none"]:
        return False
    return True


def validate_trojan_node(node: "ProxyNode") -> bool:
    """Validate Trojan node"""
    if node.protocol != "trojan":
        return False
    if not node.tls:
        return False
    if not node.sni:
        return False
    if node.fp not in ["chrome", "edge", "safari", "firefox"]:
        return False
    return True


def validate_node(node: "ProxyNode") -> bool:
    """Validate node against our protocol requirements"""
    if node.protocol == "vless":
        return validate_vless_node(node)
    elif node.protocol == "hysteria2":
        return validate_hysteria2_node(node)
    elif node.protocol == "trojan":
        return validate_trojan_node(node)
    elif node.protocol == "shadowsocks":
        # SS 2022 is acceptable
        return True
    return False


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
# Validation Functions
# ──────────────────────────────────────────────────────────────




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
# Validation Functions
# ──────────────────────────────────────────────────────────────




# ──────────────────────────────────────────────────────────────
# Parsers
# ──────────────────────────────────────────────────────────────
SUPPORTED_PROTOCOLS = {"vless", "hysteria2", "shadowsocks", "trojan"}

URL_PATTERNS = [
    (r"vless://([^\s]+)", "vless"),
    (r"hysteria2://([^\s]+)", "hysteria2"),
    (r"ss://([^\s]+)", "shadowsocks"),
    (r"trojan://([^\s]+)", "trojan"),
]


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
# Main Pipeline (GitHub Actions side - NO PING TESTS)
# ──────────────────────────────────────────────────────────────
async def fetch_source(session: aiohttp.ClientSession, source: dict) -> List[str]:
    print(f"Fetching {source['name']}...")
    try:
        async with session.get(source["url"], timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                print(f"  Error: HTTP {resp.status}")
                return []
            content = await resp.text()

        if source["format"] == "base64":
            try:
                decoded = base64.b64decode(content).decode("utf-8")
                lines = [l.strip() for l in decoded.splitlines() if l.strip()]
            except Exception:
                lines = [l.strip() for l in content.splitlines() if l.strip()]
        else:
            lines = [l.strip() for l in content.splitlines() if l.strip()]

        urls = []
        for line in lines:
            for pattern, proto in URL_PATTERNS:
                if re.match(pattern, line.strip()):
                    if proto in SUPPORTED_PROTOCOLS:
                        urls.append(line.strip())
                    break

        print(f"  {source['name']}: {len(urls)} nodes")
        return urls
    except Exception as e:
        print(f"  Error: {e}")
        return []


async def main():
    parser = argparse.ArgumentParser(description="Build RAW candidate pool from 10 sources (GitHub Actions side)")
    parser.add_argument("-o", "--output", default="generated/raw-nodes.txt", help="Output file (Base64)")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    args = parser.parse_args()

    print("=" * 60)
    print("RAW NODE POOL BUILDER (GitHub Actions side)")
    print("=" * 60)

    # 1. Fetch all sources
    print("\n📥 Fetching sources...")
    all_urls = []
    async with aiohttp.ClientSession() as session:
        tasks = [fetch_source(session, src) for src in SOURCES]
        results = await asyncio.gather(*tasks)
        for src, urls in zip(SOURCES, results):
            all_urls.extend(urls)

    print(f"\nTotal URLs collected: {len(all_urls)}")

    # 2. Parse all URLs with validation
    print("\n🔍 Parsing URLs with protocol validation...")
    all_nodes = []
    seen_ips: Set[str] = set()

    for url in all_urls:
        node = parse_proxy_line(url)
        if node:
            if not validate_node(node):
                continue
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

    print(f"Parsed {len(all_nodes)} unique VALID nodes (deduped by IP)")

    if not all_nodes:
        print("❌ No valid nodes found!")
        sys.exit(1)

    # 3. Output RAW pool (all valid nodes, no ping filtering)
    print(f"\n📦 RAW pool: {len(all_nodes)} valid nodes")
    for i, node in enumerate(all_nodes[:10], 1):
        proto_info = f"{node.protocol}"
        if node.protocol == "vless":
            proto_info += f" ({node.type_})"
            if node.reality:
                proto_info += " REALITY"
            elif node.tls:
                proto_info += " TLS"
        print(f"  {i:2d}. {node.name[:50]:50s} {node.server}:{node.port} ({proto_info})")
    if len(all_nodes) > 10:
        print(f"  ... and {len(all_nodes) - 10} more")

    # 4. Output
    output_lines = [node.to_url() for node in all_nodes]
    output_content = "\n".join(output_lines)
    encoded = base64.b64encode(output_content.encode("utf-8")).decode("ascii")

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w") as f:
        f.write(encoded)

    plain_output = args.output.replace(".txt", "_plain.txt")
    with open(plain_output, "w") as f:
        f.write("\n".join(output_lines))

    print(f"\n✅ Written {len(all_nodes)} VALID raw nodes to {args.output}")
    print(f"   Plain: {plain_output}")
    print(f"   Raw URL: https://raw.githubusercontent.com/Uranator/router-autoconfig/main/{args.output}")
    print(f"\n⚠️  NOTE: This is RAW pool. Ping testing MUST run on router in Russia!")


if __name__ == "__main__":
    import aiohttp
    import urllib.parse
    asyncio.run(main())