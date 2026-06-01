from datetime import datetime
from pathlib import Path
import shutil

import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.database import get_db, init_db
from api.models import AnalysisRun, AnomalyResult, UploadedLog
from src.anomaly_model import detect_anomalies
from src.data_loader import load_raw_log
from src.feature_engineering import create_anomaly_features
from src.preprocessing import preprocess_logs
from src.report import summarize_anomalies


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULT_PATH = PROCESSED_DIR / "anomaly_results.csv"
ALLOWED_SUFFIXES = {".csv", ".log", ".txt"}

app = FastAPI(title="Log Anomaly Detection API", version="0.2.0")


class AnalysisRequest(BaseModel):
    file_name: str = Field(..., description="File name stored under data/raw")
    max_rows: int = Field(100_000, ge=1, le=1_000_000)
    contamination: float = Field(0.03, ge=0.001, le=0.5)


def _safe_raw_path(file_name: str) -> Path:
    safe_name = Path(file_name).name
    file_path = RAW_DIR / safe_name

    if file_path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail="Only CSV, LOG, and TXT files are supported.")

    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"{safe_name} was not found in data/raw.")

    return file_path


def _series_to_records(series: pd.Series) -> list[dict]:
    return [{"name": str(index), "count": int(value)} for index, value in series.items()]


def _summary_to_json(summary: dict) -> dict:
    return {
        "total_logs": int(summary["total_logs"]),
        "anomaly_logs": int(summary["anomaly_logs"]),
        "anomaly_rate": float(summary["anomaly_rate"]),
        "top_anomaly_ips": _series_to_records(summary["top_anomaly_ips"]),
        "top_anomaly_paths": _series_to_records(summary["top_anomaly_paths"]),
        "anomalies_by_status_code": _series_to_records(summary["anomalies_by_status_code"]),
        "anomalies_by_hour": _series_to_records(summary["anomalies_by_hour"]),
    }


def _run_anomaly_pipeline(file_path: Path, max_rows: int, contamination: float) -> pd.DataFrame:
    raw_df = load_raw_log(file_path, max_rows=max_rows)
    processed_df = preprocess_logs(raw_df)
    featured_df, feature_df = create_anomaly_features(processed_df)
    anomaly_result = detect_anomalies(feature_df, contamination=contamination)
    result_df = pd.concat([featured_df, anomaly_result], axis=1)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    result_df.to_csv(RESULT_PATH, index=False)

    return result_df


def _find_uploaded_log(db: Session, file_name: str) -> UploadedLog | None:
    statement = (
        select(UploadedLog)
        .where(UploadedLog.stored_filename == file_name)
        .order_by(desc(UploadedLog.uploaded_at))
    )
    return db.execute(statement).scalars().first()


def _save_anomaly_rows(db: Session, analysis_run_id: int, result_df: pd.DataFrame) -> int:
    anomaly_df = result_df[result_df["is_anomaly"] == 1].copy()
    rows = []

    for row_index, row in anomaly_df.iterrows():
        rows.append(
            AnomalyResult(
                analysis_run_id=analysis_run_id,
                row_index=int(row_index),
                ip=str(row.get("ip")) if pd.notna(row.get("ip")) else None,
                method=str(row.get("method")) if pd.notna(row.get("method")) else None,
                path=str(row.get("path")) if pd.notna(row.get("path")) else None,
                status_code=int(row.get("status_code")) if pd.notna(row.get("status_code")) else None,
                hour=int(row.get("hour")) if pd.notna(row.get("hour")) else None,
                response_size=float(row.get("response_size")) if pd.notna(row.get("response_size")) else None,
                anomaly_score=float(row.get("anomaly_score")) if pd.notna(row.get("anomaly_score")) else None,
            )
        )

    if rows:
        db.bulk_save_objects(rows)

    return len(rows)


@app.get("/")
def health_check() -> dict:
    return {"status": "ok", "message": "Log anomaly detection API is running."}


@app.post("/api/db/init")
def initialize_database() -> dict:
    try:
        init_db()
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail=f"Database initialization failed: {error}") from error

    return {"message": "Database tables are ready."}


