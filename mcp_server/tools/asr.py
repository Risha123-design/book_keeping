import whisper
from mcp_server.app import mcp

model = None


def get_model():
    global model
    if model is None:
        model = whisper.load_model("small")
    return model

@mcp.tool()
async def asr_transcribe(audio_path: str, language: str | None = None) -> dict:
    """
    Transcribe farmer voice note.
    """
    result = get_model().transcribe(audio_path, language=language, fp16=False)

    text = result["text"].strip()
    segments = result.get("segments", [])

    if segments:
        avg_logprob = sum(s["avg_logprob"] for s in segments) / len(segments)
        confidence = min(max((avg_logprob + 1), 0), 1)
    else:
        confidence = 0.0

    return {
        "text": text,
        "confidence": round(confidence, 2),
        "language": result.get("language")
    }
