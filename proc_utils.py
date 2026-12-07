# Wspólne ustawienia uruchamiania procesów (ffmpeg, ffprobe, ffplay).

import os
import subprocess


def no_window_kwargs() -> dict:
    """
    Na Windows ukrywa okno konsoli procesu potomnego.
    Bez tego aplikacja zbudowana jako .exe (bez konsoli) przy każdym
    wywołaniu ffmpeg/ffprobe pokazuje na chwilę czarne okno.
    """
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def run_capture(cmd: list, timeout: float = 30) -> str:
    """Uruchamia polecenie i zwraca połączone stdout+stderr jako tekst."""
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
            **no_window_kwargs()
        )
        return (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return f"__ERROR__ {e}"


def format_command(cmd: list) -> str:
    """Zamienia listę argumentów na tekst polecenia do wyświetlenia/skopiowania."""
    out = []
    for a in cmd:
        a = str(a)
        if a == "" or any(c in a for c in ' \t"&|<>^()%!;,\''):
            out.append('"' + a.replace('"', '\\"') + '"')
        else:
            out.append(a)
    return " ".join(out)
