import hashlib
import http.server
import json
import threading
import urllib.error

import pytest

from dnet_diag import updater as up
from dnet_diag.updater import (UpdateCancelled, UpdateError, check_for_update, is_newer, latest_release,
                               parse_releases, parse_sums, parse_version, verify_download)


# ------------------------------------------------------------------ versions SemVer
def test_parse_version_and_ordering():
    assert parse_version("v0.1.0-beta.4") == parse_version("0.1.0-beta.4")
    assert parse_version("1.2") is None and parse_version("abc") is None and parse_version("") is None
    order = ["0.1.0-alpha", "0.1.0-alpha.1", "0.1.0-beta.2", "0.1.0-beta.10", "0.1.0-rc.1", "0.1.0", "0.1.1", "0.2.0-beta.1", "1.0.0"]
    keys = [parse_version(v) for v in order]
    assert keys == sorted(keys)                                   # déjà dans l'ordre croissant
    assert is_newer("0.1.0-beta.10", "0.1.0-beta.9")              # 10 > 9 (numérique, pas texte)
    assert is_newer("0.1.0", "0.1.0-beta.99") and not is_newer("0.1.0-beta.1", "0.1.0")
    assert not is_newer("0.1.0-beta.4", "0.1.0-beta.4") and not is_newer("garbage", "0.1.0")


def release(tag, pre=True, draft=False, assets=None, body="notes"):
    return {"tag_name": tag, "name": f"DNET Tool {tag}", "body": body, "html_url": f"https://x/{tag}",
            "prerelease": pre, "draft": draft, "published_at": "2026-12-03T10:00:00Z",
            "assets": assets if assets is not None else [
                {"name": f"DNET_Tool_Setup_{tag}.exe", "browser_download_url": f"https://x/{tag}.exe", "size": 25_000_000},
                {"name": f"DNET_Tool_Portable_{tag}.zip", "browser_download_url": f"https://x/{tag}.zip", "size": 24_000_000},
                {"name": "SHA256SUMS.txt", "browser_download_url": f"https://x/{tag}.sums", "size": 300},
                {"name": "DNET-Standard-automate.zip", "browser_download_url": "https://x/z", "size": 9000}]}


def fetcher(*releases):
    return lambda url, timeout=0: json.dumps(list(releases)).encode()


def test_parse_releases_skips_drafts_and_bad_tags():
    rels = parse_releases(json.dumps([release("v0.1.0-beta.4"), release("v9.9.9", draft=True),
                                      release("nightly"), "pas un dict"]).encode())
    assert [r.tag for r in rels] == ["v0.1.0-beta.4"]
    r = rels[0]
    assert r.version == "0.1.0-beta.4" and r.exe_asset().name == "DNET_Tool_Setup_v0.1.0-beta.4.exe"
    assert r.installer_asset() is r.exe_asset() and r.portable_asset().name.endswith(".zip")
    assert r.sums_asset().name == "SHA256SUMS.txt" and r.prerelease
    for bad in (b"pas du json", b'{"a": 1}'):
        with pytest.raises(UpdateError):
            parse_releases(bad)


def test_latest_release_respects_prerelease_choice():
    rels = parse_releases(json.dumps([release("v0.1.0-beta.3"), release("v0.1.0-beta.4"), release("v0.0.9", pre=False)]).encode())
    assert latest_release(rels, True).tag == "v0.1.0-beta.4"
    assert latest_release(rels, False).tag == "v0.0.9"
    assert latest_release([], True) is None


def test_check_for_update_statuses():
    f = fetcher(release("v0.1.0-beta.3"), release("v0.1.0-beta.5"))
    r = check_for_update("0.1.0-beta.4", fetch=f)
    assert r.status == "nouvelle_version" and r.release.tag == "v0.1.0-beta.5"
    assert check_for_update("0.1.0-beta.5", fetch=f).status == "a_jour"
    assert check_for_update("0.2.0", fetch=f).status == "a_jour"
    # préversions exclues et aucune version stable: à jour
    assert check_for_update("0.1.0-beta.4", include_prereleases=False, fetch=f).status == "a_jour"
    assert check_for_update("0.1.0-beta.4", fetch=fetcher()).status == "a_jour"


def test_check_for_update_never_raises_on_network_problems():
    def http403(url, timeout=0):
        raise urllib.error.HTTPError(url, 403, "rate limit", {}, None)

    def offline(url, timeout=0):
        raise urllib.error.URLError("pas de réseau")

    def garbage(url, timeout=0):
        return b"<html>"
    r = check_for_update("0.1.0", fetch=http403)
    assert r.status == "erreur" and "limite" in r.error
    r = check_for_update("0.1.0", fetch=offline)
    assert r.status == "erreur" and "Impossible de joindre GitHub" in r.error
    assert check_for_update("0.1.0", fetch=garbage).status == "erreur"
    assert check_for_update("0.1.0", fetch=lambda u, timeout=0: (_ for _ in ()).throw(TimeoutError("lent"))).status == "erreur"


