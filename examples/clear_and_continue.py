"""Example: detect a 5s interstitial, solve it, and continue the session."""

import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cf5s_challenge import detect_interstitial, solve_5s, apply_to_session  # noqa: E402

API_KEY = os.environ.get("PEAK_API_KEY", "pk_your_api_key")
TARGET = "https://example.com/"


def main():
    session = requests.Session()
    resp = session.get(TARGET, timeout=30)
    print("initial status:", resp.status_code)

    if detect_interstitial(resp.text):
        print("5s challenge detected - solving")
        result = solve_5s(API_KEY, TARGET, proxy="http://u:p@1.2.3.4:8080")
        apply_to_session(session, result)
        print("cf_clearance:", result.cookies.get("cf_clearance", "")[:20], "...")
        resp = session.get(TARGET, timeout=30)
        print("after solve status:", resp.status_code)
    else:
        print("no interstitial - page loaded directly")


if __name__ == "__main__":
    main()