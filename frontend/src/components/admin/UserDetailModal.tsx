import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowDownUp,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  Download,
  FileText,
  Loader2,
  Lock,
  Mail,
  X,
  XCircle,
} from 'lucide-react';
import {
  AdminUserDetail,
  ApiError,
  CvInfo,
  adminFetchCvBlob,
  adminGetUser,
} from '../../services/authApi.ts';
import {
  ActivityIcon,
  AssessmentBadge,
  Avatar,
  SCORE_LABELS,
  formatBytes,
  formatDateTime,
  formatRelative,
  scoreColor,
} from './adminUi.tsx';

interface UserDetailModalProps {
  userId: number;
  onClose: () => void;
  onAuthExpired: () => void;
}

export const UserDetailModal: React.FC<UserDetailModalProps> = ({ userId, onClose, onAuthExpired }) => {
  const [detail, setDetail] = useState<AdminUserDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    adminGetUser(userId)
      .then((d) => !cancelled && setDetail(d))
      .catch((e: ApiError) => {
        if (cancelled) return;
        if (e.status === 401) onAuthExpired();
        else setError(e.message || 'Gagal memuat detail user');
      });
    return () => {
      cancelled = true;
    };
  }, [userId, onAuthExpired]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/70 backdrop-blur-sm p-4 sm:p-8" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        className="relative w-full max-w-6xl rounded-2xl bg-[#07090e] border border-white/[0.1] shadow-2xl animate-smooth-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sticky top-0 z-10 flex items-center justify-between gap-4 px-6 py-4 border-b border-white/[0.08] bg-[#07090e]/95 backdrop-blur rounded-t-2xl">
          <div>
            <span className="text-[11px] font-mono uppercase tracking-widest text-slate-400">Detail User · Read-Only</span>
            <div className="text-lg font-black uppercase tracking-tight">
              {detail ? detail.user.name || detail.user.email : 'Memuat…'}
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-[10px] font-mono uppercase bg-white/[0.05] border border-white/10 text-slate-400">
              <Lock className="w-3 h-3" /> Hanya Lihat
            </span>
            <button onClick={onClose} className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-white/[0.06]" aria-label="Tutup">
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div className="p-6 space-y-6">
          {error ? (
            <div className="p-8 text-center text-xs font-mono text-rose-300">{error}</div>
          ) : !detail ? (
            <div className="p-16 text-center text-xs font-mono text-slate-400 flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin" /> Memuat detail user…
            </div>
          ) : (
            <>
              <ProfileCard detail={detail} />
              <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
                <div className="lg:col-span-2">
                  <Timeline logs={detail.activity_logs} />
                </div>
                <div className="lg:col-span-3">
                  <CvPanel cvs={detail.cv_history} onAuthExpired={onAuthExpired} />
                </div>
              </div>
              <AssessmentView detail={detail} />
            </>
          )}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ profile */
const ProfileCard: React.FC<{ detail: AdminUserDetail }> = ({ detail }) => {
  const { user } = detail;
  const items = [
    { label: 'Terdaftar', value: formatDateTime(user.created_at) },
    { label: 'Login Terakhir', value: formatDateTime(user.last_login_at) },
    { label: 'Jumlah CV', value: `${detail.cv_history.length} file` },
    { label: 'Sesi Penilaian', value: `${detail.assessments.length} sesi` },
  ];
  return (
    <div className="rounded-2xl bg-white/[0.02] border border-white/[0.08] p-6 flex flex-col md:flex-row md:items-center gap-6">
      <div className="flex items-center gap-4 min-w-0">
        <Avatar name={user.name} email={user.email} src={user.avatar_url} size="lg" />
        <div className="min-w-0">
          <div className="text-xl font-black truncate">{user.name || user.email.split('@')[0]}</div>
          <div className="flex items-center gap-1.5 text-xs font-mono text-slate-400 mt-0.5">
            <Mail className="w-3.5 h-3.5" /> {user.email}
          </div>
          <span className="inline-block mt-2 px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-white/[0.06] border border-white/10 text-slate-300">
            {user.role}
          </span>
        </div>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 md:ml-auto">
        {items.map((i) => (
          <div key={i.label}>
            <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500">{i.label}</div>
            <div className="text-xs font-semibold text-white mt-0.5">{i.value}</div>
          </div>
        ))}
      </div>
    </div>
  );
};

/* ----------------------------------------------------------------- timeline */
const Timeline: React.FC<{ logs: AdminUserDetail['activity_logs'] }> = ({ logs }) => {
  const [newestFirst, setNewestFirst] = useState(true);
  const ordered = useMemo(() => (newestFirst ? logs : [...logs].reverse()), [logs, newestFirst]);

  return (
    <div className="rounded-2xl bg-white/[0.02] border border-white/[0.08] overflow-hidden h-full flex flex-col">
      <div className="p-4 bg-white/[0.02] border-b border-white/[0.08] flex items-center justify-between">
        <h3 className="text-xs font-mono font-bold uppercase tracking-wider">History Log ({logs.length})</h3>
        <button
          onClick={() => setNewestFirst((v) => !v)}
          className="text-[10px] font-mono uppercase text-slate-400 hover:text-white inline-flex items-center gap-1"
        >
          <ArrowDownUp className="w-3 h-3" /> {newestFirst ? 'Terbaru' : 'Terlama'}
        </button>
      </div>
      {logs.length === 0 ? (
        <div className="p-8 text-center text-xs text-slate-500 font-mono">Belum ada aktivitas tercatat.</div>
      ) : (
        <ol className="p-5 space-y-0 overflow-y-auto max-h-[480px]">
          {ordered.map((l, idx) => (
            <li key={l.id} className="relative pl-9 pb-5 last:pb-0">
              {idx < ordered.length - 1 && <span className="absolute left-[13px] top-7 bottom-0 w-px bg-white/[0.08]" />}
              <span className="absolute left-0 top-0 w-7 h-7 rounded-full bg-white/[0.04] border border-white/[0.12] flex items-center justify-center">
                <ActivityIcon type={l.activity_type} className="w-3.5 h-3.5 text-slate-300" />
              </span>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-xs font-bold text-white">{l.activity_label}</span>
                <span className="text-[10px] font-mono text-slate-500 whitespace-nowrap" title={formatDateTime(l.created_at)}>
                  {formatRelative(l.created_at)}
                </span>
              </div>
              {l.detail && <p className="text-[11px] text-slate-400 mt-0.5 break-words">{l.detail}</p>}
              <div className="text-[10px] font-mono text-slate-600 mt-0.5">{formatDateTime(l.created_at)}</div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
};

/* ----------------------------------------------------------------------- CV */
const CvPanel: React.FC<{ cvs: CvInfo[]; onAuthExpired: () => void }> = ({ cvs, onAuthExpired }) => {
  const [activeId, setActiveId] = useState<number | null>(cvs[0]?.id ?? null);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const active = cvs.find((c) => c.id === activeId) || null;

  useEffect(() => {
    if (!active || !active.file_available) {
      setBlobUrl(null);
      return;
    }
    let url: string | null = null;
    let cancelled = false;
    setLoading(true);
    setError(null);
    adminFetchCvBlob(active.preview_url)
      .then((blob) => {
        if (cancelled) return;
        url = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
        setBlobUrl(url);
      })
      .catch((e: ApiError) => {
        if (cancelled) return;
        if (e.status === 401) onAuthExpired();
        else setError(e.message || 'Gagal memuat file CV');
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [active, onAuthExpired]);

  return (
    <div className="rounded-2xl bg-white/[0.02] border border-white/[0.08] overflow-hidden h-full flex flex-col">
      <div className="p-4 bg-white/[0.02] border-b border-white/[0.08] flex items-center justify-between gap-3">
        <h3 className="text-xs font-mono font-bold uppercase tracking-wider">Pratinjau CV</h3>
        {active && blobUrl && (
          <a
            href={blobUrl}
            download={active.filename}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-[11px] font-bold uppercase tracking-wider text-black bg-white hover:bg-slate-200 rounded-lg transition-colors"
          >
            <Download className="w-3.5 h-3.5" /> Unduh CV
          </a>
        )}
      </div>

      {cvs.length === 0 ? (
        <div className="flex-1 p-10 text-center text-xs text-slate-500 font-mono flex flex-col items-center justify-center gap-2">
          <FileText className="w-8 h-8 text-slate-700" />
          User belum mengunggah CV.
        </div>
      ) : (
        <>
          {cvs.length > 1 && (
            <div className="px-4 pt-3 flex gap-2 overflow-x-auto">
              {cvs.map((c, i) => (
                <button
                  key={c.id}
                  onClick={() => setActiveId(c.id)}
                  className={`shrink-0 px-3 py-1.5 rounded-lg text-[10px] font-mono uppercase border transition-colors ${
                    c.id === activeId
                      ? 'border-white text-white bg-white/[0.06]'
                      : 'border-white/[0.08] text-slate-400 hover:text-white'
                  }`}
                >
                  {i === 0 ? 'Terbaru' : `Versi ${cvs.length - i}`} · {formatDateTime(c.uploaded_at).split(',')[0]}
                </button>
              ))}
            </div>
          )}
          {active && (
            <div className="px-4 pt-3 text-[11px] text-slate-400 flex flex-wrap gap-x-4 gap-y-1 font-mono">
              <span className="text-white font-semibold">{active.filename}</span>
              <span>{formatBytes(active.file_size)}</span>
              <span>Diunggah {formatDateTime(active.uploaded_at)}</span>
            </div>
          )}
          <div className="p-4 flex-1">
            <div className="h-[460px] rounded-xl border border-white/[0.08] bg-[#0b0e15] overflow-hidden flex items-center justify-center">
              {!active?.file_available ? (
                <span className="text-xs font-mono text-slate-500">File CV tidak tersedia di server.</span>
              ) : loading ? (
                <span className="text-xs font-mono text-slate-400 flex items-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin" /> Memuat dokumen…
                </span>
              ) : error ? (
                <span className="text-xs font-mono text-rose-300">{error}</span>
              ) : blobUrl ? (
                <iframe src={blobUrl} title={`CV ${active.filename}`} className="w-full h-full bg-white" />
              ) : null}
            </div>
          </div>
        </>
      )}
    </div>
  );
};

/* --------------------------------------------------------------- assessment */
const AssessmentView: React.FC<{ detail: AdminUserDetail }> = ({ detail }) => {
  const a = detail.latest_assessment;
  const r = a?.report || {};
  const perAnswer: any[] = r.per_answer || r.per_question || [];
  const delivery = r.delivery?.overall;

  return (
    <div className="rounded-2xl bg-white/[0.02] border border-white/[0.08] overflow-hidden">
      <div className="p-4 bg-white/[0.02] border-b border-white/[0.08] flex items-center justify-between">
        <h3 className="text-xs font-mono font-bold uppercase tracking-wider">Hasil Penilaian Terbaru</h3>
        <span className="text-[10px] font-mono uppercase text-slate-500 inline-flex items-center gap-1">
          <Lock className="w-3 h-3" /> Read-only
        </span>
      </div>

      {!a ? (
        <div className="p-10 text-center text-xs text-slate-500 font-mono">
          User belum memiliki hasil penilaian yang selesai.
          {detail.assessments.length > 0 && ' Ada sesi yang masih dalam proses.'}
        </div>
      ) : (
        <div className="p-6 space-y-6">
          {/* Summary */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="rounded-xl border border-white/[0.08] p-5">
              <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400">Skor Keseluruhan</div>
              <div className={`text-5xl font-black font-mono mt-1 ${scoreColor(a.overall_score)}`}>
                {a.overall_score != null ? Math.round(a.overall_score) : '-'}
                <span className="text-base text-slate-500"> / 100</span>
              </div>
              <div className="mt-3 flex items-center gap-2">
                <AssessmentBadge status={a.status} />
                <span className="text-[10px] font-mono text-slate-500 inline-flex items-center gap-1">
                  <CalendarClock className="w-3 h-3" /> {formatDateTime(a.updated_at)}
                </span>
              </div>
            </div>
            <div className="md:col-span-2 rounded-xl border border-white/[0.08] p-5">
              <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400 mb-1">Skenario</div>
              <div className="text-sm font-bold text-white">{a.scenario || '-'}</div>
              {a.session && (
                <div className="text-[11px] font-mono text-slate-500 mt-1">
                  Persona {a.session.persona} · Bahasa {a.session.language.toUpperCase()} · {a.session.turn_count} giliran percakapan
                </div>
              )}
              <div className="mt-4 space-y-2.5">
                {Object.entries(r.scores || {}).map(([k, v]) => (
                  <ScoreBar key={k} label={SCORE_LABELS[k] || k} value={v as number | null} />
                ))}
              </div>
            </div>
          </div>

          {/* Strengths / weaknesses / recommendations */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <ListCard title="Kekuatan" items={r.strengths} tone="good" />
            <ListCard title="Kelemahan" items={r.weaknesses} tone="bad" />
            <ListCard title="Rekomendasi" items={r.recommendations} tone="neutral" />
          </div>

          {/* Delivery metrics */}
          {delivery && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <Metric label="Kecepatan Bicara" value={delivery.wpm != null ? `${Math.round(delivery.wpm)} WPM` : '-'} />
              <Metric label="Rasio Jeda" value={delivery.pause_pct != null ? `${Math.round(delivery.pause_pct)}%` : '-'} />
              <Metric label="Filler Words" value={delivery.fillers ?? '-'} />
              <Metric
                label="Relevansi Semantik"
                value={r.semantic_relevance_score != null ? `${Math.round(r.semantic_relevance_score)}%` : '-'}
              />
            </div>
          )}

          {/* Per answer */}
          {perAnswer.length > 0 && (
            <div>
              <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400 mb-3">
                Rincian Per Jawaban ({perAnswer.length})
              </div>
              <div className="space-y-2">
                {perAnswer.map((p, i) => (
                  <AnswerItem key={i} index={i} item={p} />
                ))}
              </div>
            </div>
          )}

          {/* Assessment history */}
          {detail.assessments.length > 1 && (
            <div>
              <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400 mb-3">
                Riwayat Sesi Penilaian ({detail.assessments.length})
              </div>
              <div className="rounded-xl border border-white/[0.08] divide-y divide-white/[0.06]">
                {detail.assessments.map((s) => (
                  <div key={s.id} className="px-4 py-3 flex items-center justify-between gap-4 text-xs">
                    <div className="min-w-0">
                      <div className="text-white font-semibold truncate">{s.scenario || '-'}</div>
                      <div className="text-[10px] font-mono text-slate-500">{formatDateTime(s.updated_at)}</div>
                    </div>
                    <div className="flex items-center gap-3 shrink-0">
                      <span className={`font-mono font-bold ${scoreColor(s.overall_score)}`}>
                        {s.overall_score != null ? `${Math.round(s.overall_score)}/100` : '—'}
                      </span>
                      <AssessmentBadge status={s.status} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

const ScoreBar: React.FC<{ label: string; value: number | null }> = ({ label, value }) => (
  <div className="flex items-center gap-3">
    <div className="w-36 text-[11px] text-slate-300 shrink-0">{label}</div>
    <div className="flex-1 h-1.5 rounded-full bg-white/[0.06] overflow-hidden">
      <div className="h-full rounded-full bg-white/70" style={{ width: `${value != null ? Math.min(100, value * 10) : 0}%` }} />
    </div>
    <div className={`w-12 text-right text-[11px] font-mono font-bold ${scoreColor(value, 10)}`}>
      {value != null ? `${value}/10` : 'N/A'}
    </div>
  </div>
);

const ListCard: React.FC<{ title: string; items?: string[]; tone: 'good' | 'bad' | 'neutral' }> = ({ title, items, tone }) => {
  const color = tone === 'good' ? 'text-emerald-400' : tone === 'bad' ? 'text-rose-300' : 'text-sky-300';
  return (
    <div className="rounded-xl border border-white/[0.08] p-5">
      <div className={`text-[11px] font-mono uppercase tracking-wider mb-3 ${color}`}>{title}</div>
      {items && items.length ? (
        <ul className="space-y-2">
          {items.map((t, i) => (
            <li key={i} className="text-xs text-slate-300 leading-relaxed flex gap-2">
              <span className={`${color} shrink-0`}>•</span>
              <span>{t}</span>
            </li>
          ))}
        </ul>
      ) : (
        <div className="text-xs text-slate-500">-</div>
      )}
    </div>
  );
};

const Metric: React.FC<{ label: string; value: React.ReactNode }> = ({ label, value }) => (
  <div className="rounded-xl border border-white/[0.08] p-4">
    <div className="text-[10px] font-mono uppercase tracking-wider text-slate-500">{label}</div>
    <div className="text-lg font-black font-mono text-white mt-0.5">{value}</div>
  </div>
);

const AnswerItem: React.FC<{ index: number; item: any }> = ({ index, item }) => {
  const [open, setOpen] = useState(false);
  const star = item.star || {};
  return (
    <div className="rounded-xl border border-white/[0.08] overflow-hidden">
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full px-4 py-3 flex items-center justify-between gap-3 text-left hover:bg-white/[0.02]"
      >
        <span className="text-xs text-white font-semibold">
          <span className="font-mono text-slate-500 mr-2">Q{index + 1}</span>
          {item.question}
        </span>
        <ChevronDown className={`w-4 h-4 text-slate-500 shrink-0 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="px-4 pb-4 space-y-3 text-xs animate-smooth-in">
          <div>
            <div className="text-[10px] font-mono uppercase text-slate-500 mb-1">Ringkasan Jawaban</div>
            <p className="text-slate-300 leading-relaxed">{item.answer_summary || '-'}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {(['situation', 'task', 'action', 'result'] as const).map((k) => (
              <span
                key={k}
                className={`inline-flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono uppercase border ${
                  star[k]
                    ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                    : 'bg-white/[0.03] text-slate-500 border-white/10'
                }`}
              >
                {star[k] ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                {k}
              </span>
            ))}
            {item.semantic_score != null && (
              <span className="px-2 py-1 rounded text-[10px] font-mono uppercase bg-white/[0.03] text-slate-300 border border-white/10">
                Semantik {Math.round(item.semantic_score)}%
              </span>
            )}
          </div>
          {item.feedback && (
            <div>
              <div className="text-[10px] font-mono uppercase text-slate-500 mb-1">Feedback</div>
              <p className="text-slate-300 leading-relaxed">{item.feedback}</p>
            </div>
          )}
          {item.better_answer && (
            <div className="rounded-lg bg-white/[0.02] border border-white/[0.06] p-3">
              <div className="text-[10px] font-mono uppercase text-slate-500 mb-1">Contoh Jawaban Lebih Baik</div>
              <p className="text-slate-300 leading-relaxed italic">{item.better_answer}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export const _unused = AlertTriangle; // eslint-friendly placeholder (icon reserved for future alerts)
