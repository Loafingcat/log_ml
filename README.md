# Web Server Log Anomaly Detection Dashboard

웹 서버 access log를 분석해 비정상적인 요청 패턴을 탐지하고, 결과를 API와 대시보드로 확인할 수 있는 이상탐지 프로젝트입니다.

이 프로젝트는 단순히 로그 파일을 화면에 보여주는 것이 아니라, 로그 데이터를 전처리하고 IP/path 기준 집계 feature를 만든 뒤 Isolation Forest 기반 비지도학습 모델로 이상 요청을 탐지합니다. 분석 결과는 CSV와 PostgreSQL에 저장되며, FastAPI 백엔드와 Streamlit 프론트엔드를 Docker Compose로 함께 실행할 수 있습니다.

## 프로젝트 목적

웹 서버 access log에는 정상 사용자 요청뿐 아니라 크롤러, 반복 요청, 오류를 유발하는 요청, 특정 IP의 과도한 접근, 특정 경로에 집중되는 에러 요청 등이 함께 기록됩니다.

이 프로젝트의 목적은 정답 라벨이 없는 로그 데이터에서도 비지도학습을 활용해 의심스러운 요청을 찾아내고, 운영자가 다음 정보를 빠르게 확인할 수 있도록 하는 것입니다.

- 이상 요청으로 탐지된 로그
- 이상 요청이 많은 IP
- 에러가 집중되는 path
- 시간대별 이상 요청 패턴
- 분석 실행 이력
- 저장된 이상탐지 결과

## 주요 기능

- CSV, LOG, TXT 형식의 웹 서버 로그 로딩
- Apache/Nginx access log 형식 파싱
- timestamp, IP, method, path, status code, response size 전처리
- IP/path 기반 집계 feature 생성
- Isolation Forest 기반 이상탐지
- 이상탐지 결과 CSV 저장
- PostgreSQL 저장
  - 업로드한 로그 파일 메타데이터
  - 분석 실행 이력
  - 이상탐지 결과
- FastAPI 백엔드 API 제공
- Streamlit 대시보드 제공
- Docker Compose 기반 통합 실행

## 기술 스택

- Python
- pandas, numpy
- scikit-learn
- FastAPI, Uvicorn
- Streamlit
- PostgreSQL
- SQLAlchemy
- Docker, Docker Compose
- matplotlib, plotly

## 전체 구조

```text
log-anomaly-dashboard/
│
├── api/
│   ├── main.py              # FastAPI 엔드포인트
│   ├── database.py          # SQLAlchemy DB 연결 설정
│   ├── models.py            # PostgreSQL 테이블 모델
│   └── __init__.py
│
├── app/
│   ├── streamlit_app.py     # Streamlit 대시보드
│   └── __init__.py
│
├── data/
│   ├── raw/                 # 원본 로그 파일
│   └── processed/           # 분석 결과 CSV
│
├── src/
│   ├── data_loader.py       # 로그 로딩
│   ├── preprocessing.py     # 전처리
│   ├── feature_engineering.py
│   ├── anomaly_model.py     # Isolation Forest 실행
│   ├── report.py            # 요약 정보 생성
│   └── __init__.py
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── README.md
└── .gitignore
```

## 분석 흐름

1. 로그 파일 업로드 또는 `data/raw/` 파일 선택
2. 원본 로그 로딩
3. 주요 컬럼 자동 탐지 및 전처리
4. 이상탐지용 숫자 feature 생성
5. StandardScaler로 feature 스케일링
6. Isolation Forest 모델로 이상 요청 탐지
7. 결과 CSV 저장
8. PostgreSQL에 분석 이력과 이상 로그 저장
9. Streamlit 또는 FastAPI API로 결과 확인

## 생성하는 주요 Feature

- `ip_request_count`: 해당 IP의 전체 요청 수
- `ip_error_count`: 해당 IP의 에러 요청 수
- `ip_unique_path_count`: 해당 IP가 접근한 고유 path 수
- `path_request_count`: 해당 path의 전체 요청 수
- `path_error_count`: 해당 path의 에러 요청 수
- `hour`: 요청 발생 시간대
- `is_error`: HTTP status code 400 이상 여부
- `response_size`: 응답 크기
- `status_code`: HTTP 상태 코드

## Docker Compose 실행 방법

FastAPI backend, Streamlit frontend, PostgreSQL을 한 번에 실행합니다.

```bash
docker-compose up --build
```

Docker Compose v2 명령을 사용하는 환경에서는 다음 명령도 사용할 수 있습니다.

```bash
docker compose up --build
```

실행 후 접속 주소:

