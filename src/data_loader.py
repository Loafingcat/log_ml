from itertools import islice
from pathlib import Path
from typing import Union
import re

import pandas as pd


LOG_PATTERN = re.compile(
    r'(?P<ip>\S+) \S+ \S+ \[(?P<timestamp>[^\]]+)\] '
    r'"(?P<request>[^"]*)" (?P<status_code>\S+) (?P<response_size>\S+)'
    r'(?: "(?P<referrer>[^"]*)" "(?P<user_agent>[^"]*)")?'
)


def _get_file_suffix(file_path: Union[str, Path, object]) -> str:
    name = getattr(file_path, "name", str(file_path))
    return Path(name).suffix.lower()


def _read_text_lines(file_path: Union[str, Path, object], max_rows: int | None = None) -> list[str]:
    if hasattr(file_path, "read"):
        content = file_path.read()
        if isinstance(content, bytes):
            content = content.decode("utf-8", errors="replace")
        lines = str(content).splitlines()
        return lines[:max_rows] if max_rows else lines

    with open(file_path, "r", encoding="utf-8", errors="replace") as file:
        if max_rows:
            return list(islice(file, max_rows))
        return file.readlines()


def _parse_log_lines(lines: list[str]) -> pd.DataFrame:
    rows = []

    for line in lines:
        line = line.strip()
        if not line:
            continue

        match = LOG_PATTERN.match(line)
        if match:
            row = match.groupdict()
            row["raw_line"] = line
        else:
            row = {"raw_line": line}
        rows.append(row)

    return pd.DataFrame(rows)


def load_raw_log(file_path: Union[str, Path, object], max_rows: int | None = None) -> pd.DataFrame:
    """Load a CSV file or plain access log text file into a DataFrame."""
    suffix = _get_file_suffix(file_path)

    if suffix == ".csv":
        return pd.read_csv(file_path, nrows=max_rows)

    if suffix in {".log", ".txt"}:
        lines = _read_text_lines(file_path, max_rows=max_rows)
        return _parse_log_lines(lines)

    raise ValueError("지원하지 않는 파일 형식입니다. CSV, LOG, TXT 파일을 사용해주세요.")


def preview_columns(df: pd.DataFrame) -> None:
    """Print basic column information for quick dataset inspection."""
    print("Columns:")
    for column in df.columns:
        print(f"- {column}")

    print("\nShape:", df.shape)
    print("\nPreview:")
    print(df.head())
