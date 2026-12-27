"""Read-only connectors for public company career boards.

Only the published postings endpoints are used. No application submission,
private endpoints, credentials, or arbitrary hosts are supported.
"""
from __future__ import annotations

import html
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen
from typing import Any

USER_AGENT = "AutoApplyAI/0.6 (+https://github.com/GV2410/autoapply-ai)"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024

class CompanyBoardError(ValueError):
    pass


def _board_from_url(career_url: str) -> tuple[str, str]:
    parsed = urlparse(career_url.strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise CompanyBoardError("Enter an HTTPS URL from a supported public company careers board.")

    host = parsed.hostname.lower()
    parts = [part for part in parsed.path.split("/") if part]
    if not parts:
        raise CompanyBoardError("The careers URL must include the company's public board name.")

    if host in {"boards.greenhouse.io", "job-boards.greenhouse.io"}:
        provider = "Greenhouse"
    elif host in {"jobs.lever.co", "jobs.eu.lever.co"}:
        provider = "Lever"
    elif host == "jobs.ashbyhq.com":
        provider = "Ashby"
    else:
        raise CompanyBoardError(
            "Unsupported careers host. Currently supported: boards.greenhouse.io, "
            "jobs.lever.co, jobs.eu.lever.co, and jobs.ashbyhq.com."
        )

    return provider, parts[0]


def _fetch_json(url: str) -> Any:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=20) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        if exc.code == 404:
            raise CompanyBoardError("That public company board was not found. Check the careers URL.") from exc
        if exc.code == 429:
            raise CompanyBoardError("The company board rate-limited this request. Try again later.") from exc
        raise CompanyBoardError(f"The company board returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError) as exc:
        raise CompanyBoardError("Could not reach the company careers API. Try again later.") from exc

    if len(raw) > MAX_RESPONSE_BYTES:
        raise CompanyBoardError("The company board response exceeded the 5 MB safety limit.")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CompanyBoardError("The company board returned an unexpected response.") from exc


def _plain_text(value: Any) -> str:
    text = html.unescape(html.unescape(str(value or "")))
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _normalise_greenhouse(board: str, payload: Any) -> list[dict[str, str]]:
    rows = payload.get("jobs", []) if isinstance(payload, dict) else []
    output = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        location = item.get("location") or {}
        location_name = location.get("name") if isinstance(location, dict) else location
        output.append({
            "title": str(item.get("title") or "").strip(),
            "company": str(item.get("company_name") or board).strip(),
            "location": str(location_name or "Not specified").strip(),
            "description": _plain_text(item.get("content")),
            "url": str(item.get("absolute_url") or "").strip(),
            "source": "Greenhouse",
        })
    return output


def _normalise_lever(board: str, payload: Any) -> list[dict[str, str]]:
    rows = payload if isinstance(payload, list) else []
    output = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        categories = item.get("categories") or {}
        output.append({
            "title": str(item.get("text") or "").strip(),
            "company": board,
            "location": str(categories.get("location") or "Not specified").strip(),
            "description": _plain_text(item.get("descriptionPlain") or item.get("description")),
            "url": str(item.get("hostedUrl") or item.get("applyUrl") or "").strip(),
            "source": "Lever",
        })
    return output


def _normalise_ashby(board: str, payload: Any) -> list[dict[str, str]]:
    rows = payload.get("jobs", []) if isinstance(payload, dict) else []
    output = []
    for item in rows:
        if not isinstance(item, dict) or item.get("isListed") is False:
            continue
        output.append({
            "title": str(item.get("title") or "").strip(),
            "company": str(item.get("organizationName") or board).strip(),
            "location": str(item.get("location") or "Not specified").strip(),
            "description": _plain_text(item.get("descriptionPlain") or item.get("descriptionHtml")),
            "url": str(item.get("jobUrl") or item.get("applyUrl") or "").strip(),
            "source": "Ashby",
        })
    return output


def discover_company_board(career_url: str, *, query: str = "", limit: int = 30) -> tuple[list[dict[str, str]], dict[str, str]]:
    """Retrieve public postings for one company board and optionally filter locally."""
    if not 1 <= limit <= 100:
        raise CompanyBoardError("limit must be between 1 and 100.")

    provider, board = _board_from_url(career_url)
    escaped_board = quote(board, safe="")

    if provider == "Greenhouse":
        endpoint = f"https://boards-api.greenhouse.io/v1/boards/{escaped_board}/jobs?content=true"
        rows = _normalise_greenhouse(board, _fetch_json(endpoint))
    elif provider == "Lever":
        region = "api.eu.lever.co" if urlparse(career_url).hostname == "jobs.eu.lever.co" else "api.lever.co"
        endpoint = f"https://{region}/v0/postings/{escaped_board}?mode=json"
        rows = _normalise_lever(board, _fetch_json(endpoint))
    else:
        endpoint = f"https://api.ashbyhq.com/posting-api/job-board/{escaped_board}"
        rows = _normalise_ashby(board, _fetch_json(endpoint))

    rows = [
        row for row in rows
        if row["title"] and row["company"] and row["url"]
    ]
    if query.strip():
        terms = [term.casefold() for term in query.split() if term.strip()]
        rows = [
            row for row in rows
            if all(term in f'{row["title"]} {row["description"]} {row["location"]}'.casefold() for term in terms)
        ]

    return rows[:limit], {"provider": provider, "board": board, "endpoint_type": "public_postings"}
