import pandas as pd


def _top_counts(df: pd.DataFrame, column: str, limit: int = 10) -> pd.Series:
    if column not in df.columns or df.empty:
        return pd.Series(dtype=int)
    return df[column].value_counts().head(limit)


def summarize_anomalies(df: pd.DataFrame) -> dict:
    """Build simple summary values for the dashboard."""
    total_logs = len(df)
    anomaly_df = df[df["is_anomaly"] == 1] if "is_anomaly" in df.columns else df.iloc[0:0]
    anomaly_count = len(anomaly_df)
    anomaly_rate = (anomaly_count / total_logs * 100) if total_logs else 0

    return {
        "total_logs": total_logs,
        "anomaly_logs": anomaly_count,
        "anomaly_rate": anomaly_rate,
        "top_anomaly_ips": _top_counts(anomaly_df, "ip"),
        "top_anomaly_paths": _top_counts(anomaly_df, "path"),
        "anomalies_by_status_code": _top_counts(anomaly_df, "status_code", limit=100).sort_index(),
        "anomalies_by_hour": _top_counts(anomaly_df, "hour", limit=24).sort_index(),
    }
