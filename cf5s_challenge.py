"""cf-5s-challenge: detect and clear the Cloudflare "Just a moment..." 5s interstitial.

Cloudflare's non-interactive "Just a moment..." page (the 5s challenge) blocks
headless clients with a JS challenge instead of a CAPTCHA widget. This library
detects the interstitial from a response, extracts the challenge context, and
solves it through the Peak API to obtain a ``cf_clearance`` cookie you can reuse
on the session.

Typical use::

    from cf5s_challenge import detect_interstitial, solve_5s

    if detect_interstitial(resp.text):
        data = solve_5s("pk_...", "https://example.com/", proxy="http://u:p@ip:8080")
        for name, value in data.get("cookies", {}).items():
            session.cookies.set(name, value)
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Optional
from urllib.request import Request, urlopen

__version__ = "1.0.0"

DEFAULT_API_URL = "https://api.peak.fo/solve"
ENV_API_KEY = "PEAK_API_KEY"

# Markers Cloudflare serves on the 5s interstitial page.
_INTERSTITIAL_MARKERS = (
    "just a moment",
    "cf_chl_opt",
    "window._cf_chl_opt",
    "__cf_chl",
    "/cdn-cgi/challenge-platform",
    "cf-challenge-running",
    "challenge-platform",
)


class FiveSecondError(RuntimeError):
    """Raised when the interstitial cannot be detected or solved."""


@dataclass
class SolveResult:
    cookies: dict
    user_agent: Optional[str]
    raw: dict


def detect_interstitial(body_text: str) -> bool:
    """Return True if a response body looks like the 5s "Just a moment" page."""
    if not body_text:
        return False
    lowered = body_text.lower()
    return any(marker in lowered for marker in _INTERSTITIAL_MARKERS)


def extract_challenge_token(body_text: str) -> Optional[str]:
    """Extract the ``__cf_chl`` context token if present."""
    m = re.search(r'["\']__cf_chl[^"\']*["\']\s*:\s*["\']([^"\']+)["\']', body_text)
    if m:
        return m.group(1)
    m = re.search(r'__cf_chl_[^=]+\s*=\s*["\']([^"\']+)["\']', body_text)
    return m.group(1) if m else None


def build_payload(url: str, proxy: Optional[str] = None) -> dict:
    """Build the Peak payload for the Cloudflare 5s challenge."""
    payload = {"task_type": "cloudflare5stask", "url": url}
    if proxy:
        payload["proxy"] = proxy
    return payload


def solve_5s(
    api_key: str,
    url: str,
    proxy: Optional[str] = None,
    api_url: str = DEFAULT_API_URL,
    timeout: float = 180.0,
    retries: int = 3,
) -> SolveResult:
    """Solve the 5s interstitial via Peak and return the clearance cookies.

    Raises :class:`FiveSecondError` on failure.
    """
    if not api_key:
        raise FiveSecondError(
            "No API key. Set PEAK_API_KEY or pass an api_key "
            "(get a free key at https://peak.fo, code PEAKGH)."
        )
    payload = build_payload(url, proxy)
    body = json.dumps(payload).encode("utf-8")
    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    last_err: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        req = Request(api_url, data=body, headers=headers, method="POST")
        try:
            with urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise FiveSecondError(
                f"Peak request failed after {retries} attempts: {exc}"
            ) from exc
        if not data.get("success"):
            raise FiveSecondError(data.get("error") or "Peak solve failed")
        d = data.get("data") or {}
        cookies = dict(d.get("cookies") or {})
        if not cookies:
            raise FiveSecondError("Peak response missing data.cookies")
        return SolveResult(
            cookies=cookies,
            user_agent=d.get("user_agent") or d.get("userAgent"),
            raw=data,
        )
    raise FiveSecondError(f"Peak request failed: {last_err}")


def apply_to_session(session, result: SolveResult) -> None:
    """Apply the returned cookies (and UA) onto a requests-like session."""
    for name, value in result.cookies.items():
        session.cookies.set(name, value)
    if result.user_agent:
        session.headers["User-Agent"] = result.user_agent


def main(argv: Optional[list[str]] = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(
        prog="cf-5s-challenge",
        description="Detect and clear the Cloudflare 5s interstitial via the Peak API.",
    )
    parser.add_argument("--url", required=True, help="Target page URL (ending with '/')")
    parser.add_argument("--proxy", help="Proxy in http://user:pass@ip:port format")
    parser.add_argument("--api-key", default=os.environ.get(ENV_API_KEY, ""))
    parser.add_argument("--api-url", default=DEFAULT_API_URL)
    parser.add_argument("--output", choices=["text", "json"], default="json")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    try:
        result = solve_5s(args.api_key, args.url, proxy=args.proxy,
                          api_url=args.api_url, retries=args.retries)
    except FiveSecondError as exc:
        print(f"error: {exc}", file=__import__("sys").stderr)
        return 1

    if args.output == "json":
        print(json.dumps({"success": True, "cookies": result.cookies,
                          "user_agent": result.user_agent}, indent=2))
    else:
        for name, value in result.cookies.items():
            print(f"{name}={value}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())