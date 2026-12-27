"""Optional Google Docs and Sheets integration.

The connector uses a user-supplied OAuth access token held in backend/.env.
Tokens are never returned to the browser. Sheets writes use RAW so job text is
not interpreted as formulas. All network calls go only to fixed Google API hosts.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

DOCS_API_BASE = "https://docs.googleapis.com/v1/documents"
SHEETS_API_BASE = "https://sheets.googleapis.com/v4/spreadsheets"

TRACKER_COLUMNS = [
    "Job Post Link", "Title", "Seniority Level", "Posted At", "Company Name",
    "Website", "Salary", "Description", "Applicants", "Resume URL",
    "Application URL", "AI Verdict", "AI Reason",
]

class GoogleWorkspaceError(RuntimeError):
    pass

class GoogleWorkspaceConfigurationError(ValueError):
    pass


def google_workspace_enabled() -> bool:
    return (
        os.getenv("GOOGLE_WORKSPACE_ENABLED", "false").strip().lower() == "true"
        and bool(os.getenv("GOOGLE_ACCESS_TOKEN", "").strip())
    )


def google_workspace_status() -> dict[str, Any]:
    flag = os.getenv("GOOGLE_WORKSPACE_ENABLED", "false").strip().lower() == "true"
    has_token = bool(os.getenv("GOOGLE_ACCESS_TOKEN", "").strip())
    return {
        "provider": "Google Workspace",
        "enabled": bool(flag and has_token),
        "flag_enabled": flag,
        "has_token": has_token,
        "has_resume_doc_id": bool(os.getenv("GOOGLE_RESUME_DOC_ID", "").strip()),
        "has_tracker_sheet_id": bool(os.getenv("GOOGLE_TRACKER_SHEET_ID", "").strip()),
        "detail": (
            "Ready · Docs and Sheets scopes required."
            if flag and has_token else
            "Disabled. Configure GOOGLE_WORKSPACE_ENABLED=true and GOOGLE_ACCESS_TOKEN in backend/.env."
        ),
        "token_note": "The access token is stored locally and is not returned. Replace it when it expires.",
    }


def extract_google_id(id_or_url: str) -> str:
    value = (id_or_url or "").strip()
    if not value:
        raise GoogleWorkspaceConfigurationError("Provide a Google Doc or Sheet ID or URL.")
    if re.fullmatch(r"[A-Za-z0-9_-]{15,}", value):
        return value
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname not in {
        "docs.google.com", "sheets.google.com", "drive.google.com"
    }:
        raise GoogleWorkspaceConfigurationError("Use a Google Docs/Sheets URL or a document ID.")
    match = re.search(r"/d/([A-Za-z0-9_-]{15,})(?:/|$)", parsed.path)
    if not match:
        raise GoogleWorkspaceConfigurationError("Could not parse a valid Google Doc or Sheet ID.")
    return match.group(1)


def _google_request(url: str, *, method: str = "GET", body: dict[str, Any] | None = None) -> dict[str, Any]:
    if not google_workspace_enabled():
        raise GoogleWorkspaceConfigurationError(google_workspace_status()["detail"])
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"docs.googleapis.com", "sheets.googleapis.com"}:
        raise GoogleWorkspaceConfigurationError("Unsupported Google API destination.")

    token = os.getenv("GOOGLE_ACCESS_TOKEN", "").strip()
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request = Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=30) as response:
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise GoogleWorkspaceError("Google API response exceeded the 2 MB safety limit.")
            return json.loads(raw.decode("utf-8")) if raw else {}
    except HTTPError as exc:
        if exc.code in {401, 403}:
            raise GoogleWorkspaceError("Google rejected the access token or required API scope. Replace the token or check access.") from exc
        if exc.code == 404:
            raise GoogleWorkspaceError("The Google Doc or Sheet was not found or is not shared with this account.") from exc
        if exc.code == 429:
            raise GoogleWorkspaceError("Google Workspace rate limit reached. Retry later.") from exc
        raise GoogleWorkspaceError(f"Google API returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise GoogleWorkspaceError("Could not reach Google Workspace API.") from exc


def extract_text_from_google_doc_payload(payload: dict[str, Any]) -> str:
    body = payload.get("body") or {}
    parts: list[str] = []
    for element in body.get("content") or []:
        paragraph = element.get("paragraph") if isinstance(element, dict) else None
        if not isinstance(paragraph, dict):
            continue
        for item in paragraph.get("elements") or []:
            text_run = item.get("textRun") if isinstance(item, dict) else None
            if isinstance(text_run, dict) and text_run.get("content"):
                parts.append(str(text_run["content"]))
    return "".join(parts).strip()[:50000]


def fetch_google_doc_text(doc_id_or_url: str | None = None) -> dict[str, Any]:
    target = doc_id_or_url or os.getenv("GOOGLE_RESUME_DOC_ID", "").strip()
    doc_id = extract_google_id(target)
    payload = _google_request(f"{DOCS_API_BASE}/{doc_id}")
    text = extract_text_from_google_doc_payload(payload)
    if not text:
        raise GoogleWorkspaceError("The Google Doc appears to be empty or has no body text.")
    return {
        "document_id": doc_id,
        "document_url": f"https://docs.google.com/document/d/{doc_id}/edit",
        "title": str(payload.get("title") or "Google Doc")[:200],
        "text": text,
    }


def create_google_doc_with_content(title: str, content_text: str) -> dict[str, Any]:
    clean_title = (title or "AutoApply resume draft").strip()[:180]
    created = _google_request(DOCS_API_BASE, method="POST", body={"title": clean_title})
    doc_id = str(created.get("documentId") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{15,}", doc_id):
        raise GoogleWorkspaceError("Google Docs did not return a valid document ID.")
    content = (content_text or "").strip()[:50000]
    if content:
        _google_request(
            f"{DOCS_API_BASE}/{doc_id}:batchUpdate",
            method="POST",
            body={"requests": [{"insertText": {"location": {"index": 1}, "text": content}}]},
        )
    return {
        "document_id": doc_id,
        "document_url": f"https://docs.google.com/document/d/{doc_id}/edit",
        "title": clean_title,
    }


def job_to_tracker_row(
    job: dict[str, Any],
    *,
    resume_url: str = "",
    ai_verdict: str = "",
    ai_reason: str = "",
) -> list[str]:
    salary = ""
    if job.get("salary_min") is not None or job.get("salary_max") is not None:
        salary = f"{job.get('salary_currency') or ''} {job.get('salary_min') or ''}-{job.get('salary_max') or ''}".strip(" -")
    return [
        str(job.get("source_url") or job.get("url") or "")[:1000],
        str(job.get("title") or "")[:200],
        str(job.get("seniority") or "")[:100],
        str(job.get("posted_at") or "")[:80],
        str(job.get("company") or "")[:200],
        "",
        salary[:100],
        str(job.get("description") or "")[:1000],
        "",
        str(resume_url or "")[:1000],
        str(job.get("url") or "")[:1000],
        str(ai_verdict or "")[:30],
        str(ai_reason or "")[:500],
    ]


def append_rows_to_google_sheet(
    rows: list[list[str]],
    *,
    spreadsheet_id_or_url: str | None = None,
    sheet_range: str = "Sheet1!A:M",
) -> dict[str, Any]:
    if not rows or len(rows) > 100:
        raise GoogleWorkspaceConfigurationError("Send between 1 and 100 tracker rows per sync.")
    if not re.fullmatch(r"[A-Za-z0-9_ ']{1,60}![A-Z]{1,3}(?::[A-Z]{1,3})?", sheet_range):
        raise GoogleWorkspaceConfigurationError("Use a simple sheet range such as Sheet1!A:M.")
    sheet_id = extract_google_id(spreadsheet_id_or_url or os.getenv("GOOGLE_TRACKER_SHEET_ID", "").strip())
    encoded_range = quote(sheet_range, safe="!:")
    url = f"{SHEETS_API_BASE}/{sheet_id}/values/{encoded_range}:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS"
    result = _google_request(url, method="POST", body={"majorDimension": "ROWS", "values": rows})
    return {
        "spreadsheet_id": sheet_id,
        "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit",
        "updated_range": str((result.get("updates") or {}).get("updatedRange") or ""),
        "updated_rows": int((result.get("updates") or {}).get("updatedRows") or 0),
    }


def build_tracker_csv(rows: list[list[str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(TRACKER_COLUMNS)
    writer.writerows(rows)
    return buffer.getvalue()
