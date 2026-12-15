import React from 'react';
import {
  ClipboardCheck,
  FilePlus2,
  FileText,
  Globe,
  LogIn,
  LogOut,
  Mic,
  RefreshCw,
  ScanSearch,
  Sparkles,
} from 'lucide-react';
import { AssessmentStatus } from '../../services/authApi.ts';

export function formatDateTime(iso?: string | null): string {
  if (!iso) return '-';
  return new Date(iso).toLocaleString('id-ID', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatRelative(iso?: string | null): string {
  if (!iso) return '-';
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 60) return 'baru saja';
  if (diff < 3600) return `${Math.floor(diff / 60)} menit lalu`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} jam lalu`;
  if (diff < 86400 * 30) return `${Math.floor(diff / 86400)} hari lalu`;
  return formatDateTime(iso);
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function initials(name?: string | null, email?: string): string {
  const src = (name || email || '?').trim();
  const parts = src.split(/[\s._@]+/).filter(Boolean);
  return ((parts[0]?.[0] || '') + (parts[1]?.[0] || '')).toUpperCase() || '?';
}

export const Avatar: React.FC<{ name?: string | null; email?: string; src?: string | null; size?: 'sm' | 'lg' }> = ({
  name,
  email,
  src,
  size = 'sm',
}) => {
  const cls = size === 'lg' ? 'w-16 h-16 text-lg' : 'w-9 h-9 text-[11px]';
  if (src) {
    return (
      <img
        src={src}
        alt={name || email || 'avatar'}
        referrerPolicy="no-referrer"
        className={`${cls} rounded-full border border-white/20 object-cover shrink-0`}
      />
    );
  }
  return (
    <div
      className={`${cls} rounded-full bg-white/[0.08] border border-white/20 flex items-center justify-center font-mono font-bold text-white shrink-0`}
    >
      {initials(name, email)}
    </div>
  );
};

export const CvBadge: React.FC<{ status: 'uploaded' | 'missing' }> = ({ status }) =>
  status === 'uploaded' ? (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-[10px] font-mono uppercase bg-emerald-500/10 text-emerald-300 border border-emerald-500/20 whitespace-nowrap">
      <FileText className="w-3 h-3" /> Sudah Upload
    </span>
  ) : (
    <span className="inline-flex items-center px-2.5 py-1 rounded text-[10px] font-mono uppercase bg-white/[0.05] text-slate-400 border border-white/10 whitespace-nowrap">
      Belum Upload
    </span>
  );

export const AssessmentBadge: React.FC<{ status: AssessmentStatus | string }> = ({ status }) => {
  if (status === 'completed')
    return (
      <span className="px-2.5 py-1 rounded text-[10px] font-mono uppercase bg-emerald-500/10 text-emerald-300 border border-emerald-500/20 whitespace-nowrap">
        Selesai
      </span>
    );
  if (status === 'in_progress')
    return (
      <span className="px-2.5 py-1 rounded text-[10px] font-mono uppercase bg-amber-500/10 text-amber-300 border border-amber-500/20 whitespace-nowrap">
        Dalam Proses
      </span>
    );
  return (
    <span className="px-2.5 py-1 rounded text-[10px] font-mono uppercase bg-white/[0.05] text-slate-400 border border-white/10 whitespace-nowrap">
      Belum Ada
    </span>
  );
};

export function scoreColor(score?: number | null, max = 100): string {
  if (score == null) return 'text-slate-400';
  const pct = (score / max) * 100;
  if (pct >= 75) return 'text-emerald-400';
  if (pct >= 50) return 'text-amber-300';
  return 'text-rose-300';
}

const ACTIVITY_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  login: LogIn,
  logout: LogOut,
  app_visit: Globe,
  upload_cv: FilePlus2,
  update_cv: FileText,
  create_session: Sparkles,
  run_analysis: ScanSearch,
  start_interview: Mic,
  run_assessment: ClipboardCheck,
  update_assessment: RefreshCw,
};

export const ActivityIcon: React.FC<{ type: string; className?: string }> = ({ type, className }) => {
  const Icon = ACTIVITY_ICONS[type] || Globe;
  return <Icon className={className} />;
};

export const SCORE_LABELS: Record<string, string> = {
  relevansi: 'Relevansi',
  struktur_star: 'Struktur STAR',
  kejelasan: 'Kejelasan',
  kedalaman: 'Kedalaman',
  ketepatan_teknis: 'Ketepatan Teknis',
};
