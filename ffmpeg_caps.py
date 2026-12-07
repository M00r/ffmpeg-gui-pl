# Odczyt możliwości zainstalowanego FFmpeg.
#
# Zamiast ręcznie wpisanej (i szybko starzejącej się) listy kodeków, filtrów
# i opcji, program pyta zainstalowany ffmpeg, co potrafi:
#   ffmpeg -encoders / -decoders / -filters / -muxers / -pix_fmts / -hwaccels
#   ffmpeg -h long                 → opcje ogólne
#   ffmpeg -h encoder=NAZWA        → opcje kodera
#   ffmpeg -h filter=NAZWA         → opcje filtra
#   ffmpeg -h muxer=NAZWA          → opcje kontenera
# Dzięki temu po aktualizacji FFmpeg nakładka sama pokazuje nowe funkcje.

import re
from dataclasses import dataclass, field

from proc_utils import run_capture


# ---------------------------------------------------------------------------
# Struktury danych
# ---------------------------------------------------------------------------

@dataclass
class OptConst:
    """Stała (dozwolona wartość) opcji typu wyliczeniowego/flag."""
    name: str
    value: str = ""
    help: str = ""


@dataclass
class OptSpec:
    """Opis jednej opcji AVOption (kodera, filtra, kontenera)."""
    name: str
    type: str = ""            # int, float, string, boolean, flags, ...
    flags: str = ""
    help: str = ""
    default: str = ""
    min: str = ""
    max: str = ""
    consts: list = field(default_factory=list)
    section: str = ""         # nazwa grupy (np. "libx264 AVOptions")
    deprecated: bool = False


@dataclass
class GlobalOpt:
    """Opcja z 'ffmpeg -h long'."""
    name: str
    arg: str
    help: str
    section: str


@dataclass
class Component:
    """Koder, filtr, kontener itp. z list ffmpeg."""
    name: str
    kind: str                 # V / A / S (koder), V->V itd. (filtr), E (muxer)
    desc: str
    flags: str = ""


# ---------------------------------------------------------------------------
# Parsowanie
# ---------------------------------------------------------------------------

# "  -preset            <string>     E..V....... Opis (default "medium")"
# "   w                 <string>     ..FV.....T. Opis"
_OPT_RE = re.compile(r"^(\s{1,3})(-?)(\S+)\s+<([\w ]+)>\s+([A-Z.]{6,})\s?(.*)$")
# "     baseline        66           E..V....... Opis"   (stała)
# "     fast_bilinear                ..FV....... Opis"
_CONST_RE = re.compile(r"^\s{4,}(\S+)(?:\s+(\S+))?\s+([A-Z.]{6,})\s?(.*)$")
_DEFAULT_RE = re.compile(r"\(default (.*?)\)\s*$")
_RANGE_RE = re.compile(r"\(from (\S+) to (\S+)\)")


def parse_avoptions(text: str, dedupe: bool = True) -> list:
    """Parsuje wynik 'ffmpeg -h encoder=/filter=/muxer=…' na listę OptSpec."""
    opts = []
    section = ""
    cur = None
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.rstrip().endswith("AVOptions:"):
            section = line.strip()[:-1]
            cur = None
            continue
        m = _OPT_RE.match(line)
        if m:
            name = m.group(3)
            help_txt = m.group(6).strip()
            default = ""
            dm = _DEFAULT_RE.search(help_txt)
            if dm:
                default = dm.group(1).strip().strip('"')
                help_txt = help_txt[:dm.start()].strip()
            mn = mx = ""
            rm = _RANGE_RE.search(help_txt)
            if rm:
                mn, mx = rm.group(1), rm.group(2)
                help_txt = (help_txt[:rm.start()] + help_txt[rm.end():]).strip()
            cur = OptSpec(
                name=name, type=m.group(4).strip(), flags=m.group(5),
                help=help_txt, default=default, min=mn, max=mx,
                section=section,
                deprecated="deprecated" in help_txt.lower(),
            )
            opts.append(cur)
            continue
        c = _CONST_RE.match(line)
        if c and cur is not None:
            name, value, _flags, help_txt = c.groups()
            # Gdy stała nie ma wartości liczbowej, regex może wziąć opis za wartość.
            cur.consts.append(OptConst(name=name, value=value or "", help=help_txt.strip()))
    if not dedupe:
        return opts
    # Usuń duplikaty nazw (np. 'w' i 'width' zostają, ale identyczne nazwy — nie).
    seen = set()
    uniq = []
    for o in opts:
        if o.name in seen:
            continue
        seen.add(o.name)
        uniq.append(o)
    return uniq


