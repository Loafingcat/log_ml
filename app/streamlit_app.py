from pathlib import Path
import sys

import pandas as pd
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

from src.anomaly_model import detect_anomalies
from src.data_loader import load_raw_log
from src.feature_engineering import create_anomaly_features
from src.preprocessing import preprocess_logs
from src.report import summarize_anomalies


PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULT_PATH = PROCESSED_DIR / "anomaly_results.csv"


def run_analysis(log_file: object, contamination: float, max_rows: int) -> pd.DataFrame:
    raw_df = load_raw_log(log_file, max_rows=max_rows)
    processed_df = preprocess_logs(raw_df)
    featured_df, feature_df = create_anomaly_features(processed_df)
    anomaly_result = detect_anomalies(feature_df, contamination=contamination)

    result_df = pd.concat([featured_df, anomaly_result], axis=1)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    result_df.to_csv(RESULT_PATH, index=False)

    return result_df


def show_summary_metrics(summary: dict) -> None:
    col1, col2, col3 = st.columns(3)
    col1.metric("전체 로그 수", f"{summary['total_logs']:,}")
    col2.metric("이상 로그 수", f"{summary['anomaly_logs']:,}")
    col3.metric("이상 비율", f"{summary['anomaly_rate']:.2f}%")


def show_charts(summary: dict) -> None:
    st.subheader("IP별 이상 요청 Top 10")
    if summary["top_anomaly_ips"].empty:
        st.info("표시할 이상 IP 데이터가 없습니다.")
    else:
        st.bar_chart(summary["top_anomaly_ips"])

    st.subheader("Path별 이상 요청 Top 10")
    if summary["top_anomaly_paths"].empty:
        st.info("표시할 이상 Path 데이터가 없습니다.")
    else:
        st.bar_chart(summary["top_anomaly_paths"])

    st.subheader("시간대별 이상 요청")
    if summary["anomalies_by_hour"].empty:
        st.info("표시할 시간대별 이상 요청 데이터가 없습니다.")
    else:
        st.line_chart(summary["anomalies_by_hour"])


def main() -> None:
    st.set_page_config(page_title="웹 서버 로그 이상탐지", layout="wide")
    st.title("비지도학습 기반 웹 서버 로그 이상탐지 대시보드")

    raw_files = sorted(
        path for path in (PROJECT_ROOT / "data" / "raw").glob("*")
        if path.is_file() and not path.name.startswith(".")
    )

    input_mode = st.radio("로그 파일 선택 방식", ["파일 업로드", "data/raw 파일 사용"], horizontal=True)
    uploaded_file = None
    selected_raw_file = None

    if input_mode == "파일 업로드":
        uploaded_file = st.file_uploader("로그 CSV/LOG/TXT 파일 업로드", type=["csv", "log", "txt"])
    else:
        if raw_files:
            selected_raw_file = st.selectbox("data/raw 파일 선택", raw_files, format_func=lambda path: path.name)
        else:
            st.info("data/raw 폴더에 분석할 로그 파일을 넣어주세요.")

    max_rows = st.number_input("최대 읽기 행 수", min_value=1000, max_value=1_000_000, value=100_000, step=1000)
    contamination = st.slider("이상치 예상 비율", min_value=0.001, max_value=0.5, value=0.03, step=0.001)
    log_file = uploaded_file if input_mode == "파일 업로드" else selected_raw_file

    if log_file is None:
        st.info("분석할 로그 파일을 업로드해주세요. 원본 데이터는 CSV, LOG, TXT 형식을 지원합니다.")
        return

    try:
        raw_preview_df = load_raw_log(log_file, max_rows=min(int(max_rows), 1000))
        if hasattr(log_file, "seek"):
            log_file.seek(0)

        st.subheader("데이터 미리보기")
        st.write(f"행 수: {len(raw_preview_df):,}, 컬럼 수: {len(raw_preview_df.columns):,}")
        st.dataframe(raw_preview_df.head(20), use_container_width=True)

        st.subheader("컬럼 목록")
        st.write(list(raw_preview_df.columns))

        if st.button("이상탐지 실행", type="primary"):
            with st.spinner("로그 전처리와 이상탐지를 실행하는 중입니다."):
                result_df = run_analysis(log_file, contamination, int(max_rows))

            summary = summarize_anomalies(result_df)
            anomaly_df = result_df[result_df["is_anomaly"] == 1].copy()

            show_summary_metrics(summary)

            st.subheader("이상 로그 테이블")
            if anomaly_df.empty:
                st.info("탐지된 이상 로그가 없습니다.")
            else:
                st.dataframe(anomaly_df, use_container_width=True)

            show_charts(summary)

            csv_bytes = result_df.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label="분석 결과 CSV 다운로드",
                data=csv_bytes,
                file_name="anomaly_results.csv",
                mime="text/csv",
            )

            st.success(f"분석 결과를 {RESULT_PATH}에 저장했습니다.")

    except Exception as error:
        st.error(f"분석 중 문제가 발생했습니다: {error}")


if __name__ == "__main__":
    main()
