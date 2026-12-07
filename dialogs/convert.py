# Okno konwersji kontenerów z presetami jakości i kodekami.

import os
from PyQt5.QtWidgets import (
    QFormLayout, QComboBox, QCheckBox, QGroupBox, QVBoxLayout, QLineEdit
)
from .base import BaseDialog
from presets import (
    QUALITY_PRESETS, RESOLUTION_PRESETS, FPS_PRESETS,
    VIDEO_CODECS, AUDIO_CODECS, AUDIO_BITRATES, LOSSLESS_AUDIO, quality_args
)


class ConvertDialog(BaseDialog):
    # Mapowanie formatu docelowego: (rozszerzenie, kodek wideo, kodek audio).
    FORMATS = {
        "mp4":  ("mp4",  "libx264",    "aac"),
        "avi":  ("avi",  "libx264",    "libmp3lame"),
        "mov":  ("mov",  "libx264",    "aac"),
        "mkv":  ("mkv",  "libx264",    "aac"),
        "webm": ("webm", "libvpx-vp9", "libopus"),
        "ts":   ("ts",   "libx264",    "aac"),
        "flv":  ("flv",  "libx264",    "aac"),
        "wmv":  ("wmv",  "wmv2",       "wmav2"),
        "gif":  ("gif",  "gif",        None),
    }

    # Kodeki, które dany kontener na pewno przyjmie (reszta jest ukryta).
    ALLOWED_V = {
        "webm": {"libvpx-vp9", "libaom-av1", "libsvtav1", "av1_nvenc", "av1_qsv", "av1_amf", "copy"},
        "gif":  {"gif"},
        "wmv":  {"wmv2", "copy"},
    }
    ALLOWED_A = {
        "webm": {"libopus", "libvorbis", "copy", None},
        "gif":  {None},
        "wmv":  {"wmav2", "copy", None},
    }

    def __init__(self, parent=None, target_format="mp4"):
        self.target_format = target_format
        # Kodery dostępne w zainstalowanym FFmpeg (None = nie sprawdzono).
        self.available = None
        caps = getattr(parent, "caps", None)
        if caps is not None:
            try:
                self.available = {e.name for e in caps.encoders()}
            except Exception:
                self.available = None
        super().__init__(parent, title=f"Konwersja do .{target_format}", allow_multiple=True)

    def _usable(self, codec, allowed) -> bool:
        if allowed is not None and codec not in allowed:
            return False
        if codec in (None, "copy") or self.available is None:
            return True
        return codec in self.available

    def build_specific(self):
        fmt = self.target_format
        # --- Grupa: kodeki ---
        box_codec = QGroupBox("Kodeki")
        fc = QFormLayout(box_codec)

        self.combo_vcodec = QComboBox()
        for name, codec in VIDEO_CODECS.items():
            if self._usable(codec, self.ALLOWED_V.get(fmt)):
                self.combo_vcodec.addItem(name, codec)
        i = self.combo_vcodec.findData(self.FORMATS[fmt][1])
        if i >= 0:
            self.combo_vcodec.setCurrentIndex(i)
        fc.addRow("Kodek wideo:", self.combo_vcodec)

        self.combo_acodec = QComboBox()
        for name, codec in AUDIO_CODECS.items():
            if self._usable(codec, self.ALLOWED_A.get(fmt)):
                self.combo_acodec.addItem(name, codec)
        i = self.combo_acodec.findData(self.FORMATS[fmt][2])
        if i >= 0:
            self.combo_acodec.setCurrentIndex(i)
        fc.addRow("Kodek audio:", self.combo_acodec)

        self.combo_abitrate = QComboBox()
        for name in AUDIO_BITRATES:
            self.combo_abitrate.addItem(name)
        self.combo_abitrate.setCurrentIndex(3)  # 192k
        fc.addRow("Bitrate audio:", self.combo_abitrate)

        self.layout.addWidget(box_codec)

        # --- Grupa: jakość ---
        box_q = QGroupBox("Jakość obrazu")
        fq = QFormLayout(box_q)

        self.combo_quality = QComboBox()
        for name in QUALITY_PRESETS:
            self.combo_quality.addItem(name)
        self.combo_quality.setCurrentIndex(3)  # Standardowa CRF 23
        fq.addRow("Preset jakości:", self.combo_quality)

        self.combo_res = QComboBox()
        for name in RESOLUTION_PRESETS:
            self.combo_res.addItem(name)
        fq.addRow("Rozdzielczość:", self.combo_res)

        self.chk_aspect = QCheckBox("Zachowaj proporcje obrazu (bez rozciągania)")
        self.chk_aspect.setChecked(True)
        fq.addRow(self.chk_aspect)

        self.combo_fps = QComboBox()
        for name in FPS_PRESETS:
            self.combo_fps.addItem(name)
        if fmt == "gif":
            self.combo_fps.setCurrentText("15 fps")
        fq.addRow("Klatki na sekundę:", self.combo_fps)
        self.layout.addWidget(box_q)

        # --- Grupa: opcje dodatkowe ---
        box_e = QGroupBox("Opcje dodatkowe")
        ve = QVBoxLayout(box_e)
        self.chk_copy = QCheckBox("Kopiuj strumienie bez rekompresji (-c copy)")
        ve.addWidget(self.chk_copy)
        self.chk_faststart = QCheckBox("MP4/MOV: szybki start w przeglądarce (faststart)")
        self.chk_faststart.setChecked(fmt in ("mp4", "mov"))
        ve.addWidget(self.chk_faststart)
        self.chk_allstreams = QCheckBox("Zachowaj wszystkie ścieżki audio i napisy (-map 0)")
        ve.addWidget(self.chk_allstreams)
        self.chk_noaudio = QCheckBox("Usuń ścieżkę audio (-an)")
        ve.addWidget(self.chk_noaudio)
        self.chk_novideo = QCheckBox("Usuń ścieżkę wideo (-vn)")
        ve.addWidget(self.chk_novideo)
        self.chk_overwrite = QCheckBox("Nadpisz istniejące pliki (-y)")
        self.chk_overwrite.setChecked(True)
        ve.addWidget(self.chk_overwrite)
        self.edit_extra = QLineEdit()
        self.edit_extra.setPlaceholderText("Dodatkowe argumenty, np. -t 60 -tune film")
        ve.addWidget(self.edit_extra)
        self.layout.addWidget(box_e)

        self.add_output_dir_row("Katalog docelowy:")
        self.add_run_buttons()

    def _make_output_name(self, input_file: str, ext: str) -> str:
        """Buduje ścieżkę pliku wyjściowego w katalogu docelowym."""
        base = os.path.splitext(os.path.basename(input_file))[0]
        out = self.output_path
        if not os.path.exists(out):
            os.makedirs(out, exist_ok=True)
        path = os.path.join(out, f"{base}.{ext}")
        # Nie nadpisuj pliku źródłowego (np. mp4 → mp4 w tym samym katalogu).
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(input_file)):
            path = os.path.join(out, f"{base}_konwersja.{ext}")
        return path

    def _video_filter(self, vcodec: str) -> str:
        parts = []
        fps = FPS_PRESETS[self.combo_fps.currentText()]
        res = RESOLUTION_PRESETS[self.combo_res.currentText()]
        if vcodec == "gif" and fps:
            parts.append(f"fps={fps}")
        if res:
            if self.chk_aspect.isChecked():
                parts.append(f"scale={res}:force_original_aspect_ratio=decrease:flags=lanczos")
                # Wymiary parzyste — wymagane przez większość koderów.
                parts.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
            else:
                parts.append(f"scale={res}:flags=lanczos")
        if vcodec == "gif":
            # Własna paleta 256 kolorów — GIF wygląda znacznie lepiej.
            parts.append("split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=sierra2_4a")
        return ",".join(parts)

    def get_commands(self, ffmpeg_path: str) -> list:
        """Polecenie dla każdego wybranego pliku wejściowego."""
        return [self._command_for(ffmpeg_path, f) for f in self.input_files]

    def get_command(self, ffmpeg_path: str) -> list:
        """Polecenie dla pierwszego pliku (zgodność wsteczna)."""
        return self._command_for(ffmpeg_path, self.input_files[0])

    def _command_for(self, ffmpeg_path: str, in_file: str) -> list:
        ext = self.FORMATS[self.target_format][0]
        out_file = self._make_output_name(in_file, ext)

        cmd = [ffmpeg_path, "-hide_banner"]
        cmd.append("-y" if self.chk_overwrite.isChecked() else "-n")
        cmd += ["-i", in_file]
        if self.chk_allstreams.isChecked():
            cmd += ["-map", "0"]

        if self.chk_copy.isChecked():
            cmd += ["-c", "copy"]
        else:
            # Wideo
            if self.chk_novideo.isChecked():
                cmd += ["-vn"]
            else:
                vcodec = self.combo_vcodec.currentData()
                cmd += ["-c:v", vcodec]
                if vcodec != "copy":
                    q = QUALITY_PRESETS[self.combo_quality.currentText()]
                    cmd += quality_args(vcodec, q["crf"], q["preset"])
                    vf = self._video_filter(vcodec)
                    if vf:
                        cmd += ["-vf", vf]
                    fps = FPS_PRESETS[self.combo_fps.currentText()]
                    if fps and vcodec != "gif":
                        cmd += ["-r", str(fps)]
                    # 8-bit 4:2:0 — najlepsza zgodność z odtwarzaczami.
                    if vcodec in ("libx264", "libx265", "libsvtav1", "libvpx-vp9", "libaom-av1"):
                        cmd += ["-pix_fmt", "yuv420p"]
                    if vcodec == "libx265" and ext in ("mp4", "mov"):
                        cmd += ["-tag:v", "hvc1"]   # odtwarzanie na Apple/Windows

            # Audio
            acodec = self.combo_acodec.currentData()
            if self.chk_noaudio.isChecked() or acodec is None:
                cmd += ["-an"]
            elif acodec == "copy":
                cmd += ["-c:a", "copy"]
            else:
                cmd += ["-c:a", acodec]
                ab = AUDIO_BITRATES[self.combo_abitrate.currentText()]
                if ab and acodec not in LOSSLESS_AUDIO:
                    cmd += ["-b:a", ab]

            if self.chk_allstreams.isChecked():
                # Napisy kopiujemy; MP4 wymaga konwersji na mov_text.
                cmd += ["-c:s", "mov_text" if ext in ("mp4", "mov") else "copy"]

        if ext in ("mp4", "mov") and self.chk_faststart.isChecked():
            cmd += ["-movflags", "+faststart"]

        cmd += self.edit_extra.text().split()
        cmd.append(out_file)
        return cmd