```text
FastAPI API:  http://localhost:8000
API 문서:     http://localhost:8000/docs
Streamlit:    http://localhost:8501
PostgreSQL:   localhost:5432
```

최초 실행 후 PostgreSQL 테이블을 생성합니다.

```bash
curl -X POST http://localhost:8000/api/db/init
```

Windows PowerShell에서는 다음 명령을 사용할 수 있습니다.

```powershell
Invoke-WebRequest -Method POST http://localhost:8000/api/db/init
```

컨테이너 중지:

```bash
docker-compose down
```

PostgreSQL 볼륨까지 삭제:

```bash
docker-compose down -v
```

## 로컬 실행 방법

패키지 설치:

```bash
pip install -r requirements.txt
```

PostgreSQL 연결 문자열 설정:

```powershell
$env:DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/log_anomaly"
```

FastAPI 실행:

```bash
uvicorn api.main:app --reload
```

Streamlit 실행:

```bash
streamlit run app/streamlit_app.py
```

## FastAPI API

### DB 초기화

```text
POST /api/db/init
```

SQLAlchemy 모델 기준으로 PostgreSQL 테이블을 생성합니다.

### 로그 파일 업로드

```text
POST /api/logs/upload
```

CSV, LOG, TXT 파일을 업로드하고 `data/raw/`에 저장합니다. 업로드 파일의 메타데이터는 `uploaded_logs` 테이블에 저장됩니다.

### 이상탐지 실행

```text
POST /api/anomalies/run
```

요청 예시:

```json
{
  "file_name": "access.log",
  "max_rows": 100000,
  "contamination": 0.03
}
```

분석 결과는 `data/processed/anomaly_results.csv`에 저장되며, 분석 실행 이력은 `analysis_runs`, 이상 로그 결과는 `anomaly_results` 테이블에 저장됩니다.

### CSV 결과 조회

```text
GET /api/results
```

저장된 CSV 결과를 읽어 요약 정보와 일부 row를 반환합니다.

### 분석 실행 이력 조회

```text
GET /api/analysis-runs
```

최근 분석 실행 이력을 조회합니다.

### 저장된 이상 로그 조회

```text
GET /api/analysis-runs/{analysis_run_id}/anomalies
```

특정 분석 실행에서 DB에 저장된 이상 로그를 조회합니다.

## PostgreSQL 테이블

### `uploaded_logs`

업로드한 로그 파일의 메타데이터를 저장합니다.

- 원본 파일명
- 저장 파일명
- 파일 경로
- 파일 크기
- 파일 형식
- 업로드 시간

### `analysis_runs`

이상탐지 실행 단위의 이력을 저장합니다.

- 분석 대상 파일명
- 최대 분석 row 수
- contamination 값
- 실행 상태
- 전체 로그 수
- 이상 로그 수
- 이상 비율
- 결과 CSV 경로
- 시작/종료 시간
- 실패 시 에러 메시지

### `anomaly_results`

탐지된 이상 로그 행을 저장합니다.

- 분석 실행 ID
- 원본 row index
- IP
- method
- path
- status code
- hour
- response size
- anomaly score

## Streamlit 대시보드

현재 Streamlit 대시보드는 기존 `src/` 분석 모듈을 직접 호출하는 구조입니다. 대시보드에서는 다음 항목을 확인할 수 있습니다.

- 데이터 미리보기
- 컬럼 목록
- 이상탐지 실행
- 전체 로그 수 / 이상 로그 수 / 이상 비율
- 이상 로그 테이블
- IP별 이상 요청 Top 10
- Path별 이상 요청 Top 10
- 시간대별 이상 요청 추이
- 분석 결과 CSV 다운로드

향후 단계에서는 Streamlit이 FastAPI API를 호출하는 구조로 변경할 수 있습니다.

## 현재 한계

- 모델 학습/탐지는 요청 시 동기 방식으로 실행됩니다.
- 대용량 로그는 `max_rows`로 일부 row만 분석하는 방식입니다.
- DB 마이그레이션 도구는 아직 적용하지 않았습니다.
- Streamlit은 아직 FastAPI를 호출하지 않고 로컬 분석 모듈을 직접 사용합니다.
- 실제 운영 환경의 인증, 권한, 파일 보안 처리는 포함하지 않았습니다.

## 향후 개선 방향

- Streamlit에서 FastAPI 호출 방식으로 변경
- Celery 또는 백그라운드 작업 큐 기반 비동기 분석
- Alembic 기반 DB 마이그레이션
- 분석 결과 필터링 기능 추가
- 기간별, IP별, path별 상세 분석 화면 추가
- 모델 파라미터 튜닝 UI 추가
- Docker 운영/개발 환경 분리
