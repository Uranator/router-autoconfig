#!/usr/bin/env python3
"""
Standalone HTTP-over-proxy verification script.
Accepts a list of proxy nodes (from file or stdin), tests each via curl through the proxy
to http://www.gstatic.com/generate_204, outputs only working nodes.

Usage:
    python verify_subscription.py --input mix_plain.txt --output verified.txt
    cat mix_plain.txt | python verify_subscription.py --output verified.txt
    python verify_subscription.py --input mix.txt --base64 --output verified.txt
"""

import argparse
import asyncio
import base64
import json
import os
import re
import sys
import urllib.parse
from dataclasses import dataclass
from typing import List, Optional
import subprocess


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
    private_key: Optional[str] = None
    public_key: Optional[str] = None
    reserved: Optional[List[int]] = None
    raw: str = ""
    http_verified: bool = False
    http_verify_ms: Optional[int] = None

    def to_url(self) -> str:
        """Convert to protocol-appropriate URL"""
        if self.protocol == "vless":
            return self.to_vless_url()
        elif self.protocol == "hysteria2":
            return self.to_hysteria2_url()
        elif self.protocol == "shadowsocks":
            return self.to_shadowsocks_url()
        elif self.protocol == "trojan":
            return self.to_trojan_url()
        elif self.protocol == "vmess":
            return self.to_vmess_url()
        elif self.protocol in ("wireguard", "amneziawg"):
            return self.to_wireguard_url()
        elif self.protocol == "anytls":
            return self.to_anytls_url()
        return ""

    def to_vless_url(self) -> str:
        params = {
            "type": self.type_,
            "security": "reality" if self.reality else ("tls" if self.tls else "none"),
            "flow": self.flow or "",
            "sni": self.sni or "",
            "fp": self.fp,
            "pbk": self.pbk or "",
            "sid": self.sid or "",
            "path": self.path or "",
            "host": self.host or "",
        }
        params = {k: v for k, v in params.items() if v}
        query = urllib.parse.urlencode(params)
        return f"vless://{self.uuid}@{self.server}:{self.port}?{query}#{urllib.parse.quote(self.name)}"

    def to_hysteria2_url(self) -> str:
        params = {
            "obfs": self.obfs or "salamander",
            "password": self.auth or self.password or "",
            "sni": self.sni or "",
            "alpn": "h3",
        }
        params = {k: v for k, v in params.items() if v}
        query = urllib.parse.urlencode(params)
        return f"hysteria2://{self.auth or self.password}@{self.server}:{self.port}?{query}#{urllib.parse.quote(self.name)}"

    def to_shadowsocks_url(self) -> str:
        userinfo = base64.b64encode(f"{self.password}".encode()).decode()
        return f"ss://{userinfo}@{self.server}:{self.port}#{urllib.parse.quote(self.name)}"

    def to_trojan_url(self) -> str:
        params = {
            "security": "tls",
            "sni": self.sni or "",
            "fp": self.fp,
            "type": self.type_,
            "path": self.path or "",
            "host": self.host or "",
        }
        params = {k: v for k, v in params.items() if v}
        query = urllib.parse.urlencode(params)
        return f"trojan://{self.password}@{self.server}:{self.port}?{query}#{urllib.parse.quote(self.name)}"

    def to_vmess_url(self) -> str:
        config = {
            "v": "2",
            "ps": self.name,
            "add": self.server,
            "port": str(self.port),
            "id": self.uuid or "",
            "aid": "0",
            "scy": "auto",
            "net": self.type_,
            "type": "none",
            "host": self.host or "",
            "path": self.path or "",
            "tls": "tls" if self.tls else "",
            "sni": self.sni or "",
            "fp": self.fp,
        }
        if self.reality:
            config["security"] = "reality"
            config["pbk"] = self.pbk or ""
            config["sid"] = self.sid or ""
        json_str = json.dumps(config, separators=(",", ":"))
        encoded = base64.b64encode(json_str.encode()).decode()
        return f"vmess://{encoded}"

    def to_wireguard_url(self) -> str:
        params = {}
        if self.public_key:
            params["public_key"] = self.public_key
        if self.reserved:
            params["reserved"] = ",".join(str(x) for x in self.reserved)
        query = urllib.parse.urlencode(params) if params else ""
        return f"wireguard://{self.private_key}@{self.server}:{self.port}?{query}#{urllib.parse.quote(self.name)}"

    def to_anytls_url(self) -> str:
        params = {
            "password": self.password or "",
            "sni": self.sni or "",
            "fp": self.fp,
        }
        params = {k: v for k, v in params.items() if v}
        query = urllib.parse.urlencode(params)
        return f"anytls://{self.password}@{self.server}:{self.port}?{query}#{urllib.parse.quote(self.name)}"