@app.post("/api/logs/upload")
def upload_log_file(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail="Only CSV, LOG, and TXT files can be uploaded.")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "uploaded.log").name
    save_path = RAW_DIR / safe_name

    with save_path.open("wb") as output:
        shutil.copyfileobj(file.file, output)

    uploaded_log = UploadedLog(
        original_filename=safe_name,
        stored_filename=safe_name,
        file_path=str(save_path),
        file_size=save_path.stat().st_size,
        file_type=suffix.lstrip("."),
    )

    try:
        db.add(uploaded_log)
        db.commit()
        db.refresh(uploaded_log)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail=f"Failed to save upload metadata: {error}") from error

    return {
        "message": "File upload completed.",
        "file_id": uploaded_log.id,
        "file_name": safe_name,
        "saved_path": str(save_path),
    }


@app.post("/api/anomalies/run")
def run_anomaly_detection(request: AnalysisRequest, db: Session = Depends(get_db)) -> dict:
    file_path = _safe_raw_path(request.file_name)
    uploaded_log = _find_uploaded_log(db, file_path.name)
    analysis_run = AnalysisRun(
        uploaded_log_id=uploaded_log.id if uploaded_log else None,
        input_file_name=file_path.name,
        max_rows=request.max_rows,
        contamination=request.contamination,
        status="running",
    )

    try:
        db.add(analysis_run)
        db.commit()
        db.refresh(analysis_run)

        result_df = _run_anomaly_pipeline(
            file_path=file_path,
            max_rows=request.max_rows,
            contamination=request.contamination,
        )
        summary = summarize_anomalies(result_df)
        saved_anomaly_rows = _save_anomaly_rows(db, analysis_run.id, result_df)

        analysis_run.status = "completed"
        analysis_run.total_logs = int(summary["total_logs"])
        analysis_run.anomaly_logs = int(summary["anomaly_logs"])
        analysis_run.anomaly_rate = float(summary["anomaly_rate"])
        analysis_run.result_path = str(RESULT_PATH)
        analysis_run.finished_at = datetime.utcnow()
        db.commit()

    except Exception as error:
        db.rollback()
        analysis_run.status = "failed"
        analysis_run.error_message = str(error)
        analysis_run.finished_at = datetime.utcnow()
        db.add(analysis_run)
        db.commit()
        raise HTTPException(status_code=500, detail=f"Anomaly detection failed: {error}") from error

    return {
        "message": "Anomaly detection completed.",
        "analysis_run_id": analysis_run.id,
        "input_file": file_path.name,
        "result_file": str(RESULT_PATH),
        "saved_anomaly_rows": saved_anomaly_rows,
        "summary": _summary_to_json(summary),
    }


@app.get("/api/results")
def get_analysis_results(limit: int = Query(100, ge=1, le=1000)) -> JSONResponse:
    if not RESULT_PATH.exists():
        raise HTTPException(status_code=404, detail="No analysis result was found. Run detection first.")

    result_df = pd.read_csv(RESULT_PATH)
    summary = summarize_anomalies(result_df)
    rows = result_df.head(limit).where(pd.notna(result_df), None).to_dict(orient="records")

    return JSONResponse(
        content={
            "result_file": str(RESULT_PATH),
            "returned_rows": len(rows),
            "summary": _summary_to_json(summary),
            "rows": rows,
        }
    )


@app.get("/api/analysis-runs")
def list_analysis_runs(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)) -> dict:
    statement = select(AnalysisRun).order_by(desc(AnalysisRun.started_at)).limit(limit)
    runs = db.execute(statement).scalars().all()

    return {
        "runs": [
            {
                "id": run.id,
                "uploaded_log_id": run.uploaded_log_id,
                "input_file_name": run.input_file_name,
                "status": run.status,
                "total_logs": run.total_logs,
                "anomaly_logs": run.anomaly_logs,
                "anomaly_rate": run.anomaly_rate,
                "result_path": run.result_path,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "error_message": run.error_message,
            }
            for run in runs
        ]
    }


@app.get("/api/analysis-runs/{analysis_run_id}/anomalies")
def list_saved_anomalies(
    analysis_run_id: int,
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> dict:
    statement = (
        select(AnomalyResult)
        .where(AnomalyResult.analysis_run_id == analysis_run_id)
        .order_by(AnomalyResult.id)
        .limit(limit)
    )
    anomalies = db.execute(statement).scalars().all()

    return {
        "analysis_run_id": analysis_run_id,
        "returned_rows": len(anomalies),
        "rows": [
            {
                "id": row.id,
                "row_index": row.row_index,
                "ip": row.ip,
                "method": row.method,
                "path": row.path,
                "status_code": row.status_code,
                "hour": row.hour,
                "response_size": row.response_size,
                "anomaly_score": row.anomaly_score,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in anomalies
        ],
    }
