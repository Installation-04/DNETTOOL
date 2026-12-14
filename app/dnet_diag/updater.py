"""Vérification des mises à jour et téléchargement depuis les releases GitHub (aucune dépendance externe).

Le dépôt est public: l'API des releases se lit sans compte. Le téléchargement est vérifié avec le
fichier SHA256SUMS.txt de la release avant d'être proposé à l'utilisateur."""
from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import APP_NAME, REPO, __version__

API_TIMEOUT = 12
_SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


class UpdateError(Exception):
    """Erreur lisible (réseau, réponse inattendue, somme de contrôle)."""


class UpdateCancelled(Exception):
    pass


# --------------------------------------------------------------------------- versions
def parse_version(text: str) -> Optional[tuple]:
    """Clé de tri SemVer: une release stable est plus récente que ses préversions; 'beta.10' > 'beta.9'."""
    m = _SEMVER.match(text.strip())
    if not m:
        return None
    major, minor, patch, pre = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
    if pre is None:
        return (major, minor, patch, 1, ())
    ids = tuple((0, int(p)) if p.isdigit() else (1, p) for p in pre.split("."))
    return (major, minor, patch, 0, ids)


def is_newer(candidate: str, current: str) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    return a is not None and b is not None and a > b


# ---------------------------------------------------------------------------- releases
@dataclass
class Asset:
    name: str
    url: str
    size: int = 0


@dataclass
class ReleaseInfo:
    tag: str
    version: str
    name: str
    body: str
    url: str
    prerelease: bool
    published: str
    assets: list = field(default_factory=list)

    def installer_asset(self) -> Optional[Asset]:
        """L'installateur (DNET_Tool_Setup_vX.exe)."""
        return next((a for a in self.assets if re.search(r"setup.*\.exe$", a.name.lower())), None)

    def portable_asset(self) -> Optional[Asset]:
        return next((a for a in self.assets if re.search(r"portable.*\.zip$", a.name.lower())), None)

    def exe_asset(self) -> Optional[Asset]:
        """Ce que l'application télécharge: l'installateur, sinon (anciennes releases) l'exécutable seul."""
        return self.installer_asset() or next(
            (a for a in self.assets if a.name.lower().endswith("windows-x64.exe")), None)

    def sums_asset(self) -> Optional[Asset]:
        return next((a for a in self.assets if a.name.lower() == "sha256sums.txt"), None)


@dataclass
class UpdateResult:
    status: str                       # "a_jour" | "nouvelle_version" | "erreur"
    current: str
    release: Optional[ReleaseInfo] = None
    error: str = ""