URL_PATTERNS = [
    (r"vless://([^\s]+)", "vless"),
    (r"vmess://([^\s]+)", "vmess"),
    (r"trojan://([^\s]+)", "trojan"),
    (r"ss://([^\s]+)", "shadowsocks"),
    (r"hysteria2://([^\s]+)", "hysteria2"),
    (r"wireguard://([^\s]+)", "wireguard"),
    (r"anytls://([^\s]+)", "anytls"),
]


def parse_vless_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "vless":
            return None
        userinfo = parsed.netloc
        if "@" not in userinfo:
            return None
        uuid, hostport = userinfo.split("@", 1)
        if ":" not in hostport:
            return None
        server, port_str = hostport.rsplit(":", 1)
        port = int(port_str)
        params = urllib.parse.parse_qs(parsed.query)
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"{server}:{port}"

        node = ProxyNode(
            name=name,
            server=server,
            port=port,
            protocol="vless",
            uuid=uuid,
            raw=url,
        )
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


def parse_vmess_url(url: str) -> Optional[ProxyNode]:
    try:
        b64 = url[8:]
        b64 += "=" * ((4 - len(b64) % 4) % 4)
        decoded = base64.b64decode(b64).decode("utf-8")
        config = json.loads(decoded)
        node = ProxyNode(
            name=config.get("ps", f"{config.get('add')}:{config.get('port')}"),
            server=config.get("add", ""),
            port=int(config.get("port", 443)),
            protocol="vmess",
            uuid=config.get("id", ""),
            raw=url,
        )
        node.type_ = config.get("net", "tcp")
        node.tls = config.get("tls") == "tls"
        node.sni = config.get("sni", "")
        node.fp = config.get("fp", "chrome")
        node.host = config.get("host", "")
        node.path = config.get("path", "")
        if config.get("security") == "reality":
            node.reality = True
            node.pbk = config.get("pbk", "")
            node.sid = config.get("sid", "")
        return node
    except Exception:
        return None


def parse_trojan_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "trojan":
            return None
        userinfo = parsed.netloc
        if "@" not in userinfo:
            return None
        password, hostport = userinfo.split("@", 1)
        if ":" not in hostport:
            return None
        server, port_str = hostport.rsplit(":", 1)
        port = int(port_str)
        params = urllib.parse.parse_qs(parsed.query)
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"{server}:{port}"

        node = ProxyNode(
            name=name,
            server=server,
            port=port,
            protocol="trojan",
            password=password,
            raw=url,
        )
        node.tls = True
        node.sni = params.get("sni", [None])[0]
        node.fp = params.get("fp", ["chrome"])[0]
        node.type_ = params.get("type", ["tcp"])[0]
        node.path = params.get("path", [None])[0]
        node.host = params.get("host", [None])[0]
        return node
    except Exception:
        return None


def parse_shadowsocks_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "ss":
            return None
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
        if not name:
            name = f"{server}:{port}"

        node = ProxyNode(
            name=name,
            server=server,
            port=port,
            protocol="shadowsocks",
            password=password,
            raw=url,
        )
        return node
    except Exception:
        return None