# --------------------------------------------------------- somme de contrôle et téléchargement
def test_parse_sums_and_verify(tmp_path):
    f = tmp_path / "DNET_Tool.exe"
    f.write_bytes(b"contenu de l'exe")
    h = hashlib.sha256(b"contenu de l'exe").hexdigest()
    sums = f"{h}  ./DNET_Tool.exe\n{'a' * 64} *autre.zip\nligne bizarre\n"
    assert parse_sums(sums) == {"DNET_Tool.exe": h, "autre.zip": "a" * 64}
    assert verify_download(f, "DNET_Tool.exe", sums) is True
    assert verify_download(f, "autre.zip", sums) is False          # mauvais fichier / mauvaise somme
    assert verify_download(f, "inconnu.exe", sums) is False
    f.write_bytes(b"modifie")
    assert verify_download(f, "DNET_Tool.exe", sums) is False


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    payload = b"X" * 300_000

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/ok":
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            elif self.path == "/truncated":
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload[:1000])
            elif self.path == "/sums":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(f"{hashlib.sha256(payload).hexdigest()}  ./f.exe\n".encode())
            else:
                self.send_error(404)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", payload
    srv.shutdown()


def test_download_with_progress_verification_and_no_leftover(server, tmp_path):
    base, payload = server
    seen = []
    dest = tmp_path / "f.exe"
    out = up.download_file(base + "/ok", dest, progress=lambda d, t: seen.append((d, t)))
    assert out == dest and dest.read_bytes() == payload and not (tmp_path / "f.exe.part").exists()
    assert seen[-1] == (len(payload), len(payload)) and all(t == len(payload) for _, t in seen)
    assert verify_download(dest, "f.exe", up.fetch_text(base + "/sums")) is True


def test_download_cancel_incomplete_and_404(server, tmp_path):
    base, _ = server
    ev = threading.Event()
    ev.set()
    with pytest.raises(UpdateCancelled):
        up.download_file(base + "/ok", tmp_path / "a.exe", cancel=ev)
    assert list(tmp_path.iterdir()) == []                             # rien ne traîne
    with pytest.raises(UpdateError, match="incomplet|impossible"):
        up.download_file(base + "/truncated", tmp_path / "b.exe")
    with pytest.raises(UpdateError):
        up.download_file(base + "/absent", tmp_path / "c.exe")
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(UpdateError):
        up.fetch_text(base + "/absent")


def test_helpers(tmp_path):
    assert up.human_size(21_000_000) == "20.0 Mo" and up.human_size(2048) == "2 Ko" and up.human_size(12) == "12 o"
    assert up.downloads_dir().is_dir()


def test_old_releases_without_installer_fall_back_to_the_exe():
    old = parse_releases(json.dumps([release("v0.1.0-beta.3", assets=[
        {"name": "DNET_Diag-v0.1.0-beta.3-windows-x64.exe", "browser_download_url": "https://x/e", "size": 1},
        {"name": "SHA256SUMS.txt", "browser_download_url": "https://x/s", "size": 1}])]).encode())[0]
    assert old.installer_asset() is None and old.exe_asset().name.endswith("windows-x64.exe")
    none = parse_releases(json.dumps([release("v0.1.0-beta.3", assets=[])]).encode())[0]
    assert none.exe_asset() is None and none.sums_asset() is None


