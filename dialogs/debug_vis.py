# Wizualizacja debugowa: QP oraz wektory ruchu (filtr codecview).
# Stare opcje -debug vis_qp / vis_mb_type zostały usunięte z FFmpeg dawno temu.
# Obecnie QP pokazuje się przez: -export_side_data +venc_params + codecview=qp=1
# (działa w FFmpeg 8.x i 9.x dla H.264, HEVC, VP9, MPEG-2…).
# Wektory ruchu: -flags2 +export_mvs + codecview=mv=… (H.264, MPEG-2/4).

import os
from PyQt5.QtWidgets import (
    QFormLayout, QComboBox, QCheckBox, QGroupBox, QSpinBox,
    QLabel, QVBoxLayout
)
from .base import BaseDialog


class DebugVisDialog(BaseDialog):
    """
    Tryby:
    - 'qp' : wizualizacja QP (codecview=qp=1 + -export_side_data +venc_params)
    - 'mv' : wektory ruchu (codecview=mv=pf+bf+bb)
    """

    def __init__(self, parent=None, mode="mv"):
        self.mode = mode
        titles = {
            "qp": "Wizualizacja wartości QP",
            "mv": "Wektory ruchu (codecview)",
        }
        super().__init__(parent, title=titles.get(mode, "Debug"))

    def build_specific(self):
        if self.mode == "qp":
            self._build_qp()
        else:
            self._build_mv()

        self.add_output_file_row(
            "Plik wyjściowy:",
            "Wideo (*.mp4 *.mkv *.avi);;Wszystkie (*)"
        )
        self.add_run_buttons()

    # ------------------------------------------------------------------
    # Tryb QP
    # ------------------------------------------------------------------
    def _build_qp(self):
        box = QGroupBox("Opcje wizualizacji QP")
        form = QFormLayout(box)

        self.combo_outcodec = QComboBox()
        self.combo_outcodec.addItems(["libx264", "mpeg4", "libx265"])
        form.addRow("Kodek wyjściowy:", self.combo_outcodec)

        self.spin_crf = QSpinBox()
        self.spin_crf.setRange(0, 51)
        self.spin_crf.setValue(23)
        form.addRow("CRF:", self.spin_crf)

        info = QLabel(
            "<i>Jaśniejsze bloki = wyższe QP (mocniejsza kompresja). Działa z dekoderami "
            "eksportującymi parametry kodowania (H.264, HEVC, VP9, MPEG-2). "
            "Wymaga FFmpeg 8.0 lub nowszego dla pełnej obsługi H.264.</i>"
        )
        info.setWordWrap(True)
        form.addRow(info)

        self.layout.addWidget(box)

    def _command_qp(self, ffmpeg_path: str, in_file: str, out_file: str) -> list:
        """Buduje polecenie dla trybu QP."""
        codec = self.combo_outcodec.currentText()
        quality = (["-q:v", str(max(1, min(31, self.spin_crf.value() // 5 or 1)))]
                   if codec == "mpeg4" else ["-crf", str(self.spin_crf.value())])
        return [
            ffmpeg_path, "-hide_banner", "-y",
            "-export_side_data", "+venc_params",   # eksport QP z dekodera (opcja wejścia)
            "-i", in_file,
            "-vf", "codecview=qp=1",
            "-c:v", codec, *quality,
            "-c:a", "copy",
            out_file,
        ]

    # ------------------------------------------------------------------
    # Tryb MV (wektory ruchu)
    # ------------------------------------------------------------------
    def _build_mv(self):
        box = QGroupBox("Wektory ruchu")
        form = QFormLayout(box)

        self.chk_pf = QCheckBox("P-klatki: predykcja w przód (pf)")
        self.chk_bf = QCheckBox("B-klatki: predykcja w przód (bf)")
        self.chk_bb = QCheckBox("B-klatki: predykcja w tył (bb)")
        self.chk_pf.setChecked(True)
        self.chk_bf.setChecked(True)
        self.chk_bb.setChecked(True)

        form.addRow(self.chk_pf)
        form.addRow(self.chk_bf)
        form.addRow(self.chk_bb)

        info = QLabel(
            "<i>Działa tylko z kodekami eksportującymi MVS. "
            "H.264 zazwyczaj to obsługuje.</i>"
        )
        info.setWordWrap(True)
        form.addRow(info)

        self.layout.addWidget(box)

    def _command_mv(self, ffmpeg_path: str, in_file: str, out_file: str) -> list:
        """Buduje polecenie dla trybu wektorów ruchu."""
        opts = []
        if self.chk_pf.isChecked():
            opts.append("pf")
        if self.chk_bf.isChecked():
            opts.append("bf")
        if self.chk_bb.isChecked():
            opts.append("bb")
        mv = "+".join(opts) if opts else "pf"

        return [
            ffmpeg_path, "-hide_banner", "-y",
            "-flags2", "+export_mvs",
            "-i", in_file,
            "-vf", f"codecview=mv={mv}",
            "-c:a", "copy",
            out_file,
        ]

    # ------------------------------------------------------------------
    # Wspólne
    # ------------------------------------------------------------------
    def get_command(self, ffmpeg_path: str) -> list:
        in_file = self.input_files[0]
        out_file = self.output_path
        if not os.path.splitext(out_file)[1]:
            out_file += ".mp4"

        if self.mode == "qp":
            return self._command_qp(ffmpeg_path, in_file, out_file)
        return self._command_mv(ffmpeg_path, in_file, out_file)