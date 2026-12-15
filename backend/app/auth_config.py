"""Konfigurasi tambahan untuk fitur Auth (Google OAuth) & Admin.

Dipisahkan dari `config.py` lama supaya modul lama tidak perlu diubah.
Nilai dibaca dari file `.env` yang sama.
"""
import secrets

from pydantic_settings import BaseSettings, SettingsConfigDict


class AuthSettings(BaseSettings):
    # OAuth 2.0 Client ID (tipe "Web application") dari Google Cloud Console
    google_client_id: str = ""
    # Domain email institusi yang diizinkan login
    allowed_email_domain: str = "petra.ac.id"
    # True = subdomain juga diizinkan (mis. @john.petra.ac.id). Default: hanya @petra.ac.id persis
    allow_email_subdomains: bool = False
    # Daftar email (dipisah koma) yang otomatis mendapat role admin saat login
    admin_emails: str = ""
    # Kunci rahasia untuk menandatangani token sesi aplikasi (HS256)
    auth_secret_key: str = ""
    auth_token_ttl_hours: int = 12
    # Folder penyimpanan file CV (PDF) milik user
    cv_storage_dir: str = "./storage/cvs"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}


auth_settings = AuthSettings()

if not auth_settings.auth_secret_key:
    # Fallback aman: kunci acak per-proses (token tidak valid lagi setelah server restart)
    auth_settings.auth_secret_key = secrets.token_urlsafe(48)
    print("[auth] AUTH_SECRET_KEY belum diisi; memakai kunci acak sementara (token hilang saat restart).")