def parse_hysteria2_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "hysteria2":
            return None
        userinfo = parsed.netloc
        if "@" not in userinfo:
            return None
        auth, hostport = userinfo.split("@", 1)
        if ":" not in hostport:
            return None
        server, port_str = hostport.rsplit(":", 1)
        port = int(port_str)
        params = urllib.parse.parse_qs(parsed.query)
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"{server}:{port}"

        node = ProxyNode(
            name=name,
            server=server,
            port=port,
            protocol="hysteria2",
            auth=auth,
            raw=url,
        )
        node.sni = params.get("sni", [None])[0]
        node.obfs = params.get("obfs", ["salamander"])[0]
        return node
    except Exception:
        return None


def parse_wireguard_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "wireguard":
            return None
        userinfo = parsed.netloc
        if "@" not in userinfo:
            return None
        private_key, hostport = userinfo.split("@", 1)
        if ":" not in hostport:
            return None
        server, port_str = hostport.rsplit(":", 1)
        port = int(port_str)
        params = urllib.parse.parse_qs(parsed.query)
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"{server}:{port}"

        node = ProxyNode(
            name=name,
            server=server,
            port=port,
            protocol="wireguard",
            private_key=private_key,
            raw=url,
        )
        node.public_key = params.get("public_key", [None])[0]
        reserved = params.get("reserved", [None])[0]
        if reserved:
            node.reserved = [int(x) for x in reserved.split(",")]
        return node
    except Exception:
        return None


def parse_anytls_url(url: str) -> Optional[ProxyNode]:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "anytls":
            return None
        userinfo = parsed.netloc
        if "@" not in userinfo:
            return None
        password, hostport = userinfo.split("@", 1)
        if ":" not in hostport:
            return None
        server, port_str = hostport.rsplit(":", 1)
        port = int(port_str)
        params = urllib.parse.parse_qs(parsed.query)
        name = urllib.parse.unquote(parsed.fragment) if parsed.fragment else f"{server}:{port}"

        node = ProxyNode(
            name=name,
            server=server,
            port=port,
            protocol="anytls",
            password=password,
            raw=url,
        )
        node.sni = params.get("sni", [None])[0]
        node.fp = params.get("fp", ["chrome"])[0]
        return node
    except Exception:
        return None


def parse_proxy_line(line: str) -> Optional[ProxyNode]:
    """Parse a single proxy URL line"""
    line = line.strip()
    if not line or line.startswith("#"):
        return None

    for pattern, proto in URL_PATTERNS:
        match = re.match(pattern, line)
        if match:
            full_url = match.group(0)
            if proto == "vless":
                return parse_vless_url(full_url)
            elif proto == "vmess":
                return parse_vmess_url(full_url)
            elif proto == "trojan":
                return parse_trojan_url(full_url)
            elif proto == "shadowsocks":
                return parse_shadowsocks_url(full_url)
            elif proto == "hysteria2":
                return parse_hysteria2_url(full_url)
            elif proto == "wireguard":
                return parse_wireguard_url(full_url)
            elif proto == "anytls":
                return parse_anytls_url(full_url)
    return None


async def http_verify_proxy(node: ProxyNode, timeout_s: int = 10, verify_url: str = "http://www.gstatic.com/generate_204") -> tuple[bool, Optional[int]]:
    """Verify proxy works via HTTP-over-proxy to generate_204"""
    proxy_url = node.to_url()
    if not proxy_url:
        return False, None

    try:
        cmd = [
            "curl", "-s", "-o", "/dev/null", "-w", "%{http_code} %{time_total}",
            "--max-time", str(timeout_s),
            "--connect-timeout", "5",
            "-x", proxy_url,
            verify_url,
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_s + 2)
        output = stdout.decode().strip()
        if output:
            parts = output.split()
            if len(parts) == 2:
                http_code = int(parts[0])
                time_total = float(parts[1])
                if http_code == 204:
                    return True, int(time_total * 1000)
        return False, None
    except (asyncio.TimeoutError, subprocess.TimeoutExpired):
        return False, None
    except Exception as e:
        print(f"  Error verifying {node.name[:30]}: {e}", file=sys.stderr)
        return False, None


