from urllib.parse import urlparse

import numpy as np
import pandas as pd


IP_COLUMNS = ["ip", "client_ip", "clientip", "remote_addr", "host", "visitor_id"]
TIMESTAMP_COLUMNS = ["timestamp", "time", "datetime", "date_time", "date", "@timestamp"]
STATUS_COLUMNS = ["status_code", "status", "sc_status", "response_status", "code"]
REQUEST_COLUMNS = ["request", "request_line", "http_request"]
METHOD_COLUMNS = ["method", "http_method", "verb"]
PATH_COLUMNS = ["path", "url", "uri", "request_uri", "endpoint"]
SIZE_COLUMNS = ["response_size", "size", "bytes", "body_bytes_sent", "response_bytes"]
USER_AGENT_COLUMNS = ["user_agent", "useragent", "agent", "http_user_agent"]


def _find_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    normalized = {str(column).lower().strip(): column for column in df.columns}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def _parse_timestamp(series: pd.Series) -> pd.Series:
    # Apache/Nginx common log format example: 10/Oct/2000:13:55:36 -0700
    parsed = pd.to_datetime(series, format="%d/%b/%Y:%H:%M:%S %z", errors="coerce")

    if parsed.notna().sum() == 0:
        parsed = pd.to_datetime(series, errors="coerce")

    return parsed


def _extract_method_from_request(value: object) -> str:
    parts = str(value).split()
    return parts[0].upper() if parts else "UNKNOWN"


def _extract_path_from_request(value: object) -> str:
    parts = str(value).split()
    if len(parts) >= 2:
        return _clean_path(parts[1])
    return "/unknown"


def _clean_path(value: object) -> str:
    if pd.isna(value):
        return "/unknown"

    text = str(value).strip()
    if not text:
        return "/unknown"

    parsed = urlparse(text)
    path = parsed.path if parsed.path else text.split("?")[0]
    return path or "/"


def preprocess_logs(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize raw log columns into a stable schema for analysis."""
    processed = df.copy()

    timestamp_col = _find_column(processed, TIMESTAMP_COLUMNS)
    status_col = _find_column(processed, STATUS_COLUMNS)
    request_col = _find_column(processed, REQUEST_COLUMNS)
    method_col = _find_column(processed, METHOD_COLUMNS)
    path_col = _find_column(processed, PATH_COLUMNS)
    ip_col = _find_column(processed, IP_COLUMNS)
    size_col = _find_column(processed, SIZE_COLUMNS)
    user_agent_col = _find_column(processed, USER_AGENT_COLUMNS)

    if timestamp_col:
        processed["timestamp"] = _parse_timestamp(processed[timestamp_col])
    else:
        processed["timestamp"] = pd.NaT

    processed["hour"] = processed["timestamp"].dt.hour.fillna(-1).astype(int)
    processed["day_of_week"] = processed["timestamp"].dt.dayofweek.fillna(-1).astype(int)

    if ip_col:
        processed["ip"] = processed[ip_col].fillna("unknown").astype(str)
    else:
        processed["ip"] = "unknown"

    if method_col:
        processed["method"] = processed[method_col].fillna("UNKNOWN").astype(str).str.upper()
    elif request_col:
        processed["method"] = processed[request_col].apply(_extract_method_from_request)
    else:
        processed["method"] = "UNKNOWN"

    if path_col:
        processed["path"] = processed[path_col].apply(_clean_path)
    elif request_col:
        processed["path"] = processed[request_col].apply(_extract_path_from_request)
    else:
        processed["path"] = "/unknown"

    if status_col:
        processed["status_code"] = pd.to_numeric(processed[status_col], errors="coerce").fillna(0).astype(int)
    else:
        processed["status_code"] = 0

    processed["is_error"] = (processed["status_code"] >= 400).astype(int)

    if size_col:
        processed["response_size"] = pd.to_numeric(
            processed[size_col].replace("-", np.nan),
            errors="coerce",
        ).fillna(0)
    else:
        processed["response_size"] = 0

    if user_agent_col:
        processed["user_agent"] = processed[user_agent_col].fillna("unknown").astype(str)
    else:
        processed["user_agent"] = "unknown"

    return processed
