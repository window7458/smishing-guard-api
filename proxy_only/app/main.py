from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx

from .settings import settings
from .models import AnalyzeRequest, AnalyzeResponse, AnalyzeResult

app = FastAPI(title="Smishing Guard API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"ok": True}

def _normalize_model_response(data: dict, fallback_request_id: str) -> AnalyzeResponse:
    # 가능한 필드 후보들을 최대한 흡수해서 표준 형태로 변환
    req_id = data.get("request_id") or data.get("requestId") or fallback_request_id

    # result가 nested일 수도, top-level일 수도 있음
    result = data.get("result") if isinstance(data.get("result"), dict) else data

    label = result.get("label") or result.get("verdict") or result.get("class") or "불명"
    if label not in ["스미싱", "정상", "불명"]:
        # 모델이 다른 라벨을 주면 '불명' 처리 (프론트에서 안전/위험 오판 방지)
        label = "불명"

    score = result.get("score")
    try:
        score = float(score) if score is not None else None
    except Exception:
        score = None

    reasons = result.get("reasons") or result.get("reasons_kor") or result.get("patterns") or []
    if isinstance(reasons, str):
        reasons = [reasons]
    if not isinstance(reasons, list):
        reasons = []

    # explanation만 있을 경우 라인 단위로 분해
    if not reasons:
        expl = result.get("explanation") or result.get("reason") or ""
        if isinstance(expl, str) and expl.strip():
            reasons = [line.strip("-• ").strip() for line in expl.splitlines() if line.strip()]

    return AnalyzeResponse(
        request_id=req_id,
        result=AnalyzeResult(
            label=label,
            score=score,
            reasons=[str(r) for r in reasons if str(r).strip()],
            raw=data,
        ),
    )

@app.post("/api/v1/analyze", response_model=AnalyzeResponse)
async def analyze(req: AnalyzeRequest):
    # ✅ 더미/휴리스틱 금지: 모델 서버 호출이 실패하면 그대로 에러
    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            r = await client.post(
                settings.model_url,
                json={
                    "request_id": req.request_id,
                    "text": req.text,
                    "channel": req.channel,
                },
                headers={"Content-Type": "application/json"},
            )
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"MODEL_SERVER_ERROR: {e}")

    try:
        return _normalize_model_response(data, req.request_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"RESPONSE_NORMALIZE_ERROR: {e}")
