"""Layanan Auth: verifikasi token Google, validasi domain, token sesi aplikasi (HS256).

Hanya memakai stdlib + httpx (sudah ada di requirements) — tidak ada dependency baru.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass

import httpx

from ..auth_config import auth_settings

GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
VALID_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


class GoogleAuthError(Exception):
    """Token Google tidak valid (-> 401)."""


class DomainNotAllowedError(Exception):
    """Email valid tapi bukan domain institusi (-> 403)."""


@dataclass
class GoogleIdentity:
    sub: str
    email: str
    name: str | None
    picture: str | None


# ---------------------------------------------------------------- domain check
def is_allowed_email(email: str | None) -> bool:
    if not email or "@" not in email:
        return False
    domain = email.rsplit("@", 1)[1].strip().lower()
    allowed = auth_settings.allowed_email_domain.strip().lower().lstrip("@")
    if domain == allowed:
        return True
    return auth_settings.allow_email_subdomains and domain.endswith("." + allowed)


# ---------------------------------------------------------- google verification
def _check_audience(info: dict) -> None:
    client_id = auth_settings.google_client_id
    if not client_id:
        raise GoogleAuthError("GOOGLE_CLIENT_ID belum dikonfigurasi di server")
    if client_id not in {info.get("aud"), info.get("azp")}:
        raise GoogleAuthError("Token Google bukan untuk aplikasi ini (audience tidak cocok)")


def _is_true(v) -> bool:
    return v is True or str(v).lower() == "true"


def verify_google_token(*, credential: str | None = None, access_token: str | None = None) -> GoogleIdentity:
    """Verifikasi ID token (credential) atau OAuth access token ke server Google."""
    if not credential and not access_token:
        raise GoogleAuthError("Token Google tidak dikirim")
    try:
        with httpx.Client(timeout=10) as client:
            if credential:
                r = client.get(GOOGLE_TOKENINFO_URL, params={"id_token": credential})
                if r.status_code != 200:
                    raise GoogleAuthError("ID token Google tidak valid atau kedaluwarsa")
                info = r.json()
                _check_audience(info)
                if info.get("iss") not in VALID_ISSUERS:
                    raise GoogleAuthError("Issuer token tidak valid")
                if int(info.get("exp", 0)) < time.time():
                    raise GoogleAuthError("ID token Google sudah kedaluwarsa")
                profile = info
            else:
                r = client.get(GOOGLE_TOKENINFO_URL, params={"access_token": access_token})
                if r.status_code != 200:
                    raise GoogleAuthError("Access token Google tidak valid atau kedaluwarsa")
                info = r.json()
                _check_audience(info)
                u = client.get(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
                if u.status_code != 200:
                    raise GoogleAuthError("Gagal mengambil profil Google")
                profile = u.json()
    except httpx.HTTPError as e:
        raise GoogleAuthError(f"Tidak bisa menghubungi server Google: {e}") from e

    email = (profile.get("email") or info.get("email") or "").strip().lower()
    if not email or not _is_true(profile.get("email_verified", info.get("email_verified"))):
        raise GoogleAuthError("Email akun Google belum terverifikasi")
    sub = str(profile.get("sub") or info.get("sub") or "")
    if not sub:
        raise GoogleAuthError("Token Google tidak memuat ID akun")
    return GoogleIdentity(sub=sub, email=email, name=profile.get("name"), picture=profile.get("picture"))


# ----------------------------------------------------------- app session token
def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def create_access_token(user_id: int, role: str) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": str(user_id), "role": role, "iat": now,
               "exp": now + auth_settings.auth_token_ttl_hours * 3600}
    signing_input = f"{_b64e(json.dumps(header, separators=(',', ':')).encode())}." \
                    f"{_b64e(json.dumps(payload, separators=(',', ':')).encode())}"
    sig = hmac.new(auth_settings.auth_secret_key.encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_b64e(sig)}"


def decode_access_token(token: str | None) -> dict | None:
    """Kembalikan payload jika tanda tangan & masa berlaku valid, selain itu None."""
    if not token:
        return None
    try:
        h, p, s = token.split(".")
        expected = hmac.new(auth_settings.auth_secret_key.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64d(s)):
            return None
        payload = json.loads(_b64d(p))
        if int(payload.get("exp", 0)) < time.time():
            return None
        return payload
    except Exception:
        return None


def bearer_from_header(value: str | None) -> str | None:
    if not value:
        return None
    parts = value.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip() or None
    return None
