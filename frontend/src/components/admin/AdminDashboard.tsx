import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ClipboardCheck,
  Eye,
  FileText,
  Gauge,
  Loader2,
  LogOut,
  RefreshCw,
  Search,
  ShieldCheck,
  Users,
} from 'lucide-react';
import {
  AdminUserRow,
  AdminUsersResponse,
  ApiError,
  AssessmentStatus,
  AuthUser,
  adminListUsers,
} from '../../services/authApi.ts';
import {
  ActivityIcon,
  AssessmentBadge,
  Avatar,
  CvBadge,
  formatDateTime,
  formatRelative,
  scoreColor,
} from './adminUi.tsx';
import { UserDetailModal } from './UserDetailModal.tsx';

interface AdminDashboardProps {
  currentUser: AuthUser;
  onLogout: () => void;
  onOpenUserApp: () => void;
  onAuthExpired: () => void;
}

type CvFilter = 'all' | 'uploaded' | 'missing';
type AssessmentFilter = 'all' | AssessmentStatus;

export const AdminDashboard: React.FC<AdminDashboardProps> = ({
  currentUser,
  onLogout,
  onOpenUserApp,
  onAuthExpired,
}) => {
  const [data, setData] = useState<AdminUsersResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [cvFilter, setCvFilter] = useState<CvFilter>('all');
  const [assessmentFilter, setAssessmentFilter] = useState<AssessmentFilter>('all');
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      setData(await adminListUsers());
    } catch (e) {
      const err = e as ApiError;
      if (err.status === 401) return onAuthExpired();
      setError(err.message || 'Gagal memuat data user');
    } finally {
      setIsLoading(false);
    }
  }, [onAuthExpired]);

  useEffect(() => {
    load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data?.users ?? []).filter((u) => {
      if (q && !(u.name || '').toLowerCase().includes(q) && !u.email.toLowerCase().includes(q)) return false;
      if (cvFilter !== 'all' && u.cv.status !== cvFilter) return false;
      if (assessmentFilter !== 'all' && u.assessment.status !== assessmentFilter) return false;
      return true;
    });
  }, [data, query, cvFilter, assessmentFilter]);

  const stats = data?.stats;
  const kpis = [
    {
      label: 'Total User Terdaftar',
      value: stats?.total_users ?? '-',
      hint: 'Akun @petra.ac.id via Google',
      icon: Users,
      color: 'text-white',
    },
    {
      label: 'Sudah Upload CV',
      value: stats?.users_with_cv ?? '-',
      hint: stats ? `${pct(stats.users_with_cv, stats.total_users)} dari total user` : '',
      icon: FileText,
      color: 'text-sky-300',
    },
    {
      label: 'Memiliki Hasil Penilaian',
      value: stats?.users_with_assessment ?? '-',
      hint: stats ? `${pct(stats.users_with_assessment, stats.total_users)} dari total user` : '',
      icon: ClipboardCheck,
      color: 'text-emerald-400',
    },
    {
      label: 'Rata-Rata Skor Terbaru',
      value: stats?.average_score ?? '-',
      hint: 'Skor keseluruhan (0–100)',
      icon: Gauge,
      color: 'text-slate-200',
    },
  ];

  const selectCls =
    'bg-[#0b0e15] border border-white/[0.08] rounded-lg px-3 py-2.5 text-xs font-mono uppercase tracking-wider text-slate-300 focus:outline-none focus:border-white/30';

  return (
    <div className="min-h-screen flex flex-col bg-[#07090e] text-white selection:bg-white selection:text-black">
      {/* Navbar — struktur 3 zona identik dengan Dashboard User */}
      <header className="sticky top-0 z-40 bg-[#07090e]/85 backdrop-blur-md border-b border-white/[0.08]">
        <div className="max-w-7xl mx-auto flex items-center justify-between gap-8 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-full bg-white/[0.08] border border-white/20 flex items-center justify-center font-mono text-xs font-bold">
              SC
            </div>
            <span className="text-sm font-extrabold tracking-widest uppercase whitespace-nowrap">SIMULACRA</span>
            <span className="ml-1 hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono uppercase tracking-wider bg-white/[0.06] border border-white/10 text-slate-300">
              <ShieldCheck className="w-3 h-3" /> Admin
            </span>
          </div>

          <nav className="hidden md:flex items-center gap-8 text-xs font-semibold tracking-wider uppercase text-slate-400">
            <span className="text-white font-bold">Monitoring User</span>
            <button onClick={onOpenUserApp} className="whitespace-nowrap transition-colors hover:text-white">
              Aplikasi User
            </button>
          </nav>

          <div className="flex items-center gap-3 shrink-0">
            <div className="hidden sm:flex items-center gap-2 text-right">
              <div>
                <div className="text-xs font-bold leading-tight">{currentUser.name || currentUser.email}</div>
                <div className="text-[10px] font-mono text-slate-500">{currentUser.email}</div>
              </div>
              <Avatar name={currentUser.name} email={currentUser.email} src={currentUser.avatar_url} />
            </div>
            <button
              onClick={onLogout}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-bold text-slate-950 bg-white rounded-full hover:bg-slate-200 active:scale-95 transition-all uppercase tracking-wider whitespace-nowrap"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Keluar</span>
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1">
        <div className="max-w-7xl mx-auto px-6 py-12 animate-page-transition">
          {/* Page header */}
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-8">
            <div>
              <span className="text-[11px] font-mono uppercase tracking-widest text-slate-400">
                Dashboard Admin · Read-Only
              </span>
              <h1 className="text-3xl sm:text-4xl font-black uppercase tracking-tight mt-1">
                Monitoring User &amp; Penilaian
              </h1>
              <p className="text-xs sm:text-sm text-slate-400 mt-1 font-light">
                Data CV, hasil penilaian, dan history log tercatat otomatis dari aktivitas user. Admin hanya dapat melihat.
              </p>
            </div>
            <button
              onClick={load}
              className="inline-flex items-center gap-2 px-5 py-2.5 text-xs font-mono uppercase tracking-wider text-slate-300 border border-white/[0.12] rounded-lg hover:text-white hover:border-white/30 transition-colors whitespace-nowrap"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
              Muat Ulang
            </button>
          </div>

          {/* KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
            {kpis.map((k) => (
              <div key={k.label} className="rounded-2xl bg-white/[0.02] border border-white/[0.08] p-6">
                <div className="flex items-center justify-between">
                  <div className="text-[11px] font-mono uppercase tracking-wider text-slate-400">{k.label}</div>
                  <k.icon className="w-4 h-4 text-slate-500" />
                </div>
                <div className={`text-4xl font-black font-mono mt-2 ${k.color}`}>
                  {isLoading && !data ? <Loader2 className="w-7 h-7 animate-spin text-slate-500" /> : k.value}
                </div>
                <div className="text-[11px] text-slate-400 font-light mt-1">{k.hint}</div>
              </div>
            ))}
          </div>

          {/* Table card */}
          <div className="rounded-2xl bg-white/[0.02] border border-white/[0.08] overflow-hidden">
            <div className="p-4 bg-white/[0.02] border-b border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-3">
              <h3 className="text-xs font-mono font-bold uppercase tracking-wider">
                Daftar User &amp; History Log ({filtered.length}
                {data && filtered.length !== data.users.length ? ` dari ${data.users.length}` : ''})
              </h3>
              <div className="flex flex-col sm:flex-row gap-2">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Cari username / email…"
                    className="w-full sm:w-64 bg-[#0b0e15] border border-white/[0.08] rounded-lg pl-9 pr-3 py-2.5 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-white/30"
                  />
                </div>
                <select
                  value={cvFilter}
                  onChange={(e) => setCvFilter(e.target.value as CvFilter)}
                  className={selectCls}
                  aria-label="Filter status CV"
                >
                  <option value="all">Semua CV</option>
                  <option value="uploaded">Sudah Upload CV</option>
                  <option value="missing">Belum Upload CV</option>
                </select>
                <select
                  value={assessmentFilter}
                  onChange={(e) => setAssessmentFilter(e.target.value as AssessmentFilter)}
                  className={selectCls}
                  aria-label="Filter status penilaian"
                >
                  <option value="all">Semua Penilaian</option>
                  <option value="completed">Penilaian Selesai</option>
                  <option value="in_progress">Dalam Proses</option>
                  <option value="none">Belum Ada</option>
                </select>
              </div>
            </div>

            {error ? (
              <div className="p-8 text-center text-xs font-mono text-rose-300">{error}</div>
            ) : isLoading && !data ? (
              <div className="p-8 text-center text-xs font-mono text-slate-400 flex items-center justify-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin" />
                Memuat data user dari server…
              </div>
            ) : filtered.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500 font-mono">
                {data?.users.length ? 'Tidak ada user yang cocok dengan pencarian/filter.' : 'Belum ada user terdaftar.'}
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-[10px] font-mono uppercase tracking-wider text-slate-500 border-b border-white/[0.06]">
                      <th className="px-5 py-3 font-semibold">Username / Nama</th>
                      <th className="px-5 py-3 font-semibold">Email</th>
                      <th className="px-5 py-3 font-semibold">Status CV</th>
                      <th className="px-5 py-3 font-semibold">Penilaian Terbaru</th>
                      <th className="px-5 py-3 font-semibold">Aktivitas Terakhir</th>
                      <th className="px-5 py-3 font-semibold text-right">Aksi</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {filtered.map((u) => (
                      <UserRow key={u.id} user={u} onDetail={() => setSelectedUserId(u.id)} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </main>

      <footer className="border-t border-white/[0.08]">
        <div className="max-w-7xl mx-auto px-6 py-6 text-[10px] font-mono uppercase tracking-widest text-slate-600">
          Simulacra Admin · Data bersifat read-only
        </div>
      </footer>

      {selectedUserId !== null && (
        <UserDetailModal
          userId={selectedUserId}
          onClose={() => setSelectedUserId(null)}
          onAuthExpired={onAuthExpired}
        />
      )}
    </div>
  );
};

function pct(n: number, total: number): string {
  return total ? `${Math.round((n / total) * 100)}%` : '0%';
}

const UserRow: React.FC<{ user: AdminUserRow; onDetail: () => void }> = ({ user: u, onDetail }) => {
  const latest = u.assessment.latest_completed;
  return (
    <tr className="hover:bg-white/[0.02] transition-colors">
      <td className="px-5 py-4">
        <div className="flex items-center gap-3">
          <Avatar name={u.name} email={u.email} src={u.avatar_url} />
          <div className="min-w-0">
            <div className="font-bold text-white text-sm truncate max-w-[180px]">{u.name || u.email.split('@')[0]}</div>
            <div className="text-[10px] font-mono text-slate-500 uppercase">
              {u.role === 'admin' ? 'Admin' : 'User'} · gabung {formatDateTime(u.created_at).split(',')[0]}
            </div>
          </div>
        </div>
      </td>
      <td className="px-5 py-4 font-mono text-[11px] text-slate-300">{u.email}</td>
      <td className="px-5 py-4">
        <CvBadge status={u.cv.status} />
        {u.cv.count > 0 && (
          <div className="text-[10px] text-slate-500 font-mono mt-1">
            {u.cv.count}× · {formatRelative(u.cv.last_uploaded_at)}
          </div>
        )}
      </td>
      <td className="px-5 py-4">
        <div className="flex items-center gap-2">
          {latest?.overall_score != null && (
            <span className={`font-mono font-bold text-base ${scoreColor(latest.overall_score)}`}>
              {Math.round(latest.overall_score)}
              <span className="text-[10px] text-slate-500">/100</span>
            </span>
          )}
          <AssessmentBadge status={u.assessment.status} />
        </div>
        {u.assessment.count > 0 && (
          <div className="text-[10px] text-slate-500 font-mono mt-1">{u.assessment.count} sesi</div>
        )}
      </td>
      <td className="px-5 py-4">
        {u.last_activity ? (
          <div className="flex items-start gap-2">
            <ActivityIcon type={u.last_activity.activity_type} className="w-3.5 h-3.5 text-slate-400 mt-0.5 shrink-0" />
            <div>
              <div className="text-white font-semibold">{u.last_activity.activity_label}</div>
              <div className="text-[10px] font-mono text-slate-500" title={formatDateTime(u.last_activity.created_at)}>
                {formatRelative(u.last_activity.created_at)}
              </div>
            </div>
          </div>
        ) : (
          <span className="text-slate-500">-</span>
        )}
      </td>
      <td className="px-5 py-4 text-right">
        <button
          onClick={onDetail}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 text-[11px] font-bold uppercase tracking-wider text-black bg-white hover:bg-slate-200 rounded-lg transition-colors whitespace-nowrap"
        >
          <Eye className="w-3.5 h-3.5" />
          Lihat Detail
        </button>
      </td>
    </tr>
  );
};