def parse_component_list(text: str, kind: str) -> list:
    """Parsuje wynik -encoders / -decoders / -filters / -muxers."""
    out = []
    started = False
    for line in text.splitlines():
        if kind in ("encoders", "decoders"):
            if line.strip().startswith("------"):
                started = True
                continue
            if not started:
                continue
            m = re.match(r"^\s*([VASD][A-Z.]{5})\s+(\S+)\s+(.*)$", line)
            if m:
                fl, name, desc = m.groups()
                out.append(Component(name=name, kind=fl[0], desc=desc.strip(), flags=fl))
        elif kind == "filters":
            m = re.match(r"^\s*([A-Z.|]{3})\s+(\S+)\s+(\S+->\S+)\s+(.*)$", line)
            if m:
                fl, name, io, desc = m.groups()
                out.append(Component(name=name, kind=io, desc=desc.strip(), flags=fl))
        elif kind in ("muxers", "demuxers"):
            if line.strip() == "--":
                started = True
                continue
            if not started:
                continue
            m = re.match(r"^\s*[D. ]?[E. ]?d?\s+(\S+)\s+(.*)$", line)
            if m:
                name, desc = m.groups()
                out.append(Component(name=name, kind="E", desc=desc.strip()))
    return out


def parse_global_options(text: str) -> list:
    """Parsuje 'ffmpeg -h long' na listę GlobalOpt z nazwami sekcji."""
    out = []
    section = ""
    skip_sections = ("getting help", "print help")
    for line in text.splitlines():
        s = line.rstrip()
        if not s:
            continue
        if not s.startswith("-") and s.endswith(":"):
            section = s[:-1].strip()
            continue
        if not s.startswith("-"):
            continue
        if any(section.lower().startswith(x) for x in skip_sections):
            continue
        parts = re.split(r"\s{2,}", s, maxsplit=1)
        left = parts[0]
        help_txt = parts[1].strip() if len(parts) > 1 else ""
        bits = left.split(" ", 1)
        name = bits[0][1:]
        arg = bits[1].strip() if len(bits) > 1 else ""
        if name in ("h", "?", "help", "-help"):
            continue
        out.append(GlobalOpt(name=name, arg=arg, help=help_txt, section=section))
    return out


# ---------------------------------------------------------------------------
# Główna klasa z pamięcią podręczną
# ---------------------------------------------------------------------------

