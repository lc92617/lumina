import os
import sys

# Ensure project root is in the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path

from backend.data import resolve_security_profile, search_securities
from backend.services import AnalysisService


app = FastAPI(title="Technical Trading Master Agent Dashboard")
analysis_service = AnalysisService()

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Root directory of workspace
BASE_DIR = Path(__file__).resolve().parent.parent

# Serve frontend static assets if they exist
frontend_dir = BASE_DIR / "frontend"
if frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

@app.get("/", response_class=HTMLResponse)
def read_root():
    """
    Serves the main dashboard page index.html.
    """
    index_file = BASE_DIR / "frontend" / "index.html"
    if index_file.exists():
        with open(index_file, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Frontend index.html not found. Please verify folder structure.</h1>")

@app.get("/wave-chart", response_class=HTMLResponse)
def get_wave_chart():
    """
    Serves the standalone wave chart page.
    """
    wave_file = BASE_DIR / "frontend" / "wave_chart.html"
    if wave_file.exists():
        with open(wave_file, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Wave chart page not found.</h1>")

@app.get("/api/analyze")
async def analyze_stock(
    symbol: str = Query("600519", description="Stock Code"),
    name: str = Query("贵州茅台", description="Stock Name"),
    sector_code: str = Query("801120", description="Sector Index Code"),
    sector_name: str = Query("食品饮料-饮料制造", description="Sector Level 1 - Level 2"),
    period: str = Query("day", description="Price cycle (day, week, month)")
):
    """
    Analysis endpoint: Raw Data -> Computations -> Scorer.
    Returns objective JSON immediately in milliseconds.
    """
    try:
        return analysis_service.analyze(
            symbol=symbol,
            name=name,
            sector_code=sector_code,
            sector_name=sector_name,
            period=period,
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}

from fastapi.responses import StreamingResponse

@app.get("/api/analyze-stream")
async def analyze_stock_stream(
    symbol: str = Query("600519", description="Stock Code"),
    name: str = Query("贵州茅台", description="Stock Name"),
    sector_code: str = Query("801120", description="Sector Index Code"),
    sector_name: str = Query("食品饮料-饮料制造", description="Sector Level 1 - Level 2"),
    period: str = Query("day", description="Price cycle (day, week, month)")
):
    """
    Streaming analysis endpoint. Emits staged JSON events:
    market_data -> analysis_panel -> report_start/report_chunk/report_done.
    """
    return StreamingResponse(
        analysis_service.analyze_stream(
            symbol=symbol,
            name=name,
            sector_code=sector_code,
            sector_name=sector_name,
            period=period,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@app.get("/api/stream-report")
async def stream_report(
    symbol: str = Query("600519", description="Stock Code"),
    name: str = Query("贵州茅台", description="Stock Name"),
    sector_code: str = Query("801120", description="Sector Index Code"),
    sector_name: str = Query("食品饮料-饮料制造", description="Sector Level 1 - Level 2"),
    skip_llm: bool = Query(False, description="Skip LLM and stream local template"),
    period: str = Query("day", description="Price cycle (day, week, month)")
):
    """
    Streaming endpoint: Runs calculations and streams the text output chunk-by-chunk.
    """
    try:
        return StreamingResponse(
            analysis_service.stream_report(
                symbol=symbol,
                name=name,
                sector_code=sector_code,
                sector_name=sector_name,
                skip_llm=skip_llm,
                period=period,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    except Exception as e:
        async def err_gen():
            yield f"错误：系统生成失败 ({str(e)})"
        return StreamingResponse(err_gen(), media_type="text/event-stream")

@app.get("/api/search-stock")
def search_stock(keyword: str = Query(..., description="Search keyword")):
    return search_securities(keyword)

@app.get("/api/resolve-stock")
def resolve_stock(symbol: str = Query(..., description="Stock code or name to resolve")):
    """
    Exposes stock information resolution: maps stock code to name, exchange code,
    and resolves its Level 1 and Level 2 ShenWan industry codes and names.
    """
    return resolve_security_profile(symbol)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
