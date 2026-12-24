"""Find unverified literature leads with Exa. No catalog or corpus is read."""
import argparse
from http.client import HTTPSConnection, HTTPException
import json
import os
import sys
from urllib.parse import urlsplit


class DiscoveryError(Exception):
    """A discovery request could not be completed."""


def _field(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def candidates(response):
    """Keep only bibliographic fields, in provider order, once per URL."""
    if not isinstance(response, dict) or not isinstance(response.get("results"), list):
        raise DiscoveryError("Expected an Exa results list.")
    seen = set()
    leads = []
    for row in response["results"]:
        if not isinstance(row, dict):
            continue
        url = _field(row.get("url"))
        if not url or any(c.isspace() or ord(c) < 32 for c in url):
            continue
        try:
            parts = urlsplit(url)
            if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
                continue
        except ValueError:
            continue
        if url in seen:
            continue
        seen.add(url)
        leads.append({
            "status": "unverified",
            "title": _field(row.get("title")),
            "author": _field(row.get("author")),
            "published_date": _field(row.get("publishedDate")),
            "url": url,
        })
    return leads


def discover(topic, limit=5):
    """Send one live, potentially billable request. Never follow result URLs."""
    if not _field(topic) or type(limit) is not int or not 1 <= limit <= 10:
        raise DiscoveryError("Supply a topic and a limit between 1 and 10.")
    key = _field(os.environ.get("EXA_API_KEY"))
    if not key:
        raise DiscoveryError("Set EXA_API_KEY for live discovery, or run --demo.")
    query = "Scholarly papers and academic publications about " + topic.strip()
    payload = {"query": query, "type": "auto", "numResults": limit}
    conn = HTTPSConnection("api.exa.ai", timeout=20)
    try:
        conn.request("POST", "/search", body=json.dumps(payload),
                     headers={"x-api-key": key, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise DiscoveryError(f"Exa returned HTTP {response.status}. No retry attempted.")
        hits = candidates(json.loads(response.read()))
    except (OSError, HTTPException, ValueError):
        raise DiscoveryError("Exa request failed or returned invalid JSON.") from None
    finally:
        conn.close()
    return {"provider": "Exa", "query": query, "candidates": hits[:limit]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Use fictional offline examples")
    mode.add_argument("--live", metavar="TOPIC", help="Send a topic to Exa (may consume credits)")
    parser.add_argument("--limit", type=int, default=5, help="Live result limit, 1–10")
    args = parser.parse_args(argv)
    if args.demo:
        result = {"provider": "offline synthetic example", "candidates": candidates({"results": [
            {"title": "Two readings of a fictional harbor register", "author": "Example Author",
             "url": "https://example.org/harbor", "publishedDate": "2020-01-01T00:00:00Z"},
            {"title": "Word boundaries in a sample ledger", "url": "https://example.org/ledger"},
        ]})}
    else:
        try:
            result = discover(args.live, args.limit)
        except DiscoveryError as error:
            print(error, file=sys.stderr)
            return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
