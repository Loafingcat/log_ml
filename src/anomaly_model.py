import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


def detect_anomalies(feature_df: pd.DataFrame, contamination: float = 0.03) -> pd.DataFrame:
    """Run Isolation Forest and return anomaly labels and scores."""
    if feature_df.empty:
        return pd.DataFrame(columns=["is_anomaly", "anomaly_score"])

    contamination = min(max(contamination, 0.001), 0.5)

    scaler = StandardScaler()
    scaled_features = scaler.fit_transform(feature_df)

    model = IsolationForest(contamination=contamination, random_state=42)
    predictions = model.fit_predict(scaled_features)
    scores = model.decision_function(scaled_features)

    result = pd.DataFrame(index=feature_df.index)
    result["is_anomaly"] = (predictions == -1).astype(int)
    result["anomaly_score"] = scores

    return result
