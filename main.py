import os
import uvicorn
from fastapi import FastAPI, Form, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

# Load local .env variables for testing
load_dotenv()

from agent import analyze_content

app = FastAPI(title="NewsGuard", version="1.0.0")

# Setup static frontend
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.get("/health")
def health():
    return {"status": "ok", "service": "NewsGuard"}

# ── Endpoint: Text Fact Checker ─────────────────────────────────────
@app.post("/analyze/text")
async def analyze_text(content: str = Form(...)):
    try:
        report = await analyze_content(text=content)
        return JSONResponse(content={"status": "success", "report": report})
    except Exception as e:
        import traceback
        err = traceback.format_exc()
        print("Model error:", err)
        raise HTTPException(status_code=500, detail=str(e))

# ── Endpoint: Multimodal (Audio/Images) ─────────────────────────
@app.post("/analyze/file")
async def analyze_file(file: UploadFile = File(...), context: str = Form(None)):
    data = await file.read()
    mime = file.content_type

    if not mime or (not mime.startswith("image/") and not mime.startswith("audio/")):
        raise HTTPException(status_code=400, detail="Unrecognized file type. Must be an image or audio file.")

    try:
        report = await analyze_content(text=context, mime_type=mime, data_bytes=data)
        return JSONResponse(content={"status": "success", "report": report})
    except Exception as e:
        import traceback
        err = traceback.format_exc()
        print("Model error:", err)
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)