class FFmpegCaps:
    """Możliwości konkretnego pliku ffmpeg (z pamięcią podręczną wyników)."""

    _instances = {}

    @classmethod
    def get(cls, ffmpeg_path: str) -> "FFmpegCaps":
        key = ffmpeg_path or "ffmpeg"
        if key not in cls._instances:
            cls._instances[key] = cls(key)
        return cls._instances[key]

    @classmethod
    def invalidate(cls):
        """Czyści pamięć podręczną (np. po aktualizacji FFmpeg)."""
        cls._instances = {}

    def __init__(self, ffmpeg_path: str):
        self.ffmpeg = ffmpeg_path
        self._cache = {}

    def _run(self, *args) -> str:
        key = args
        if key not in self._cache:
            self._cache[key] = run_capture([self.ffmpeg, "-hide_banner", *args])
        return self._cache[key]

    # --- Informacje ogólne ---
    def version_line(self) -> str:
        out = run_capture([self.ffmpeg, "-version"])
        return out.splitlines()[0] if out else ""

    def version_tuple(self) -> tuple:
        """Zwraca (major, minor, patch) lub () gdy nieznana (np. build git)."""
        m = re.search(r"ffmpeg version n?(\d+)\.(\d+)(?:\.(\d+))?", self.version_line())
        if not m:
            return ()
        return tuple(int(x or 0) for x in m.groups())

    def buildconf(self) -> str:
        return self._run("-buildconf")

    # --- Listy komponentów ---
    def encoders(self, kind: str = None) -> list:
        items = parse_component_list(self._run("-encoders"), "encoders")
        return [e for e in items if kind is None or e.kind == kind]

    def decoders(self, kind: str = None) -> list:
        items = parse_component_list(self._run("-decoders"), "decoders")
        return [e for e in items if kind is None or e.kind == kind]

    def has_encoder(self, name: str) -> bool:
        return any(e.name == name for e in self.encoders())

    def filters(self) -> list:
        return parse_component_list(self._run("-filters"), "filters")

    def muxers(self) -> list:
        return parse_component_list(self._run("-muxers"), "muxers")

    def pix_fmts(self) -> list:
        out = []
        started = False
        for line in self._run("-pix_fmts").splitlines():
            if line.startswith("-----"):
                started = True
                continue
            if started:
                p = line.split()
                if len(p) >= 2 and "O" in p[0]:
                    out.append(p[1])
        return out

    def sample_fmts(self) -> list:
        out = []
        for line in self._run("-sample_fmts").splitlines()[1:]:
            p = line.split()
            if p:
                out.append(p[0])
        return out

    def hwaccels(self) -> list:
        lines = self._run("-hwaccels").splitlines()
        return [l.strip() for l in lines[1:] if l.strip()]

    def bsfs(self) -> list:
        lines = self._run("-bsfs").splitlines()
        return [l.strip() for l in lines[1:] if l.strip()]

    # --- Opcje ---
    def global_options(self) -> list:
        return parse_global_options(self._run("-h", "long"))

    def encoder_options(self, name: str) -> list:
        return parse_avoptions(self._run("-h", f"encoder={name}"))

    def filter_options(self, name: str) -> list:
        return parse_avoptions(self._run("-h", f"filter={name}"))

    def muxer_options(self, name: str) -> list:
        return parse_avoptions(self._run("-h", f"muxer={name}"))

    def _full_options(self) -> list:
        if "_full" not in self._cache:
            self._cache["_full"] = parse_avoptions(self._run("-h", "full"), dedupe=False)
        return self._cache["_full"]

    def generic_codec_options(self, kind: str) -> list:
        """Ogólne opcje koderów (AVCodecContext) dla 'V', 'A' lub 'S'."""
        pos = {"V": 3, "A": 4, "S": 5}[kind]
        out = []
        for o in self._full_options():
            if o.section != "AVCodecContext AVOptions":
                continue
            f = o.flags
            if len(f) > pos and f[0] == "E" and f[pos] == kind:
                out.append(o)
        return out

    def generic_format_options(self, output: bool = True) -> list:
        """Ogólne opcje formatu (AVFormatContext): do zapisu lub odczytu."""
        out = []
        for o in self._full_options():
            if o.section != "AVFormatContext AVOptions":
                continue
            f = o.flags
            if (output and f[:1] == "E") or (not output and f[1:2] == "D"):
                out.append(o)
        return out

    def help_text(self, kind: str, name: str) -> str:
        """Surowy tekst pomocy (kind: encoder, decoder, filter, muxer, demuxer, bsf)."""
        return self._run("-h", f"{kind}={name}")

    def filter_description(self, name: str) -> str:
        lines = self.help_text("filter", name).splitlines()
        return lines[1].strip() if len(lines) > 1 else ""
