"""
Small helpers for reading CERT Insider Threat CSV files.

CERT releases differ slightly: some files have a header row, some don't, and
later releases (r5+) add columns. These helpers handle all of that so the rest
of the pipeline can just ask for the columns it needs.
"""
from pathlib import Path

import pandas as pd

import config as C

# Column layout of r4.2 files, used when a file has no header row.
CERT_COLUMNS = {
    "logon": ["id", "date", "user", "pc", "activity"],
    "device": ["id", "date", "user", "pc", "activity"],
    "file": ["id", "date", "user", "pc", "filename", "content"],
    "email": ["id", "date", "user", "pc", "to", "cc", "bcc", "from", "size", "attachments", "content"],
    "http": ["id", "date", "user", "pc", "url", "content"],
}


def has_header(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.readline().strip().lower().startswith("id,")


def read_chunks(data_dir, kind, columns, chunksize=None):
    """
    Yield DataFrames (in chunks) from <data_dir>/<kind>.csv with only `columns`.
    Missing file -> yields nothing (the feature group is then all zeros).
    """
    path = Path(data_dir) / f"{kind}.csv"
    if not path.exists():
        print(f"  [warn] {path.name} not found - its features will be zero")
        return
    wanted = set(columns)
    kw = dict(header=0) if has_header(path) else dict(header=None, names=CERT_COLUMNS[kind])
    reader = pd.read_csv(
        path, usecols=lambda c: c in wanted, dtype=str,
        chunksize=chunksize or C.READ_CHUNKSIZE,
        on_bad_lines="skip", encoding_errors="replace", **kw,
    )
    for chunk in reader:
        yield chunk


def parse_dates(series):
    """Parse CERT timestamps (MM/DD/YYYY HH:MM:SS); fall back to auto-detect."""
    out = pd.to_datetime(series, format=C.DATE_FORMAT, errors="coerce")
    if len(out) and out.isna().mean() > 0.5:
        out = pd.to_datetime(series, errors="coerce", format="mixed")
    return out


def add_time_columns(df):
    """Add day, hour (fractional) and after-hours flag; drop unparseable rows."""
    df = df.assign(date=parse_dates(df["date"])).dropna(subset=["date", "user"])
    hour = df["date"].dt.hour + df["date"].dt.minute / 60.0
    return df.assign(
        day=df["date"].dt.normalize(),
        hour=hour,
        after=(hour < C.WORK_START_HOUR) | (hour >= C.WORK_END_HOUR),
    )
