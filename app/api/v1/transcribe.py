from fastapi import APIRouter, Depends
import requests
from app.middleware.auth import require_roles

router = APIRouter(prefix="/transcribe", tags=["Transcription"])

@router.post("/start")
def start_transcription(user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    try:
        response = requests.post("http://localhost:3001/start-transcription", timeout=5)
        return {"status": "transcription started", "details": response.json()}
    except requests.exceptions.ConnectionError:
        return {"status": "error", "message": "Deepgram service not running"}

@router.get("/status")
def get_transcription_status(user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    try:
        response = requests.get("http://localhost:3001/health", timeout=3)
        return response.json()
    except requests.exceptions.ConnectionError:
        return {"status": "error", "message": "Deepgram service not running"}