async def verify_nodes(nodes: List[ProxyNode], concurrency: int = 10, timeout: int = 10) -> List[ProxyNode]:
    """Verify multiple nodes concurrently"""
    semaphore = asyncio.Semaphore(concurrency)

    async def verify_with_semaphore(node: ProxyNode):
        async with semaphore:
            verified, verify_ms = await http_verify_proxy(node, timeout)
            node.http_verified = verified
            node.http_verify_ms = verify_ms
            return node

    tasks = [verify_with_semaphore(node) for node in nodes]
    results = await asyncio.gather(*tasks)
    return results


def read_input_file(filepath: str, is_base64: bool) -> List[str]:
    """Read proxy URLs from file"""
    with open(filepath, "r") as f:
        content = f.read()

    if is_base64:
        try:
            decoded = base64.b64decode(content).decode("utf-8")
            lines = [l.strip() for l in decoded.splitlines() if l.strip()]
        except Exception:
            lines = [l.strip() for l in content.splitlines() if l.strip()]
    else:
        lines = [l.strip() for l in content.splitlines() if l.strip()]

    return lines


def write_output_file(filepath: str, nodes: List[ProxyNode], is_base64: bool):
    """Write verified nodes to file"""
    urls = [node.to_url() for node in nodes if node.to_url()]
    content = "\n".join(urls)
    if is_base64:
        encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
        with open(filepath, "w") as f:
            f.write(encoded)
    else:
        with open(filepath, "w") as f:
            f.write(content)


async def main():
    parser = argparse.ArgumentParser(description="HTTP-over-proxy verification for subscription nodes")
    parser.add_argument("-i", "--input", help="Input file (default: stdin)")
    parser.add_argument("-o", "--output", help="Output file (default: stdout)")
    parser.add_argument("--base64", action="store_true", help="Input/output is base64 encoded")
    parser.add_argument("--concurrency", type=int, default=10, help="Concurrent verifications (default: 10)")
    parser.add_argument("--timeout", type=int, default=10, help="HTTP verify timeout in seconds (default: 10)")
    parser.add_argument("--verify-url", default="http://www.gstatic.com/generate_204", help="URL to verify against")
    parser.add_argument("--protocol", action="append", help="Filter by protocol (can repeat)")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    args = parser.parse_args()

    # Read input
    if args.input:
        lines = read_input_file(args.input, args.base64)
    else:
        content = sys.stdin.read()
        if args.base64:
            try:
                content = base64.b64decode(content).decode("utf-8")
            except Exception:
                pass
        lines = [l.strip() for l in content.splitlines() if l.strip()]

    # Parse nodes
    nodes = []
    for line in lines:
        node = parse_proxy_line(line)
        if node:
            if args.protocol and node.protocol not in args.protocol:
                continue
            nodes.append(node)

    if args.verbose:
        print(f"Parsed {len(nodes)} nodes", file=sys.stderr)

    if not nodes:
        print("No valid nodes to verify", file=sys.stderr)
        sys.exit(1)

    # Verify
    print(f"Verifying {len(nodes)} nodes (concurrency={args.concurrency}, timeout={args.timeout}s)...", file=sys.stderr)
    verified_nodes = await verify_nodes(nodes, args.concurrency, args.timeout)

    # Filter verified
    working = [n for n in verified_nodes if getattr(n, "http_verified", False)]
    failed = [n for n in verified_nodes if not getattr(n, "http_verified", False)]

    print(f"Verified: {len(working)}, Failed: {len(failed)}", file=sys.stderr)

    if args.verbose:
        for node in working:
            print(f"  ✅ {node.name[:50]} ({node.server}:{node.port}) HTTP={node.http_verify_ms}ms", file=sys.stderr)
        for node in failed:
            print(f"  ❌ {node.name[:50]} ({node.server}:{node.port})", file=sys.stderr)

    # Output
    if args.output:
        write_output_file(args.output, working, args.base64)
        print(f"Written {len(working)} verified nodes to {args.output}", file=sys.stderr)
    else:
        # Output to stdout
        urls = [n.to_url() for n in working if n.to_url()]
        content = "\n".join(urls)
        if args.base64:
            encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
            print(encoded)
        else:
            print(content)


if __name__ == "__main__":
    asyncio.run(main())