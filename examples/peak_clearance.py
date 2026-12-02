#!/usr/bin/env python3
"""Obtain a cf_clearance cookie through Peak Solutions, then reuse it with requests.

The clearance is bound to the exit IP and to the client that solved it, so this example keeps one
proxy for both steps. Set PEAK_KEY in the environment.

    python examples/peak_clearance.py https://example.com/ "http://user:pass@host:port"
"""
import os
import sys

import requests

API = "https://api.peak.fo/solve"


def solve(url: str, proxy: str) -> dict:
    body = {"task_type": "cloudflare5stask", "url": url, "proxy": proxy,
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"}
    r = requests.post(API, json=body, timeout=120, headers={"X-API-Key": os.environ["PEAK_KEY"]})
    data = r.json()
    if not data.get("success"):
        raise SystemExit(f"{data.get('error_code')}: {data.get('error')}")
    return data["data"]


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else "https://example.com/"
    proxy = sys.argv[2] if len(sys.argv) > 2 else ""
    sol = solve(url, proxy)
    session = requests.Session()
    session.proxies = {"http": proxy, "https": proxy} if proxy else {}
    session.cookies.update(sol["cookies"])
    html = session.get(url, headers=sol.get("headers", {}), timeout=40).text
    print(f"cookies: {', '.join(sol['cookies'])}")
    print(f"page: {len(html)} bytes · clearance={'cf_clearance' in sol['cookies']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
