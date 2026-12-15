from concurrent.futures import ThreadPoolExecutor
import json
import re
import tomllib

import httpx

from ..config import settings

API = "https://api.github.com"
GH_RE = re.compile(
    r"github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))(?:/([A-Za-z0-9._-]+))?",
    re.I,
)
IGNORE = {"features", "about", "pricing", "orgs", "topics", "sponsors",
          "settings", "login", "marketplace", "apps"}
MANIFEST_FILES = {
    "package.json",
    "requirements.txt",
    "pyproject.toml",
    "build.gradle",
    "build.gradle.kts",
    "pubspec.yaml",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
}
MAX_DEPS_PER_REPO = 15
MAX_INSPECT_REPOS = 4
MAX_MANIFESTS_PER_REPO = 4
MAX_MANIFEST_BYTES = 16384


def _headers(accept: str = "application/vnd.github+json") -> dict:
    h = {"Accept": accept, "User-Agent": "Simulacra"}
    if settings.github_token:
        h["Authorization"] = f"Bearer {settings.github_token}"
    return h


def _get(client: httpx.Client, path: str, params=None, accept=None):
    return client.get(
        f"{API}{path}",
        params=params,
        headers=_headers(accept or "application/vnd.github+json"),
    )


def find_github_refs(text: str):
    users, repos = [], []
    for m in GH_RE.finditer(text):
        user, repo = m.group(1), m.group(2)
        if user.lower() in IGNORE:
            continue
        if user not in users:
            users.append(user)
        if repo:
            repo = re.sub(r"\.git$", "", repo).rstrip(".")
            if repo and (user, repo) not in repos:
                repos.append((user, repo))
    return users, repos


