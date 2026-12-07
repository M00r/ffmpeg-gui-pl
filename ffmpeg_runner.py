# Uruchamianie ffmpeg w osobnym wątku z raportowaniem postępu.

import subprocess
import re
from PyQt5.QtCore import QThread, pyqtSignal

from proc_utils import no_window_kwargs, format_command


# Wzorce do parsowania postępu i czasu trwania pliku.
TIME_RE = re.compile(r"time=(-?\d+):(\d+):(\d+(?:\.\d+)?)")
DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)")


def _hms_to_seconds(h, m, s):
    """Zamienia godziny:minuty:sekundy na sekundy."""
    return int(h) * 3600 + int(m) * 60 + float(s)


def get_duration(ffprobe: str, input_file: str) -> float:
    """Zwraca czas trwania pliku w sekundach (0 jeśli nieznany)."""
    if not ffprobe:
        return 0.0
    try:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", input_file],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=30, **no_window_kwargs()
        )
        return float(r.stdout.strip()) if r.stdout.strip() else 0.0
    except Exception:
        return 0.0


def probe_video_info(ffprobe_path: str, input_file: str) -> str:
    """Zwraca pełne informacje o pliku (ffprobe -show_format -show_streams)."""
    if not ffprobe_path:
        return "ffprobe niedostępny."
    try:
        r = subprocess.run(
            [ffprobe_path, "-v", "error", "-show_format", "-show_streams", input_file],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=60, **no_window_kwargs()
        )
        return r.stdout or r.stderr
    except Exception as e:
        return f"Błąd ffprobe: {e}"


def _parse_time(t: str) -> float:
    """Zamienia '90', '1:30', '00:01:30.5' na sekundy."""
    try:
        parts = [float(x) for x in t.split(":")]
    except ValueError:
        return 0.0
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


def effective_duration(cmd: list, input_duration: float) -> float:
    """
    Czas, jaki faktycznie zostanie przetworzony — uwzględnia -t, -to i -ss,
    żeby pasek postępu nie kończył się np. na 10%, gdy wycinamy fragment.
    """
    dur = input_duration
    try:
        i_idx = cmd.index("-i")
    except ValueError:
        i_idx = len(cmd)
    ss = to = t = None
    for k, a in enumerate(cmd[:-1]):
        if a == "-ss":
            ss = _parse_time(cmd[k + 1])
        elif a == "-to":
            to = _parse_time(cmd[k + 1])
        elif a == "-t":
            t = _parse_time(cmd[k + 1])
    if t:
        return min(t, dur) if dur else t
    if to:
        start = ss or 0.0
        # -ss przed -i przesuwa znaczniki czasu na 0, -to liczone jest wtedy od początku pliku.
        return max(0.0, to - start)
    if ss and dur and "-ss" in cmd[:i_idx]:
        return max(0.0, dur - ss)
    return dur


def build_frame_type_filter(frame_type: str) -> str:
    """Buduje filtr select dla klatek I/P/B."""
    return f"select='eq(pict_type,{frame_type.upper()})'"


def build_interval_filter(mode: str, value: int) -> str:
    """Buduje filtr interwału — 'frames' lub 'seconds'."""
    if mode == "frames":
        return f"select='not(mod(n\\,{value}))'"
    return f"fps=1/{value}"


class FFmpegWorker(QThread):
    """Wątek uruchamiający pojedyncze polecenie ffmpeg."""
    progress = pyqtSignal(str)          # surowa linia logu
    percent = pyqtSignal(float)         # postęp 0..100 lub -1
    finished_ok = pyqtSignal(int)       # kod wyjścia
    error = pyqtSignal(str)             # komunikat błędu

    def __init__(self, command: list, total_duration: float = 0.0):
        super().__init__()
        self.command = command
        self.total_duration = total_duration
        self._stop = False
        self._proc = None

    def run(self):
        try:
            self.progress.emit("$ " + format_command(self.command))
            p = subprocess.Popen(
                self.command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.PIPE, universal_newlines=True, encoding="utf-8",
                errors="replace", bufsize=1, **no_window_kwargs()
            )
            self._proc = p
            # Tryb tekstowy traktuje też '\r' jako koniec linii, więc postęp
            # ffmpeg (wypisywany z '\r') przychodzi na bieżąco.
            for line in p.stdout:
                if not line.strip():
                    continue
                self.progress.emit(line.rstrip())
                if self.total_duration > 0:
                    m = TIME_RE.search(line)
                    if m:
                        cur = _hms_to_seconds(*m.groups())
                        pct = min(100.0, cur / self.total_duration * 100.0)
                        self.percent.emit(pct)
            p.wait()
            self.finished_ok.emit(p.returncode)
        except FileNotFoundError:
            self.error.emit("Nie znaleziono ffmpeg.")
        except Exception as e:
            self.error.emit(f"Błąd: {e}")

    def stop(self):
        """
        Zatrzymuje ffmpeg łagodnie (klawisz 'q'), dzięki czemu plik wyjściowy
        zostaje poprawnie zamknięty. Gdy to nie zadziała w 5 s — kończy proces.
        """
        self._stop = True
        p = self._proc
        if p is None or p.poll() is not None:
            return
        try:
            p.stdin.write("q")
            p.stdin.flush()
        except Exception:
            pass
        import threading

        def _kill_later():
            try:
                p.wait(timeout=5)
            except Exception:
                p.kill()
        threading.Thread(target=_kill_later, daemon=True).start()