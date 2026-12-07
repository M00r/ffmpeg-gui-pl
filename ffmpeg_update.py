# Pobieranie i instalacja najnowszego FFmpeg dla Windows.
#
# Źródło: oficjalnie polecane przez ffmpeg.org kompilacje Gyan Doshi
# (repozytorium GitHub GyanD/codexffmpeg — lustro https://www.gyan.dev/ffmpeg/builds/).
# Pobierana jest wersja „full_build” (wszystkie biblioteki) w archiwum .zip.

import os
import re
import json
import shutil
import tempfile
import zipfile
import urllib.request
from pathlib import Path

from PyQt5.QtCore import QThread, pyqtSignal


RELEASES_API = "https://api.github.com/repos/GyanD/codexffmpeg/releases?per_page=20"
# Zapasowe źródło: kompilacje BtbN (też polecane na ffmpeg.org).
BTBN_API = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/tags/latest"
USER_AGENT = "ffmpeg-gui-pl"


def default_install_dir() -> Path:
    """Domyślny katalog instalacji (bez uprawnień administratora)."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "FFmpeg GUI PL" / "ffmpeg"


def _version_key(tag: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", tag)[:3])


def _get_json(url: str):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def find_latest_release() -> dict:
    """Zwraca {'version', 'url', 'size', 'name', 'source'} najnowszego wydania."""
    try:
        return _find_gyan()
    except Exception as e_gyan:
        try:
            return _find_btbn()
        except Exception:
            raise RuntimeError(f"Nie udało się sprawdzić najnowszej wersji: {e_gyan}")


def _find_btbn() -> dict:
    rel = _get_json(BTBN_API)
    best = None
    for a in rel.get("assets", []):
        m = re.fullmatch(r"ffmpeg-n(\d+\.\d+)-latest-win64-gpl-\1\.zip", a.get("name", ""))
        if m and (best is None or _version_key(m.group(1)) > _version_key(best["version"])):
            best = {"version": m.group(1), "url": a["browser_download_url"],
                    "size": a.get("size", 0), "name": a["name"], "source": "BtbN"}
    if not best:
        raise RuntimeError("Brak pasującego pliku w BtbN.")
    return best


def _find_gyan() -> dict:
    releases = _get_json(RELEASES_API)

    best = None
    for rel in releases:
        tag = rel.get("tag_name", "")
        if rel.get("draft") or rel.get("prerelease"):
            continue
        if not re.fullmatch(r"\d+\.\d+(\.\d+)?", tag):
            continue                      # pomijamy kompilacje „git”
        for a in rel.get("assets", []):
            name = a.get("name", "")
            if name.endswith("full_build.zip") and "shared" not in name:
                cand = {"version": tag, "url": a["browser_download_url"],
                        "size": a.get("size", 0), "name": name, "source": "gyan.dev"}
                if best is None or _version_key(tag) > _version_key(best["version"]):
                    best = cand
    if not best:
        raise RuntimeError("Nie znaleziono wydania FFmpeg do pobrania.")
    return best


class FFmpegDownloadWorker(QThread):
    """Pobiera archiwum, rozpakowuje ffmpeg/ffprobe/ffplay do katalogu docelowego."""
    progress = pyqtSignal(int, str)      # procent, opis
    done = pyqtSignal(dict)              # {'bin_dir', 'ffmpeg', 'ffprobe', 'ffplay', 'version'}
    error = pyqtSignal(str)

    def __init__(self, release: dict, target_dir: str):
        super().__init__()
        self.release = release
        self.target = Path(target_dir)
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        tmp = Path(tempfile.mkdtemp(prefix="ffmpeg_upd_"))
        try:
            zpath = tmp / self.release["name"]
            req = urllib.request.Request(self.release["url"], headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as r, open(zpath, "wb") as f:
                total = int(r.headers.get("Content-Length") or self.release.get("size") or 0)
                got = 0
                while True:
                    if self._stop:
                        raise RuntimeError("Przerwano pobieranie.")
                    chunk = r.read(1024 * 256)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if total:
                        self.progress.emit(int(got * 90 / total),
                                           f"Pobrano {got // 1048576} / {total // 1048576} MB")

            self.progress.emit(92, "Rozpakowywanie…")
            if not zipfile.is_zipfile(zpath):
                raise RuntimeError("Pobrany plik nie jest poprawnym archiwum ZIP.")
            bin_dir = self.target / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            found = {}
            with zipfile.ZipFile(zpath) as z:
                for info in z.infolist():
                    parts = info.filename.replace("\\", "/").split("/")
                    # Bierzemy tylko pliki z katalogu bin/ (bez podkatalogów).
                    if len(parts) >= 2 and parts[-2] == "bin" and parts[-1]:
                        dest = bin_dir / parts[-1]
                        with z.open(info) as src, open(dest, "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        stem = Path(parts[-1]).stem.lower()
                        if stem in ("ffmpeg", "ffprobe", "ffplay"):
                            found[stem] = str(dest)
            if "ffmpeg" not in found:
                raise RuntimeError("W archiwum nie znaleziono ffmpeg.exe.")
            self.progress.emit(100, "Gotowe.")
            self.done.emit({"bin_dir": str(bin_dir), "version": self.release["version"],
                            "ffmpeg": found.get("ffmpeg", ""),
                            "ffprobe": found.get("ffprobe", ""),
                            "ffplay": found.get("ffplay", "")})
        except Exception as e:
            self.error.emit(str(e))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def add_to_user_path(bin_dir: str) -> bool:
    """Dopisuje katalog do zmiennej PATH bieżącego użytkownika (tylko Windows)."""
    if os.name != "nt":
        return False
    import winreg
    import ctypes
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                        winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            cur, typ = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            cur, typ = "", winreg.REG_EXPAND_SZ
        parts = [p for p in cur.split(";") if p]
        if any(os.path.normcase(p.rstrip("\\/")) == os.path.normcase(bin_dir.rstrip("\\/"))
               for p in parts):
            return True
        parts.insert(0, bin_dir)
        winreg.SetValueEx(key, "Path", 0, typ, ";".join(parts))
    # Powiadom system o zmianie zmiennych środowiskowych.
    HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x1A, 0x2
    ctypes.windll.user32.SendMessageTimeoutW(
        HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment", SMTO_ABORTIFHUNG, 5000, None)
    return True