def _summarize(client: httpx.Client, full_name: str, data: dict | None = None):
    if data is None:
        r = _get(client, f"/repos/{full_name}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        data = r.json()

    lr = _get(client, f"/repos/{full_name}/languages")
    languages = list(lr.json().keys())[:5] if lr.status_code == 200 else []

    rd = _get(client, f"/repos/{full_name}/readme",
              accept="application/vnd.github.raw+json")
    readme = rd.text[:400] if rd.status_code == 200 else ""

    return {
        "name": data.get("full_name"),
        "description": data.get("description"),
        "languages": languages,
        "main_language": data.get("language"),
        "stars": data.get("stargazers_count"),
        "is_fork": data.get("fork"),
        "last_push": data.get("pushed_at"),
        "readme_excerpt": readme,
        "inspected_files": [],
        "detected_dependencies": [],
        "top_dirs": [],
    }


def _dedup_limit(items: list[str], limit: int) -> list[str]:
    out, seen = [], set()
    for item in items:
        clean = (item or "").strip()
        if not clean:
            continue
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            out.append(clean)
            if len(out) >= limit:
                break
    return out


def _extract_deps_from_manifest(filename: str, content: str) -> list[str]:
    """Ekstrak daftar library/framework utama dari file manifest/konfigurasi."""
    low = filename.lower()
    deps: list[str] = []

    if low == "package.json":
        try:
            data = json.loads(content)
            for section in ("dependencies", "devDependencies"):
                block = data.get(section)
                if isinstance(block, dict):
                    for pkg in block.keys():
                        if not pkg.startswith("@types/"):
                            deps.append(pkg)
        except Exception:
            pass
        return _dedup_limit(deps, MAX_DEPS_PER_REPO)

    if low == "requirements.txt":
        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            pkg = re.split(r"[=<>~!\[;#\s]", line, maxsplit=1)[0].strip()
            if pkg:
                deps.append(pkg)
        return _dedup_limit(deps, MAX_DEPS_PER_REPO)

    if low == "pyproject.toml":
        parsed = False
        try:
            data = tomllib.loads(content)
            parsed = True
            proj_deps = (data.get("project") or {}).get("dependencies") or []
            for spec in proj_deps:
                pkg = re.split(r"[=<>~!\[;#\s]", str(spec), maxsplit=1)[0].strip()
                if pkg:
                    deps.append(pkg)
            poetry_deps = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
            if isinstance(poetry_deps, dict):
                for pkg in poetry_deps.keys():
                    if pkg.lower() != "python":
                        deps.append(pkg)
        except Exception:
            pass
        if not parsed:
            for m in re.finditer(r'["\']([A-Za-z0-9._-]+)(?:\[.*?\])?(?:[=<>~!].*?)?["\']', content):
                deps.append(m.group(1))
        return _dedup_limit(deps, MAX_DEPS_PER_REPO)

    if low in ("build.gradle", "build.gradle.kts"):
        for m in re.finditer(
            r'(?:implementation|api|kapt|ksp|compileOnly|runtimeOnly|testImplementation)\s*\(?\s*["\']([^"\']+)["\']',
            content,
        ):
            coord = m.group(1)
            parts = coord.split(":")
            if len(parts) >= 2 and parts[1]:
                deps.append(parts[1])
        low_content = content.lower()
        for kw in ("kotlin", "compose", "hilt", "spring-boot", "android", "room", "retrofit", "ktor"):
            if kw in low_content:
                deps.append(kw)
        return _dedup_limit(deps, MAX_DEPS_PER_REPO)

    if low == "pubspec.yaml":
        in_deps = False
        deps_indent = 0
        for raw in content.splitlines():
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            if re.match(r"^(?:dependencies|dev_dependencies)\s*:\s*$", stripped):
                in_deps = True
                deps_indent = indent
                continue
            if in_deps:
                if indent <= deps_indent:
                    in_deps = False
                    continue
                m = re.match(r"^([a-zA-Z0-9_]+)\s*:", stripped)
                if m and indent == deps_indent + 2:
                    pkg = m.group(1)
                    if pkg.lower() not in ("flutter", "flutter_test", "sdk"):
                        deps.append(pkg)
        return _dedup_limit(deps, MAX_DEPS_PER_REPO)

    if low == "dockerfile":
        deps.append("docker")
        for m in re.finditer(r"^\s*FROM\s+([^\s:@]+)", content, flags=re.I | re.M):
            img = m.group(1).split("/")[-1].strip()
            if img and img.lower() != "scratch":
                deps.append(img)
        return _dedup_limit(deps, MAX_DEPS_PER_REPO)

    if low in ("docker-compose.yml", "docker-compose.yaml"):
        deps.append("docker-compose")
        for m in re.finditer(r"^\s*image\s*:\s*([^\s:@]+)", content, flags=re.I | re.M):
            img = m.group(1).strip("\"'").split("/")[-1].strip()
            if img:
                deps.append(img)
        return _dedup_limit(deps, MAX_DEPS_PER_REPO)

    return []


def _inspect_repo_files(full_name: str) -> dict:
    """Inspeksi root directory & baca manifest/konfigurasi utama suatu repo secara aman."""
    out = {"inspected_files": [], "detected_dependencies": [], "top_dirs": []}
    try:
        with httpx.Client(timeout=8) as client:
            r = _get(client, f"/repos/{full_name}/contents")
            if r.status_code != 200:
                return out
            entries = r.json()
            if not isinstance(entries, list):
                return out

            top_dirs: list[str] = []
            matched_files: list[tuple[str, str]] = []
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                etype = entry.get("type")
                name = str(entry.get("name") or "")
                path = str(entry.get("path") or name)
                if etype == "dir" and name and not name.startswith("."):
                    if len(top_dirs) < 8:
                        top_dirs.append(name)
                elif etype == "file" and name.lower() in MANIFEST_FILES:
                    if len(matched_files) < MAX_MANIFESTS_PER_REPO:
                        matched_files.append((name, path))

            out["top_dirs"] = top_dirs
            all_deps: list[str] = []
            for name, path in matched_files:
                try:
                    fr = _get(
                        client,
                        f"/repos/{full_name}/contents/{path}",
                        accept="application/vnd.github.raw+json",
                    )
                    if fr.status_code != 200:
                        continue
                    out["inspected_files"].append(name)
                    all_deps.extend(
                        _extract_deps_from_manifest(name, fr.text[:MAX_MANIFEST_BYTES])
                    )
                except Exception:
                    continue

            out["detected_dependencies"] = _dedup_limit(all_deps, MAX_DEPS_PER_REPO)
    except Exception:
        return out
    return out


def check_portfolio(cv_text: str, max_repos: int = 6) -> dict:
    users, repo_refs = find_github_refs(cv_text)
    result = {
        "found": bool(users),
        "users": users,
        "repos": [],
        "errors": [],
        "all_detected_stack": [],
        "deep_inspection_enabled": True,
    }
    if not users:
        return result

    seen = set()
    with httpx.Client(timeout=10) as client:
        # 1) repo yang disebut spesifik di CV
        for owner, name in repo_refs:
            if len(result["repos"]) >= max_repos:
                break
            full = f"{owner}/{name}"
            try:
                s = _summarize(client, full)
                if s is None:
                    result["errors"].append(f"Repo {full} tidak ditemukan / private")
                elif full.lower() not in seen:
                    seen.add(full.lower())
                    result["repos"].append(s)
            except Exception as e:
                result["errors"].append(f"{full}: {e}")

        # 2) repo terbaru (non-fork) dari tiap username
        for u in users:
            if len(result["repos"]) >= max_repos:
                break
            try:
                r = _get(client, f"/users/{u}/repos",
                         params={"sort": "pushed", "per_page": 30, "type": "owner"})
                if r.status_code == 404:
                    result["errors"].append(f"Username GitHub {u} tidak ditemukan")
                    continue
                r.raise_for_status()
                for d in r.json():
                    if len(result["repos"]) >= max_repos:
                        break
                    if d.get("fork") or d["full_name"].lower() in seen:
                        continue
                    seen.add(d["full_name"].lower())
                    s = _summarize(client, d["full_name"], data=d)
                    if s:
                        result["repos"].append(s)
            except Exception as e:
                result["errors"].append(f"{u}: {e}")

    # 3) Deep Code & Dependency Inspector untuk maksimal 4 repo non-fork teratas secara paralel
    targets = [r for r in result["repos"] if not r.get("is_fork") and r.get("name")][:MAX_INSPECT_REPOS]
    if targets:
        with ThreadPoolExecutor(max_workers=len(targets)) as ex:
            inspections = list(ex.map(lambda r: _inspect_repo_files(r["name"]), targets))
        merged_stack: list[str] = []
        for repo, insp in zip(targets, inspections):
            repo["inspected_files"] = insp["inspected_files"]
            repo["detected_dependencies"] = insp["detected_dependencies"]
            repo["top_dirs"] = insp["top_dirs"]
            merged_stack.extend(insp["detected_dependencies"])
        result["all_detected_stack"] = _dedup_limit(merged_stack, 30)

    return result
