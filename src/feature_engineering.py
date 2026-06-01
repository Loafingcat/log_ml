import pandas as pd


FEATURE_COLUMNS = [
    "ip_request_count",
    "ip_error_count",
    "ip_unique_path_count",
    "path_request_count",
    "path_error_count",
    "hour",
    "is_error",
    "response_size",
    "status_code",
]


def create_anomaly_features(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Create numeric aggregate features for unsupervised anomaly detection."""
    featured = df.copy()

    featured["ip_request_count"] = featured.groupby("ip")["ip"].transform("count")
    featured["ip_error_count"] = featured.groupby("ip")["is_error"].transform("sum")
    featured["ip_unique_path_count"] = featured.groupby("ip")["path"].transform("nunique")

    featured["path_request_count"] = featured.groupby("path")["path"].transform("count")
    featured["path_error_count"] = featured.groupby("path")["is_error"].transform("sum")

    feature_df = featured[FEATURE_COLUMNS].copy()
    feature_df = feature_df.apply(pd.to_numeric, errors="coerce").fillna(0)

    return featured, feature_df
