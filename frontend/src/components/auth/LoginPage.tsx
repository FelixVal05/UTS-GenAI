import React, { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Loader2, ShieldCheck, X } from 'lucide-react';
import { ApiError, AuthConfig, AuthUser, getAuthConfig, loginWithGoogle } from '../../services/authApi.ts';

declare global {
  interface Window {
    google?: any;
  }
}

const GIS_SRC = 'https://accounts.google.com/gsi/client';

function loadGoogleScript(): Promise<void> {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.oauth2) return resolve();
    const existing = document.querySelector<HTMLScriptElement>(`script[src="${GIS_SRC}"]`);
    const script = existing ?? document.createElement('script');
    script.addEventListener('load', () => resolve());
    script.addEventListener('error', () => reject(new Error('Gagal memuat Google Sign-In')));
    if (!existing) {
      script.src = GIS_SRC;
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
  });
}

const GoogleIcon: React.FC<{ className?: string }> = ({ className }) => (
  <svg viewBox="0 0 48 48" className={className} aria-hidden="true">
    <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
    <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
    <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
    <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
  </svg>
);

interface LoginPageProps {
  onLoggedIn: (user: AuthUser, redirectTo: string) => void;
  initialError?: string | null;
}

export const LoginPage: React.FC<LoginPageProps> = ({ onLoggedIn, initialError }) => {
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [domainError, setDomainError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(initialError ?? null);
  const tokenClientRef = useRef<any>(null);

  const domain = config?.allowed_domain || 'petra.ac.id';

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const cfg = await getAuthConfig();
        if (cancelled) return;
        setConfig(cfg);
        if (!cfg.google_client_id) {
          setError('Google Sign-In belum dikonfigurasi di server (GOOGLE_CLIENT_ID kosong).');
          return;
        }
        await loadGoogleScript();
        if (cancelled) return;
        tokenClientRef.current = window.google.accounts.oauth2.initTokenClient({
          client_id: cfg.google_client_id,
          scope: 'openid email profile',
          hd: cfg.allowed_domain, // petunjuk ke Google; validasi sesungguhnya tetap di server
          prompt: 'select_account',
          callback: async (resp: any) => {
            if (resp?.error || !resp?.access_token) {
              setIsLoading(false);
              setError('Login Google dibatalkan atau gagal. Silakan coba lagi.');
              return;
            }
            try {
              const result = await loginWithGoogle({ access_token: resp.access_token });
              onLoggedIn(result.user, result.redirect_to);
            } catch (e) {
              const err = e as ApiError;
              if (err.status === 403) {
                setDomainError(err.message);
              } else {
                setError(err.message || 'Login gagal. Silakan coba lagi.');
              }
            } finally {
              setIsLoading(false);
            }
          },
          error_callback: () => {
            setIsLoading(false);
          },
        });
      } catch (e: any) {
        if (!cancelled) setError(e?.message || 'Tidak dapat menghubungi server autentikasi.');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [onLoggedIn]);

  const handleSignIn = () => {
    setError(null);
    setDomainError(null);
    if (!tokenClientRef.current) {
      setError('Google Sign-In belum siap. Muat ulang halaman lalu coba lagi.');
      return;
    }
    setIsLoading(true);
    tokenClientRef.current.requestAccessToken();
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#07090e] text-white selection:bg-white selection:text-black">
      {/* Header ringkas — gaya identik dengan Navbar Dashboard User */}
      <header className="border-b border-white/[0.08]">
        <div className="max-w-7xl mx-auto flex items-center gap-2.5 px-6 py-4">
          <div className="w-8 h-8 rounded-full bg-white/[0.08] border border-white/20 flex items-center justify-center text-white font-mono text-xs font-bold">
            SC
          </div>
          <span className="text-sm font-extrabold tracking-widest text-white uppercase">SIMULACRA</span>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-md animate-page-transition">
          {domainError && (
            <div
              role="alert"
              className="mb-5 flex items-start gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-left animate-smooth-in"
            >
              <AlertTriangle className="w-5 h-5 text-rose-300 shrink-0 mt-0.5" />
              <div className="flex-1">
                <div className="text-xs font-mono font-bold uppercase tracking-wider text-rose-200">
                  Domain email tidak diizinkan
                </div>
                <p className="text-xs text-rose-100/90 mt-1 leading-relaxed">{domainError}</p>
                <p className="text-[11px] text-rose-200/70 mt-1.5">
                  Silakan masuk kembali menggunakan akun <strong>@{domain}</strong>.
                </p>
              </div>
              <button
                onClick={() => setDomainError(null)}
                className="text-rose-200/70 hover:text-white"
                aria-label="Tutup peringatan"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          {error && !domainError && (
            <div
              role="alert"
              className="mb-5 flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 animate-smooth-in"
            >
              <AlertTriangle className="w-5 h-5 text-amber-300 shrink-0 mt-0.5" />
              <p className="flex-1 text-xs text-amber-100/90 leading-relaxed">{error}</p>
              <button onClick={() => setError(null)} className="text-amber-200/70 hover:text-white" aria-label="Tutup">
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          <div className="rounded-2xl bg-white/[0.02] border border-white/[0.08] p-8 sm:p-10 text-center shadow-2xl">
            <div className="mx-auto w-14 h-14 rounded-full bg-white/[0.08] border border-white/20 flex items-center justify-center font-mono text-base font-bold">
              SC
            </div>
            <span className="block mt-6 text-[11px] font-mono uppercase tracking-widest text-slate-400">
              Masuk ke Platform
            </span>
            <h1 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-white mt-1">
              Simulacra
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-2 font-light leading-relaxed">
              Simulator wawancara real-time berbasis suara. Masuk untuk melanjutkan latihan dan melihat rapor evaluasi Anda.
            </p>

            <button
              onClick={handleSignIn}
              disabled={isLoading}
              className="mt-8 w-full inline-flex items-center justify-center gap-3 px-6 py-3.5 text-sm font-bold text-slate-950 bg-white rounded-full hover:bg-slate-200 active:scale-[0.98] transition-all shadow-xl disabled:opacity-70 disabled:cursor-wait"
            >
              {isLoading ? (
                <Loader2 className="w-5 h-5 animate-spin text-slate-900" />
              ) : (
                <GoogleIcon className="w-5 h-5" />
              )}
              <span>{isLoading ? 'Memverifikasi akun…' : 'Sign in with Google'}</span>
            </button>

            <div className="mt-6 flex items-start gap-2.5 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3.5 text-left">
              <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <p className="text-[11px] text-slate-400 leading-relaxed">
                Akses sistem dibatasi khusus untuk akun email institusi{' '}
                <strong className="text-white font-mono">@{domain}</strong>. Akun lain (mis. @gmail.com) akan ditolak.
              </p>
            </div>
          </div>

          <p className="mt-6 text-center text-[10px] font-mono uppercase tracking-widest text-slate-600">
            © {new Date().getFullYear()} Simulacra · Universitas Kristen Petra
          </p>
        </div>
      </main>
    </div>
  );
};
