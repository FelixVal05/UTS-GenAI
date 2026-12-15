import React, { useCallback, useEffect, useState } from 'react';
import { Loader2, LogOut, ShieldAlert, ShieldCheck } from 'lucide-react';
import {
  AuthUser,
  clearSession,
  fetchMe,
  getStoredUser,
  getToken,
  installAuthFetchInterceptor,
  logout,
} from '../../services/authApi.ts';
import { LoginPage } from './LoginPage.tsx';
import { AdminDashboard } from '../admin/AdminDashboard.tsx';

// Pasang interceptor lebih awal agar request ke backend otomatis membawa Bearer token
installAuthFetchInterceptor();

interface AuthGateProps {
  children: React.ReactNode;
}

function currentPath(): string {
  return typeof window === 'undefined' ? '/' : window.location.pathname || '/';
}

function navigate(path: string) {
  if (typeof window !== 'undefined' && window.location.pathname !== path) {
    window.history.pushState(null, '', path);
  }
}

export const AuthGate: React.FC<AuthGateProps> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser());
  const [path, setPath] = useState<string>(() => currentPath());
  const [checking, setChecking] = useState<boolean>(() => Boolean(getToken()));
  const [authNotice, setAuthNotice] = useState<string | null>(null);

  useEffect(() => {
    const onPop = () => setPath(currentPath());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setUser(null);
      setChecking(false);
      return;
    }
    let cancelled = false;
    fetchMe()
      .then((u) => {
        if (cancelled) return;
        setUser(u);
        if (currentPath() === '/login') {
          const dest = u.role === 'admin' ? '/admin' : '/';
          navigate(dest);
          setPath(dest);
        }
      })
      .catch(() => {
        if (cancelled) return;
        clearSession();
        setUser(null);
        setAuthNotice('Sesi login Anda telah berakhir. Silakan masuk kembali.');
      })
      .finally(() => {
        if (!cancelled) setChecking(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleLoggedIn = useCallback((u: AuthUser, redirectTo: string) => {
    setAuthNotice(null);
    setUser(u);
    const dest = redirectTo || (u.role === 'admin' ? '/admin' : '/');
    navigate(dest);
    setPath(dest);
  }, []);

  const handleLogout = useCallback(async () => {
    await logout();
    setUser(null);
    navigate('/login');
    setPath('/login');
  }, []);

  const handleAuthExpired = useCallback(() => {
    clearSession();
    setUser(null);
    setAuthNotice('Sesi login Anda telah berakhir. Silakan masuk kembali.');
    navigate('/login');
    setPath('/login');
  }, []);

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#07090e] text-white">
        <div className="flex items-center gap-3 text-xs font-mono uppercase tracking-widest text-slate-400">
          <Loader2 className="w-4 h-4 animate-spin" />
          <span>Memverifikasi sesi…</span>
        </div>
      </div>
    );
  }

  // Belum login -> tampilkan Halaman Login
  if (!user || path === '/login') {
    return <LoginPage onLoggedIn={handleLoggedIn} initialError={authNotice} />;
  }

  // Route /admin -> Role Guard frontend (validasi utama tetap di backend)
  if (path.startsWith('/admin')) {
    if (user.role !== 'admin') {
      return (
        <div className="min-h-screen flex flex-col items-center justify-center bg-[#07090e] text-white px-6">
          <div className="max-w-md w-full rounded-2xl bg-white/[0.02] border border-white/[0.08] p-8 text-center">
            <ShieldAlert className="w-10 h-10 text-rose-300 mx-auto" />
            <h1 className="text-xl font-black uppercase tracking-tight mt-4">Akses Ditolak (403)</h1>
            <p className="text-xs text-slate-400 mt-2 leading-relaxed">
              Halaman Dashboard Admin hanya dapat diakses oleh akun dengan role <strong className="text-white">admin</strong>.
            </p>
            <div className="mt-6 flex items-center justify-center gap-3">
              <button
                onClick={() => {
                  navigate('/');
                  setPath('/');
                }}
                className="px-5 py-2.5 text-xs font-bold uppercase tracking-wider text-slate-950 bg-white rounded-full hover:bg-slate-200 transition-colors"
              >
                Ke Dashboard User
              </button>
              <button
                onClick={handleLogout}
                className="px-4 py-2.5 text-xs font-mono uppercase tracking-wider text-slate-300 border border-white/[0.12] rounded-full hover:text-white"
              >
                Keluar
              </button>
            </div>
          </div>
        </div>
      );
    }

    return (
      <AdminDashboard
        currentUser={user}
        onLogout={handleLogout}
        onOpenUserApp={() => {
          navigate('/');
          setPath('/');
        }}
        onAuthExpired={handleAuthExpired}
      />
    );
  }

  // Halaman Dashboard User lama (tidak dimodifikasi) + floating pill akun di pojok kanan bawah
  return (
    <>
      {children}
      <div className="fixed bottom-4 right-4 z-40 flex items-center gap-2 rounded-full bg-[#0b0e15]/90 backdrop-blur-md border border-white/[0.12] pl-3 pr-2 py-1.5 shadow-2xl">
        <span className="text-[11px] font-mono text-slate-300 max-w-[180px] truncate" title={user.email}>
          {user.email}
        </span>
        {user.role === 'admin' && (
          <button
            onClick={() => {
              navigate('/admin');
              setPath('/admin');
            }}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-mono uppercase bg-white/[0.08] text-white hover:bg-white/[0.16] transition-colors"
            title="Buka Dashboard Admin"
          >
            <ShieldCheck className="w-3 h-3" /> Admin
          </button>
        )}
        <button
          onClick={handleLogout}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-mono uppercase bg-white text-slate-950 font-bold hover:bg-slate-200 transition-colors"
          title="Keluar"
        >
          <LogOut className="w-3 h-3" /> Keluar
        </button>
      </div>
    </>
  );
};
