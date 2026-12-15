import base64
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import InterviewSession, Turn
from ..services import llm, stt, tts, planner, evaluator, semantic
from ..services import metrics as audio_metrics
from ..services.interviewer import MAX_QUESTIONS, build_system_prompt

_pool = ThreadPoolExecutor(max_workers=2)

router = APIRouter(prefix="/sessions", tags=["interview"])

KICKOFF = "(Sesi dimulai. Silakan mulai wawancara dengan sapaan singkat dan pertanyaan pertama.)"


def _get_session(db: Session, session_id: str) -> InterviewSession:
    session_id = session_id.strip()
    s = db.get(InterviewSession, session_id)
    if not s:
        raise HTTPException(404, "Sesi tidak ditemukan")
    return s


def _history(s: InterviewSession) -> list[dict]:
    msgs = [{"role": "user", "content": KICKOFF}]
    for t in s.turns:
        msgs.append({"role": t.role, "content": t.text})
    return msgs


def _ai_reply(db: Session, s: InterviewSession) -> tuple[Turn, str]:
    ai_done = sum(1 for t in s.turns if t.role == "ai")
    system = build_system_prompt(s, ai_done)
    pref = getattr(s, "llm_provider", "auto") or "auto"
    text, provider = llm.chat(system, _history(s), preferred_provider=pref)
    turn = Turn(session_id=s.id, role="ai", text=text)
    db.add(turn)
    if ai_done + 1 > MAX_QUESTIONS:
        s.status = "finished"
    db.commit()
    db.refresh(s)
    return turn, provider


def _stt_hint(s: InterviewSession) -> str:
    """Kata-kata khusus dari CV supaya Whisper tidak salah tulis istilah/singkatan."""
    terms = []
    for w in re.findall(r"\b[A-Z][A-Za-z0-9+#.]{2,}\b", s.cv_text or ""):
        if w not in terms:
            terms.append(w)
    return f"Wawancara {s.scenario}. Istilah: " + ", ".join(terms[:30])


def _pack_audio(text: str, language: str, persona: str, include: bool) -> str | None:
    if not include:
        return None
    try:
        return base64.b64encode(tts.synthesize(text, language, persona)).decode()
    except Exception as e:
        print(f"[tts] synthesize error: {e}")
        return None  # TTS gagal -> frontend bisa fallback ke teks / speechSynthesis


@router.post("/{session_id}/plan")
def make_plan(session_id: str, db: Session = Depends(get_db)):
    """Jalankan Planner Agent + GitHub fact-checker (bisa dites terpisah)."""
    s = _get_session(db, session_id)
    if s.turns:
        raise HTTPException(400, "Sesi sudah dimulai")
    s.plan = planner.build_plan(s)
    db.commit()
    return s.plan


@router.post("/{session_id}/start")
def start_interview(
    session_id: str,
    audio: bool = Query(True, description="False = skip TTS (buat tes di Swagger)"),
    db: Session = Depends(get_db),
):
    s = _get_session(db, session_id)
    if s.turns:
        raise HTTPException(400, "Sesi sudah dimulai")
    if s.plan is None:                      # belum ada rencana -> bikin dulu
        s.plan = planner.build_plan(s)
        db.commit()
    s.status = "active"
    try:
        turn, provider = _ai_reply(db, s)
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    return {
        "ai_text": turn.text,
        "ai_audio_b64": _pack_audio(turn.text, s.language, s.persona, audio),
        "llm_provider": provider,
        "finished": s.status == "finished",
    }


@router.post("/{session_id}/turn")
def user_turn(
    session_id: str,
    file: UploadFile | None = File(None, description="Rekaman suara user (webm/mp3/m4a/wav)"),
    text_override: str | None = Form(None, description="Fallback jawaban teks jika tidak mengirim file audio"),
    audio: bool = Query(True),
    db: Session = Depends(get_db),
):
    s = _get_session(db, session_id)
    if s.status == "finished":
        raise HTTPException(400, "Sesi sudah selesai")
    if not s.turns:
        raise HTTPException(400, "Panggil /start dulu")

    override_clean = (text_override or "").strip()
    if override_clean:
        user_text = override_clean
        stt_ms = 0
        db.add(
            Turn(
                session_id=s.id,
                role="user",
                text=user_text,
                audio_seconds=None,
                metrics={"source": "text_fallback"},
            )
        )
        db.commit()
        db.refresh(s)
    else:
        if file is None:
            raise HTTPException(400, "Kirim file audio atau isi text_override")

        data = file.file.read()
        if not data:
            raise HTTPException(400, "File audio kosong")
        if len(data) > 25 * 1024 * 1024:
            raise HTTPException(400, "Audio maksimal 25 MB")

        filename = file.filename or "audio.webm"
        if not Path(filename).suffix:
            filename += ".webm"

        # 1) STT
        t_stt = time.perf_counter()
        try:
            tr = stt.transcribe(data, filename, s.language, prompt=_stt_hint(s))
        except Exception as e:
            raise HTTPException(502, f"STT gagal: {e}")
        stt_ms = round((time.perf_counter() - t_stt) * 1000)
        if not tr["text"]:
            raise HTTPException(422, "Suara tidak terdeteksi, coba ulangi")

        # Analisis audio opsional (tidak boleh menghambat /turn): emosi HF jalan paralel
        tone_future = _pool.submit(semantic.analyze_audio_emotion, data)
        silence_ratio = audio_metrics.acoustic_silence_ratio(data)
        try:
            voice_tone = tone_future.result(timeout=8)
        except Exception:
            voice_tone = None

        user_text = tr["text"]
        db.add(
            Turn(
                session_id=s.id,
                role="user",
                text=user_text,
                audio_seconds=tr["duration"],
                metrics={  # dipakai metrik penyampaian
                    "words": tr["words"],
                    "acoustic_silence_ratio": silence_ratio,
                    "voice_tone": voice_tone,
                },
            )
        )
        db.commit()
        db.refresh(s)

    # 2) LLM + 3) TTS
    t_llm = time.perf_counter()
    try:
        turn, provider = _ai_reply(db, s)
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    llm_ms = round((time.perf_counter() - t_llm) * 1000)

    t_tts = time.perf_counter()
    audio_b64 = _pack_audio(turn.text, s.language, s.persona, audio)
    tts_ms = round((time.perf_counter() - t_tts) * 1000)

    return {
        "user_text": user_text,
        "ai_text": turn.text,
        "ai_audio_b64": audio_b64,
        "llm_provider": provider,
        "finished": s.status == "finished",
        "latency_ms": {"stt_ms": stt_ms, "llm_ms": llm_ms, "tts_ms": tts_ms},
    }


@router.post("/{session_id}/finish")
def finish_interview(
    session_id: str,
    refresh: bool = Query(False, description="True = hitung ulang laporan"),
    db: Session = Depends(get_db),
):
    s = _get_session(db, session_id)
    user_turns = [t for t in s.turns if t.role == "user"]
    if not user_turns:
        raise HTTPException(400, "Belum ada jawaban kandidat")
    if s.report and not refresh:
        return s.report

    delivery = audio_metrics.summarize(user_turns)
    try:
        report = evaluator.evaluate(s, delivery)
    except Exception as e:
        raise HTTPException(502, f"Evaluator gagal: {e}")

    s.report = report
    s.status = "finished"
    db.commit()
    return report