def test_run_installer_silent_arguments(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(up.subprocess, "Popen", lambda args, **k: calls.append(args))
    up.run_installer(tmp_path / "Setup.exe")
    assert calls[-1][0].endswith("Setup.exe") and "/SILENT" in calls[-1] and "/CLOSEAPPLICATIONS" in calls[-1]
    up.run_installer(tmp_path / "Setup.exe", silent=False)
    assert calls[-1] == [str(tmp_path / "Setup.exe")]


def test_is_installed_copy(monkeypatch, tmp_path):
    assert up.is_installed_copy() is False                              # pas gelé (développement)
    monkeypatch.setattr(up.sys, "frozen", True, raising=False)
    monkeypatch.setattr(up.sys, "executable", str(tmp_path / "DNET_Tool.exe"))
    assert up.is_installed_copy() is False                              # pas de désinstalleur: version portable
    (tmp_path / "unins000.exe").write_bytes(b"x")
    assert up.is_installed_copy() is True


def test_single_instance_is_a_noop_outside_windows(monkeypatch):
    from dnet_diag import single_instance
    monkeypatch.setattr(single_instance.sys, "platform", "linux")
    assert single_instance.acquire() is True


def test_installer_script_is_consistent():
    """Garde-fous sur installer/DNET_Tool.iss (compilé seulement sous Windows, par la CI)."""
    from pathlib import Path
    raw = (Path(__file__).resolve().parents[2] / "installer" / "DNET_Tool.iss").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")                                # UTF-8 avec BOM (accents français)
    txt = raw.decode("utf-8-sig")
    from dnet_diag import single_instance
    assert f"AppMutex={single_instance.MUTEX_NAME}" in txt                # même nom que dans l'application
    assert 'MessagesFile: "compiler:Languages\\French.isl"' in txt
    assert "AppId={{B3E1F5C2-6C3B-4E8F-9A52-7D1D0C9A4F10}" in txt
    assert "Check: ShouldRelaunch" in txt and "NORELAUNCH" in txt and "DNET_Tool_Setup_v{#AppVersion}" in txt   # nom attendu par le module de mise à jour
    assert "app\\assets\\dnet_tool.ico" in txt


def test_print_version_helper():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("print_version", Path(__file__).resolve().parents[2] / "scripts" / "print_version.py")
    pv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pv)
    assert pv.app_version() == __import__("dnet_diag").__version__
    assert pv.numeric("0.1.0-beta.4") == "0.1.0.4" and pv.numeric("1.2.3") == "1.2.3.0" and pv.numeric("0.2.0-beta.12") == "0.2.0.12"
    with pytest.raises(SystemExit):
        pv.numeric("abc")


# ------------------------------------------------------------------ certificats HTTPS (repli de contexte SSL)
def _self_signed_https_server(tmp_path):
    import http.server
    import shutil
    import ssl
    import subprocess
    import threading
    if shutil.which("openssl") is None:
        pytest.skip("openssl indisponible")
    key, crt = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(crt),
                    "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
                   check=True, capture_output=True)

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    sctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    sctx.load_cert_chain(str(crt), str(key))
    srv.socket = sctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, crt


def test_open_falls_back_to_next_context_only_on_certificate_failure(tmp_path):
    import ssl
    import urllib.request
    srv, crt = _self_signed_https_server(tmp_path)
    try:
        url = f"https://127.0.0.1:{srv.server_address[1]}/"
        req = urllib.request.Request(url)
        bad = ssl.create_default_context()                       # ne connaît pas ce certificat
        good = ssl.create_default_context(cafile=str(crt))
        with pytest.raises(urllib.error.URLError) as e:
            up._open(req, 5, contexts=[bad])
        assert up.is_ssl_error(e.value)
        with up._open(req, 5, contexts=[bad, good]) as r:   # repli sur le contexte suivant
            assert r.read() == b"ok"
    finally:
        srv.shutdown()


def test_open_does_not_retry_on_network_error():
    import ssl
    import urllib.request
    calls = []

    class Ctx(ssl.SSLContext):
        pass
    ctx = ssl.create_default_context()
    orig = urllib.request.urlopen

    def fake(req, timeout=None, context=None):
        calls.append(context)
        raise urllib.error.URLError(ConnectionRefusedError("refusé"))
    urllib.request.urlopen = fake
    try:
        with pytest.raises(urllib.error.URLError):
            up._open(urllib.request.Request("https://x.invalid/"), 1, contexts=[ctx, ssl.create_default_context()])
    finally:
        urllib.request.urlopen = orig
    assert len(calls) == 1                                       # pas de second essai: ce n'est pas un problème de certificat


def test_ssl_contexts_verify_certificates():
    import ssl
    ctxs = up._ssl_contexts()
    assert ctxs and all(c.verify_mode == ssl.CERT_REQUIRED and c.check_hostname for c in ctxs)


def test_certificate_error_gives_actionable_message():
    import ssl
    err = urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed: unable to get local issuer certificate"))

    def boom(url, timeout=0):
        raise err
    res = up.check_for_update("0.2.0", fetch=boom)
    assert res.status == "erreur" and "certificat HTTPS" in res.error and "Voir sur GitHub" in res.error
    assert "unable to get local issuer certificate" in res.error
    other = up.check_for_update("0.2.0", fetch=lambda u, timeout=0: (_ for _ in ()).throw(
        urllib.error.URLError(ConnectionRefusedError("refusé"))))
    assert "certificat HTTPS" not in other.error and "pare-feu" in other.error
