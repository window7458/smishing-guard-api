# Smishing Guard API — 스미싱 문자 분석 백엔드 (FastAPI)

> 문자 · DM 내용을 보내면 **스미싱 / 정상 / 불명**과 이유를 돌려주는 웹앱용 백엔드.
> 프론트는 항상 이 서버의 `/v1/*` 만 부르고, 이 서버가 **모델 서버로 대신 요청(프록시)** 하며, 모델이 응답하지 않으면 **규칙 기반 판별로 대신** 답한다.

| | |
|---|---|
| 기간 | 2026.02 (스미싱 탐지 대회 출품 서비스의 백엔드) |
| 담당 | 백엔드 전체 (API 설계 · 모델 서버 연동 · 기록 저장 · 배포 설정), 프론트엔드 API 연동 · 결과 화면 |
| 기술 | FastAPI · Pydantic · httpx · SQLite · Docker |

## 구조
```
[웹 프론트 (React)] ──/v1/analyze──▶ [Smishing Guard API] ──MODEL_URL──▶ [모델 서버 (GPU)]
        ▲                                   │  실패 · 미설정이면
        └──── 결과 · 기록 ◀─────────────────┘  규칙 기반 판별 (app/heuristic.py)
                                            └─ 기록: SQLite (브라우저별 X-Client-Id)
```

| 폴더 | 내용 |
|---|---|
| `app/` | **기본판**: 모델 프록시 + 규칙 판별 대체 + 분석 기록(SQLite) + 공유받기 |
| `proxy_only/` | **배포판**: 모델 서버로만 판정 (대체 판별 없음 — 오판을 숨기지 않도록), 응답 형식 정규화 |
| `frontend/` | **웹 화면** (React · Vite · Tailwind): 문자 입력 → 분석 중 → 위험 / 안전 결과, 받은 문자 목록, 기록 |

## 기능 (`app/`)
| 엔드포인트 | 하는 일 |
|---|---|
| `POST /v1/analyze` | 문자 분석. `MODEL_URL` 이 있으면 모델 서버로, 실패하면 규칙 판별 |
| `POST /v1/analysis` · `GET /v1/analysis` · `GET /v1/analysis/{id}` | 분석 결과 저장 · 목록(커서 페이지) · 상세 — **브라우저(X-Client-Id)별**로 SQLite 에 남아 새로고침해도 유지 |
| `POST /share` → `GET /v1/shared-text` | 휴대폰 **공유하기(Web Share Target)** 로 받은 문자를 바로 분석 화면에 넘김 |
| `GET /v1/inbox` · `/v1/messages/{id}` | 데모용 받은 편지함 |

### 규칙 기반 판별 (`app/heuristic.py`)
링크 포함(+0.35)과 5가지 수법 표현(+0.15씩)으로 점수를 매긴다 — 정부기관 사칭 · 금전 요구 · 긴급성/압박 · 택배 사칭 · 인증/로그인 유도.
0.6 이상 **스미싱**, 0.4 이상 **불명**, 그 아래 **정상**. 걸린 수법과 권장 행동(링크 클릭 금지, 공식 채널 확인 등)을 함께 돌려준다.

예) `[국세청] 미납 세금이 있습니다. 오늘까지 확인 http://bit.ly/abc` → **스미싱 0.75** (URL 포함 · 정부기관 사칭 · 긴급성/압박)

### 배포판 (`proxy_only/`)
- 모델 서버마다 응답 키가 달라도(`label`/`verdict`/`class`, `reasons`/`explanation` …) 하나의 형식으로 맞춘다.
- 모델이 모르는 라벨을 주면 **불명** 처리 — 프론트에서 안전/위험을 잘못 보여 주지 않게.
- 모델 서버가 실패하면 502 를 그대로 돌려준다(가짜 결과로 덮지 않음).

## 실행
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000     # 문서: http://localhost:8000/docs
```
| 환경 변수 | 뜻 |
|---|---|
| `MODEL_URL` | 모델 서버 주소 (없으면 규칙 판별만) |
| `ALLOWED_ORIGINS` | CORS 허용 도메인 (쉼표 구분) |
| `DB_PATH` | 기록 DB 위치 (기본 `./data/app.db`) |

Docker: `docker build -t smishing-guard . && docker run -p 8000:8000 -e MODEL_URL=... smishing-guard`

### 프론트엔드
```bash
cd frontend
cp .env.example .env      # VITE_API_BASE=백엔드 주소
npm install && npm run dev
```
`src/app/api/client.ts`가 배포판의 `POST /api/v1/analyze`를 부릅니다. 화면 틀은 Figma에서 잡고 내보낸 뒤, API 연동과 결과 화면을 붙였습니다. UI 컴포넌트는 shadcn/ui(MIT)이고, 출처는 `frontend/ATTRIBUTIONS.md`에 있습니다.
