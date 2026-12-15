import json

from . import llm, semantic
from .planner import _parse_json

SYSTEM = """Kamu adalah Evaluator Agent untuk simulasi wawancara. Nilai kandidat HANYA berdasarkan
transkrip yang diberikan. Jangan mengarang jawaban yang tidak ada di transkrip.

OUTPUT: HANYA JSON valid (tanpa markdown) dengan skema:
{
  "overall_score": 0-100,
  "scores": {
    "relevansi": 0-10,
    "struktur_star": 0-10,
    "kejelasan": 0-10,
    "kedalaman": 0-10,
    "ketepatan_teknis": 0-10 atau null jika tidak ada data lowongan
  },
  "strengths": ["..."],
  "weaknesses": ["..."],
  "per_answer": [
    {"question": "pertanyaan pewawancara (ringkas)",
     "answer_summary": "ringkasan jawaban kandidat",
     "star": {"situation": true|false, "task": true|false, "action": true|false, "result": true|false},
     "feedback": "apa yang kurang / sudah bagus",
     "better_answer": "contoh kalimat jawaban yang lebih baik, memakai fakta dari CV/transkrip, jangan mengarang fakta baru"}
  ],
  "recommendations": ["saran latihan konkret"]
}

ATURAN:
- Nilai HANYA pertanyaan yang sudah dijawab oleh kandidat pada transkrip. Jangan menghukum kandidat atas pertanyaan yang tidak sempat dijawab karena sesi diakhiri.
- Metode STAR: Situation, Task, Action, Result. Beri true hanya jika elemen itu benar-benar muncul.
- Jika jawaban kandidat tidak nyambung dengan pertanyaan, skor relevansi rendah dan katakan apa adanya.
- Jika jawaban sangat sedikit (kurang dari 2), sebutkan bahwa penilaian terbatas.
- ketepatan_teknis: seberapa tepat jawaban teknis kandidat terhadap syarat wajib lowongan. Isi null jika tidak ada data lowongan.
- Jangan menilai emosi atau kepribadian. Data audio hanya konteks tambahan untuk saran penyampaian.
- Jangan menyimpulkan kata pengisi atau jeda dari transkrip; transkrip tidak memuatnya. Gunakan hanya DATA PENYAMPAIAN AUDIO.
- Tulis dalam bahasa yang sama dengan sesi. Bersikap jujur, spesifik, dan membangun."""


def _evaluated_turns(session) -> list:
    """Ambil turns tetapi abaikan turn AI terakhir jika belum ada jawaban user sesudahnya."""
    turns = list(session.turns or [])
    while turns and turns[-1].role == "ai":
        turns.pop()
    return turns


def _transcript(session) -> str:
    lines = []
    turns = _evaluated_turns(session)
    for t in turns:
        who = "PEWAWANCARA" if t.role == "ai" else "KANDIDAT"
        lines.append(f"{who}: {t.text}")
    return "\n".join(lines)


def _job_context(job) -> str:
    if not job or job.get("error"):
        return ""
    parts = (job.get("must_have") or []) + (job.get("tech_stack") or [])
    return "Syarat lowongan: " + "; ".join(str(p) for p in parts) if parts else ""


def _compute_per_question_semantics(session, job) -> tuple[float | None, list[dict]]:
    """Hitung relevansi semantik per pertanyaan via Qdrant/embedding dan rata-rata sesinya."""
    ctx_job = _job_context(job)
    scores: list[float] = []
    per_question: list[dict] = []
    last_q = ""
    q_idx = 0
    turns = _evaluated_turns(session)
    for t in turns:
        if t.role == "ai":
            last_q = t.text
        elif t.role == "user" and (t.text or "").strip():
            q_idx += 1
            s = semantic.index_answer_and_score(
                str(session.id), q_idx, last_q, t.text, ctx_job
            )
            if s is not None:
                scores.append(s)
            per_question.append({"turn": q_idx, "question": last_q, "semantic_score": s})
    avg = round(sum(scores) / len(scores), 1) if scores else None
    return avg, per_question


def evaluate(session, delivery: dict) -> dict:
    cv = (session.cv_text or "").strip()[:4000] or "(tidak ada CV)"
    job = (session.plan or {}).get("job")
    job_txt = (
        json.dumps(job, ensure_ascii=False)[:2500]
        if job and not job.get("error")
        else "(tidak ada data lowongan)"
    )
    user_msg = f"""SKENARIO: {session.scenario}
BAHASA SESI: {"Indonesia" if session.language == "id" else "English"}

LOWONGAN YANG DITUJU (JSON):
{job_txt}

CV KANDIDAT (ringkas):
{cv}

TRANSKRIP:
{_transcript(session)}

DATA PENYAMPAIAN AUDIO (hasil hitung otomatis):
{json.dumps(delivery.get("overall"), ensure_ascii=False)}
"""
    pref = getattr(session, "llm_provider", "auto") or "auto"
    text, provider = llm.chat(
        SYSTEM,
        [{"role": "user", "content": user_msg}],
        temperature=0.2,
        preferred_provider=pref,
    )
    report = _parse_json(text)
    report["delivery"] = delivery
    tone = (delivery.get("overall") or {}).get("voice_tone_indicator")
    if tone:
        delivery["voice_tone_indicator"] = tone

    try:
        semantic.index_session_knowledge(
            str(session.id), session.cv_text or "", session.job_text or ""
        )
    except Exception as e:
        print(f"[evaluator] index_session_knowledge dilewati: {e}")

    avg_score, per_q_scores = _compute_per_question_semantics(session, job)
    per_answer = report.get("per_answer")
    if not isinstance(per_answer, list):
        per_answer = []
        report["per_answer"] = per_answer
    for idx, item in enumerate(per_answer):
        if isinstance(item, dict):
            item["semantic_score"] = (
                per_q_scores[idx]["semantic_score"]
                if idx < len(per_q_scores)
                else avg_score
            )
    report["per_question"] = per_answer
    report["semantic_relevance_score"] = avg_score
    report["vector_store"] = semantic.qdrant_status()
    report["evaluator_llm"] = provider
    return report