# ------------------------------------------------------------------------- HTTPS (certificats)
def _ssl_contexts() -> list:
    """Contextes SSL à essayer, dans l'ordre.

    1. truststore: validation par le magasin de certificats de l'OS (Windows: CryptoAPI, qui complète les
       racines manquantes à la demande et connaît les certificats d'entreprise d'un proxy qui inspecte le
       trafic). 2. Magasin par défaut de Python + paquet de certificats certifi. Un échec de validation du
       premier contexte déclenche l'essai du suivant (voir _open)."""
    out = []
    try:
        import truststore                       # noqa: PLC0415 (optionnel)
        out.append(truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    except Exception:                           # absent ou non supporté: on passe au suivant
        pass
    ctx = ssl.create_default_context()
    try:
        import certifi                          # noqa: PLC0415 (optionnel)
        ctx.load_verify_locations(cafile=certifi.where())
    except Exception:
        pass
    out.append(ctx)
    return out


def is_ssl_error(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, ssl.SSLError) or isinstance(exc, ssl.SSLError)


def _open(req, timeout: float, contexts=None):
    """urlopen avec repli de contexte SSL: seul un échec de certificat passe au contexte suivant."""
    contexts = _ssl_contexts() if contexts is None else contexts
    last = None
    for ctx in contexts:
        try:
            return urllib.request.urlopen(req, timeout=timeout, context=ctx)    # proxies système pris en compte
        except (urllib.error.URLError, ssl.SSLError) as e:
            if not is_ssl_error(e):
                raise
            last = e
    raise last


SSL_HELP = ("Le certificat HTTPS de GitHub n'est pas reconnu par ce poste. Cause fréquente: un pare-feu ou un proxy "
            "d'entreprise qui inspecte le trafic (son certificat doit être installé dans Windows), ou un poste "
            "dont les certificats racine ne sont pas à jour (Windows Update). En attendant, télécharge la "
            "version à la main avec le bouton « Voir sur GitHub ».")


def _default_fetch(url: str, timeout: float = API_TIMEOUT) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": f"{APP_NAME.replace(' ', '-')}/{__version__}"})
    with _open(req, timeout) as r:
        return r.read()


def parse_releases(payload: bytes) -> list:
    try:
        data = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise UpdateError("Réponse de GitHub illisible.") from e
    if not isinstance(data, list):
        raise UpdateError("Réponse de GitHub inattendue.")
    out = []
    for r in data:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        tag = str(r.get("tag_name", ""))
        if parse_version(tag) is None:
            continue
        assets = [Asset(str(a.get("name", "")), str(a.get("browser_download_url", "")), int(a.get("size", 0) or 0))
                  for a in r.get("assets", []) if isinstance(a, dict)]
        out.append(ReleaseInfo(tag, tag.lstrip("v"), str(r.get("name") or tag), str(r.get("body") or ""),
                               str(r.get("html_url", "")), bool(r.get("prerelease")),
                               str(r.get("published_at") or ""), assets))
    return out


def latest_release(releases: list, include_prereleases: bool = True) -> Optional[ReleaseInfo]:
    eligible = [r for r in releases if include_prereleases or not r.prerelease]
    return max(eligible, key=lambda r: parse_version(r.version), default=None)


def check_for_update(current: str = __version__, repo: str = REPO, include_prereleases: bool = True,
                     fetch: Callable = _default_fetch) -> UpdateResult:
    """Interroge GitHub. Ne lève jamais: les problèmes de réseau deviennent status='erreur'."""
    try:
        releases = parse_releases(fetch(f"https://api.github.com/repos/{repo}/releases?per_page=20"))
    except UpdateError as e:
        return UpdateResult("erreur", current, error=str(e))
    except urllib.error.HTTPError as e:
        msg = {403: "GitHub limite les requêtes: réessaie dans quelques minutes.",
               404: "Les versions sont introuvables sur GitHub."}.get(e.code, f"GitHub a répondu {e.code}.")
        return UpdateResult("erreur", current, error=msg)
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        if is_ssl_error(e):
            return UpdateResult("erreur", current, error=f"{SSL_HELP}\nDétail technique : {e}")
        return UpdateResult("erreur", current, error="Impossible de joindre GitHub (réseau, proxy ou pare-feu). "
                                                     f"Détail technique : {e}")
    best = latest_release(releases, include_prereleases)
    if best is not None and is_newer(best.version, current):
        return UpdateResult("nouvelle_version", current, best)
    return UpdateResult("a_jour", current, best)


# -------------------------------------------------------------------------- téléchargement
def downloads_dir() -> Path:
    d = Path.home() / "Downloads"
    return d if d.is_dir() else Path.home()


def human_size(n: int) -> str:
    if n >= 1 << 20:
        return f"{n / (1 << 20):.1f} Mo"
    if n >= 1 << 10:
        return f"{n / (1 << 10):.0f} Ko"
    return f"{n} o"


def download_file(url: str, dest: Path, progress: Optional[Callable] = None,
                  cancel: Optional[threading.Event] = None, timeout: float = 30) -> Path:
    """Télécharge vers dest (via un fichier .part renommé à la fin). progress(fait, total) peut être appelé souvent."""
    dest = Path(dest)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME.replace(' ', '-')}/{__version__}"})
    try:
        with _open(req, timeout) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                if cancel is not None and cancel.is_set():
                    raise UpdateCancelled()
                chunk = r.read(64 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if total and done != total:
            raise UpdateError("Téléchargement incomplet.")
        os.replace(part, dest)
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        part.unlink(missing_ok=True)
        raise UpdateError(f"Téléchargement impossible: {SSL_HELP if is_ssl_error(e) else e}") from e
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return dest


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_sums(text: str) -> dict:
    """Lit un SHA256SUMS.txt (format de sha256sum: « hash  ./nom » ou « hash *nom »)."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(?:\./)?(.+?)\s*$", line)
        if m:
            out[m.group(2)] = m.group(1).lower()
    return out


def verify_download(path: Path, asset_name: str, sums_text: str) -> bool:
    expected = parse_sums(sums_text).get(asset_name)
    return expected is not None and sha256_of(path) == expected


def is_installed_copy() -> bool:
    """Vrai si l'application tourne depuis une installation faite par l'installateur (présence du désinstalleur)."""
    if not getattr(sys, "frozen", False):
        return False
    return (Path(sys.executable).parent / "unins000.exe").is_file()


def run_installer(path: Path, silent: bool = True) -> None:
    """Lance l'installateur téléchargé. En mode silencieux: ferme l'application, installe, la relance.
    L'appelant doit quitter aussitôt après."""
    args = [str(path)]
    if silent:
        args += ["/SILENT", "/CLOSEAPPLICATIONS", "/NORESTART", "/SP-"]
    subprocess.Popen(args, close_fds=True)


def fetch_text(url: str, timeout: float = API_TIMEOUT) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME.replace(' ', '-')}/{__version__}"})
        with _open(req, timeout) as r:
            return r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise UpdateError(f"Fichier de contrôle introuvable: {e}") from e
