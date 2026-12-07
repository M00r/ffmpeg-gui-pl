# Kreator poleceń FFmpeg — wszystkie funkcje zainstalowanego FFmpeg w formie graficznej.
#
# Listy koderów, filtrów, kontenerów, formatów pikseli i akceleracji sprzętowej
# oraz wszystkie ich opcje są odczytywane na żywo z zainstalowanego ffmpeg
# (moduł ffmpeg_caps). Po każdej zmianie w oknie polecenie buduje się samo
# i jest widoczne na dole okna.

import os
import re

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QTabWidget, QWidget,
    QLabel, QLineEdit, QPushButton, QComboBox, QListWidget, QListWidgetItem,
    QFileDialog, QPlainTextEdit, QGroupBox, QRadioButton, QButtonGroup,
    QCheckBox, QSplitter, QMessageBox, QApplication, QFormLayout,
    QAbstractItemView, QCompleter
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

from ffmpeg_caps import FFmpegCaps, OptSpec
from proc_utils import format_command
from widgets.option_form import OptionsForm, PLACE_GLOBAL, PLACE_INPUT


# Rozszerzenie pliku → nazwa kontenera (muxera) w FFmpeg.
EXT_TO_MUXER = {
    "mp4": "mp4", "m4v": "mp4", "m4a": "ipod", "mov": "mov", "mkv": "matroska",
    "mka": "matroska", "webm": "webm", "avi": "avi", "ts": "mpegts",
    "m2ts": "mpegts", "mts": "mpegts", "flv": "flv", "wmv": "asf", "wma": "asf",
    "asf": "asf", "gif": "gif", "mp3": "mp3", "aac": "adts", "flac": "flac",
    "wav": "wav", "ogg": "ogg", "opus": "opus", "oga": "ogg", "ogv": "ogg",
    "mpg": "mpeg", "mpeg": "mpeg", "vob": "vob", "3gp": "3gp", "mxf": "mxf",
    "nut": "nut", "srt": "srt", "ass": "ass", "vtt": "webvtt", "png": "image2",
    "jpg": "image2", "jpeg": "image2", "bmp": "image2", "tif": "image2",
    "tiff": "image2", "webp": "image2", "m3u8": "hls", "mpd": "dash",
    "ac3": "ac3", "eac3": "eac3", "dts": "dts", "aiff": "aiff", "h264": "h264",
    "264": "h264", "h265": "hevc", "hevc": "hevc", "ivf": "ivf", "y4m": "yuv4mpegpipe",
}

DEFAULT_VCODEC = ["libx264", "libx265", "libsvtav1", "mpeg4"]
DEFAULT_ACODEC = ["aac", "libopus", "libmp3lame", "ac3"]


def escape_filter_value(v: str) -> str:
    """Zabezpiecza wartość opcji filtra przed znakami specjalnymi filtergraph."""
    if re.match(r"^[A-Za-z]:[\\/]", v):
        # Ścieżka Windows: C:\x\y.srt → 'C\:/x/y.srt'
        v = v.replace("\\", "/")
        v = v[0] + "\\:" + v[2:]
        return "'" + v + "'"
    if any(c in v for c in ":,;[]='\\ "):
        return "'" + v.replace("'", "'\\''") + "'"
    return v


class _CodecTab(QWidget):
    """Zakładka strumienia (wideo / audio / napisy): koder + jego opcje."""

    def __init__(self, builder, kind: str):
        super().__init__()
        self.builder = builder
        self.caps = builder.caps
        self.kind = kind                                   # 'V' / 'A' / 'S'
        self.spec_char = {"V": "v", "A": "a", "S": "s"}[kind]
        self.form = None
        self.generic_form = None

        lay = QVBoxLayout(self)

        # Tryb: koduj / kopiuj / wyłącz.
        mode_row = QHBoxLayout()
        self.r_encode = QRadioButton("Koduj")
        self.r_copy = QRadioButton("Kopiuj bez zmian (copy)")
        self.r_none = QRadioButton("Usuń z pliku wyjściowego")
        self.r_auto = QRadioButton("Domyślnie (decyduje FFmpeg)")
        grp = QButtonGroup(self)
        for r in (self.r_auto, self.r_encode, self.r_copy, self.r_none):
            grp.addButton(r)
            mode_row.addWidget(r)
            r.toggled.connect(self._mode_changed)
        mode_row.addStretch()
        lay.addLayout(mode_row)

        # Wybór kodera z wyszukiwaniem.
        enc_row = QHBoxLayout()
        enc_row.addWidget(QLabel("Koder:"))
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QComboBox.NoInsert)
        self.combo.setMinimumWidth(420)
        self.encoders = self.caps.encoders(kind)
        for e in self.encoders:
            self.combo.addItem(f"{e.name} — {e.desc}", e.name)
        comp = self.combo.completer()
        comp.setFilterMode(Qt.MatchContains)
        comp.setCompletionMode(QCompleter.PopupCompletion)
        enc_row.addWidget(self.combo, 1)
        self.lbl_count = QLabel(f"({len(self.encoders)} dostępnych)")
        enc_row.addWidget(self.lbl_count)
        lay.addLayout(enc_row)

        # Najczęstsze ustawienia.
        self.common = QGroupBox("Najczęstsze ustawienia")
        cf = QGridLayout(self.common)
        self.common_fields = {}

        def add(label, key, placeholder, col, row, items=None):
            cf.addWidget(QLabel(label), row, col * 2)
            if items is not None:
                w = QComboBox()
                w.setEditable(True)
                w.addItem("")
                w.addItems(items)
                w.editTextChanged.connect(self.builder.update_preview)
            else:
                w = QLineEdit()
                w.setPlaceholderText(placeholder)
                w.textChanged.connect(self.builder.update_preview)
            cf.addWidget(w, row, col * 2 + 1)
            self.common_fields[key] = w

        if kind == "V":
            add("Bitrate (-b:v):", "b", "np. 5M", 0, 0)
            add("Maks. bitrate (-maxrate):", "maxrate", "np. 8M", 1, 0)
            add("Bufor (-bufsize):", "bufsize", "np. 10M", 2, 0)
            add("Klatki/s (-r):", "r", "np. 30 lub 30000/1001", 0, 1)
            add("Co ile klatka kluczowa (-g):", "g", "np. 250", 1, 1)
            add("Format pikseli (-pix_fmt):", "pix_fmt", "", 2, 1,
                items=self.caps.pix_fmts())
            add("Proporcje (-aspect):", "aspect", "np. 16:9", 0, 2)
            add("Rozmiar (-s):", "s", "np. 1280x720 (lepiej filtr scale)", 1, 2)
            add("Tag (-tag:v):", "tag", "np. hvc1", 2, 2)
        elif kind == "A":
            add("Bitrate (-b:a):", "b", "np. 192k", 0, 0)
            add("Próbkowanie (-ar):", "ar", "np. 48000", 1, 0,
                items=["8000", "16000", "22050", "32000", "44100", "48000", "96000"])
            add("Kanały (-ac):", "ac", "np. 2", 2, 0, items=["1", "2", "6", "8"])
            add("Jakość VBR (-q:a):", "q", "zależy od kodera", 0, 1)
            add("Format próbek (-sample_fmt):", "sample_fmt", "", 1, 1,
                items=self.caps.sample_fmts())
            add("Układ kanałów (-ch_layout):", "ch_layout", "np. stereo, 5.1", 2, 1)
        else:
            add("Język (-metadata:s:s:0 language=):", "lang", "np. pol", 0, 0)
        lay.addWidget(self.common)

        # Opcje kodera — tworzone dynamicznie.
        self.opt_tabs = QTabWidget()
        lay.addWidget(self.opt_tabs, 1)

        self.combo.currentIndexChanged.connect(self._encoder_changed)

        # Domyślne zaznaczenia.
        if kind == "S":
            self.r_auto.setChecked(True)
        else:
            self.r_encode.setChecked(True)
            for pref in (DEFAULT_VCODEC if kind == "V" else DEFAULT_ACODEC):
                i = self.combo.findData(pref)
                if i >= 0:
                    self.combo.setCurrentIndex(i)
                    break
        self._encoder_changed()

    def encoder(self) -> str:
        name = self.combo.currentData()
        if not name:
            # Wpisany ręcznie — weź pierwsze słowo.
            name = self.combo.currentText().split(" ")[0].strip()
        return name

    def _mode_changed(self, *args):
        enc = self.r_encode.isChecked()
        self.combo.setEnabled(enc)
        self.opt_tabs.setEnabled(enc)
        self.common.setEnabled(enc or (self.kind == "S" and not self.r_none.isChecked()))
        self.builder.update_preview()

    def _encoder_changed(self, *args):
        name = self.encoder()
        self.opt_tabs.clear()
        specs = self.caps.encoder_options(name) if name else []
        self.form = OptionsForm(specs, empty_text="Ten koder nie ma własnych opcji.")
        self.form.changed.connect(self.builder.update_preview)
        self.opt_tabs.addTab(self.form, f"Opcje kodera {name} ({len(specs)})")
        if self.generic_form is None:
            gen = self.caps.generic_codec_options(self.kind)
            self.generic_form = OptionsForm(gen)
            self.generic_form.changed.connect(self.builder.update_preview)
        self.opt_tabs.addTab(self.generic_form,
                             f"Ogólne opcje kodowania ({len(self.generic_form.rows)})")
        help_box = QPlainTextEdit(self.caps.help_text("encoder", name) if name else "")
        help_box.setReadOnly(True)
        help_box.setFont(QFont("Consolas"))
        self.opt_tabs.addTab(help_box, "Pomoc kodera")
        self.builder.update_preview()

    def args(self) -> list:
        """Argumenty dla pliku wyjściowego."""
        sc = self.spec_char
        if self.r_none.isChecked():
            return [f"-{sc}n"]
        out = []
        if self.r_copy.isChecked():
            out += [f"-c:{sc}", "copy"]
        elif self.r_encode.isChecked():
            enc = self.encoder()
            if enc:
                out += [f"-c:{sc}", enc]
            for name, val in self.form.values() if self.form else []:
                out += [f"-{name}:{sc}"] + ([val] if val else [])
            for name, val in self.generic_form.values() if self.generic_form else []:
                out += [f"-{name}:{sc}"] + ([val] if val else [])

        if not self.r_copy.isChecked():
            for key, w in self.common_fields.items():
                val = w.currentText().strip() if isinstance(w, QComboBox) else w.text().strip()
                if not val:
                    continue
                if key == "lang":
                    out += ["-metadata:s:s:0", f"language={val}"]
                elif key in ("r", "s", "aspect", "pix_fmt", "ar", "ac", "sample_fmt", "ch_layout"):
                    out += [f"-{key}", val]
                else:
                    out += [f"-{key}:{sc}", val]
        return out


class _FilterTab(QWidget):
    """Zakładka filtrów: lista wszystkich filtrów + łańcuch wybranych."""

    def __init__(self, builder):
        super().__init__()
        self.builder = builder
        self.caps = builder.caps
        self.form = None

        lay = QHBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split)

        # --- Lewa: wszystkie filtry ---
        left = QWidget()
        lv = QVBoxLayout(left)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Szukaj filtra (np. scale, crop, denoise, loudnorm)…")
        self.search.textChanged.connect(self._filter_list)
        lv.addWidget(self.search)
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["Wszystkie", "Wideo", "Audio"])
        self.kind_combo.currentIndexChanged.connect(self._filter_list)
        lv.addWidget(self.kind_combo)
        self.all_list = QListWidget()
        self.filters = self.caps.filters()
        for f in self.filters:
            it = QListWidgetItem(f"{f.name}  [{f.kind}]  {f.desc}")
            it.setData(Qt.UserRole, f)
            it.setToolTip(f.desc)
            self.all_list.addItem(it)
        self.all_list.itemDoubleClicked.connect(lambda _i: self.add_selected())
        lv.addWidget(QLabel(f"Dostępne filtry ({len(self.filters)}):"))
        lv.addWidget(self.all_list, 1)
        btn_add = QPushButton("Dodaj do łańcucha →")
        btn_add.clicked.connect(self.add_selected)
        lv.addWidget(btn_add)
        split.addWidget(left)

        # --- Środek: łańcuch ---
        mid = QWidget()
        mv = QVBoxLayout(mid)
        mv.addWidget(QLabel("Łańcuch filtrów (kolejność ma znaczenie):"))
        self.chain = QListWidget()
        self.chain.setSelectionMode(QAbstractItemView.SingleSelection)
        self.chain.currentItemChanged.connect(self._chain_selected)
        mv.addWidget(self.chain, 1)
        row = QHBoxLayout()
        for txt, fn in (("▲", lambda: self._move(-1)), ("▼", lambda: self._move(1)),
                        ("Usuń", self._remove)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        mv.addLayout(row)
        mv.addWidget(QLabel("Własny -filter_complex (zaawansowane, zastępuje łańcuchy):"))
        self.complex = QPlainTextEdit()
        self.complex.setPlaceholderText("[0:v][1:v]overlay=10:10[v]")
        self.complex.setMaximumHeight(80)
        self.complex.textChanged.connect(self.builder.update_preview)
        mv.addWidget(self.complex)
        split.addWidget(mid)

        # --- Prawa: opcje wybranego filtra ---
        right = QWidget()
        self.rv = QVBoxLayout(right)
        self.lbl_desc = QLabel("Wybierz filtr z łańcucha, aby ustawić jego opcje.")
        self.lbl_desc.setWordWrap(True)
        self.rv.addWidget(self.lbl_desc)
        self.form_holder = QVBoxLayout()
        self.rv.addLayout(self.form_holder, 1)
        split.addWidget(right)
        split.setSizes([330, 260, 520])

    def _filter_list(self, *args):
        q = self.search.text().strip().lower()
        k = self.kind_combo.currentIndex()
        for i in range(self.all_list.count()):
            it = self.all_list.item(i)
            f = it.data(Qt.UserRole)
            vis = (not q) or q in f.name.lower() or q in f.desc.lower()
            if k == 1 and "V" not in f.kind:
                vis = False
            if k == 2 and "A" not in f.kind:
                vis = False
            it.setHidden(not vis)

    def add_selected(self):
        it = self.all_list.currentItem()
        if not it:
            return
        f = it.data(Qt.UserRole)
        src, _, dst = f.kind.partition("->")
        if len(src) != 1 or len(dst) != 1 or src in "N|" or dst in "N|":
            QMessageBox.information(
                self, "Filtr złożony",
                f"Filtr „{f.name}” ma {f.kind} wejść/wyjść. Takie filtry działają tylko "
                "w polu -filter_complex — wpisz go tam ręcznie, np.:\n"
                "[0:v][1:v]overlay=10:10[v]   i dodaj w opcjach ogólnych -map \"[v]\"."
            )
            return
        ci = QListWidgetItem(f.name)
        ci.setData(Qt.UserRole, {"name": f.name, "kind": src, "values": {}})
        self.chain.addItem(ci)
        self.chain.setCurrentItem(ci)
        self.builder.update_preview()

    def _move(self, d):
        r = self.chain.currentRow()
        nr = r + d
        if r < 0 or nr < 0 or nr >= self.chain.count():
            return
        it = self.chain.takeItem(r)
        self.chain.insertItem(nr, it)
        self.chain.setCurrentRow(nr)
        self.builder.update_preview()

    def _remove(self):
        r = self.chain.currentRow()
        if r >= 0:
            self.chain.takeItem(r)
            self.builder.update_preview()

    def _chain_selected(self, cur, _prev):
        if self.form is not None:
            self.form.setParent(None)
            self.form.deleteLater()
            self.form = None
        if not cur:
            self.lbl_desc.setText("Wybierz filtr z łańcucha, aby ustawić jego opcje.")
            return
        data = cur.data(Qt.UserRole)
        name = data["name"]
        self.lbl_desc.setText(f"<b>{name}</b> — {self.caps.filter_description(name)}")
        self.form = OptionsForm(self.caps.filter_options(name),
                                empty_text="Ten filtr nie ma opcji.")
        self.form.set_values(data["values"])
        self.form.changed.connect(lambda it=cur: self._save_values(it))
        self.form_holder.addWidget(self.form)

    def _save_values(self, item):
        data = item.data(Qt.UserRole)
        data["values"] = self.form.values_dict() if self.form else {}
        item.setData(Qt.UserRole, data)
        item.setText(self._filter_text(data))
        self.builder.update_preview()

    @staticmethod
    def _filter_text(data) -> str:
        vals = [f"{k}={escape_filter_value(v)}" for k, v in data["values"].items() if v != ""]
        return data["name"] + ("=" + ":".join(vals) if vals else "")

    def chains(self):
        """Zwraca (filtry_wideo, filtry_audio, filter_complex)."""
        v, a = [], []
        for i in range(self.chain.count()):
            data = self.chain.item(i).data(Qt.UserRole)
            (v if data["kind"] == "V" else a).append(self._filter_text(data))
        return ",".join(v), ",".join(a), self.complex.toPlainText().strip()


class CommandBuilderDialog(QDialog):
    """Główne okno kreatora poleceń."""

    def __init__(self, main_window, ffmpeg_path: str):
        super().__init__(main_window)
        self.main = main_window
        self.ffmpeg = ffmpeg_path
        self.setWindowTitle("Kreator poleceń FFmpeg — wszystkie funkcje")
        self.resize(1280, 900)
        self._ready = False

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.caps = FFmpegCaps.get(ffmpeg_path)
            self._build()
        finally:
            QApplication.restoreOverrideCursor()
        self._ready = True
        self.update_preview()

    # ------------------------------------------------------------------
    def _build(self):
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<i>{self.caps.version_line()}</i>"))

        # --- Pliki ---
        files = QGroupBox("Pliki")
        fl = QGridLayout(files)
        self.in_list = QListWidget()
        self.in_list.setMaximumHeight(70)
        fl.addWidget(QLabel("Wejście (-i):"), 0, 0)
        fl.addWidget(self.in_list, 0, 1)
        bcol = QVBoxLayout()
        b_add = QPushButton("Dodaj…")
        b_add.clicked.connect(self._add_inputs)
        b_del = QPushButton("Usuń")
        b_del.clicked.connect(self._del_input)
        bcol.addWidget(b_add)
        bcol.addWidget(b_del)
        fl.addLayout(bcol, 0, 2)

        fl.addWidget(QLabel("Wyjście:"), 1, 0)
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("np. C:/Filmy/wynik.mp4 — rozszerzenie wybiera kontener")
        self.out_edit.textChanged.connect(self._output_changed)
        fl.addWidget(self.out_edit, 1, 1)
        b_out = QPushButton("Zapisz jako…")
        b_out.clicked.connect(self._choose_output)
        fl.addWidget(b_out, 1, 2)

        fl.addWidget(QLabel("Kontener (-f):"), 2, 0)
        crow = QHBoxLayout()
        self.mux_combo = QComboBox()
        self.mux_combo.setEditable(True)
        self.mux_combo.setInsertPolicy(QComboBox.NoInsert)
        self.mux_combo.addItem("automatycznie (z rozszerzenia)", "")
        for m in self.caps.muxers():
            self.mux_combo.addItem(f"{m.name} — {m.desc}", m.name)
        self.mux_combo.completer().setFilterMode(Qt.MatchContains)
        self.mux_combo.completer().setCompletionMode(QCompleter.PopupCompletion)
        self.mux_combo.currentIndexChanged.connect(self._muxer_changed)
        crow.addWidget(self.mux_combo, 1)
        self.chk_overwrite = QCheckBox("Nadpisuj pliki (-y)")
        self.chk_overwrite.setChecked(True)
        self.chk_overwrite.toggled.connect(self.update_preview)
        crow.addWidget(self.chk_overwrite)
        fl.addLayout(crow, 2, 1, 1, 2)
        lay.addWidget(files)

        # --- Zakładki ---
        self.tabs = QTabWidget()
        self.tab_v = _CodecTab(self, "V")
        self.tab_a = _CodecTab(self, "A")
        self.tab_s = _CodecTab(self, "S")
        self.tab_f = _FilterTab(self)
        self.tabs.addTab(self.tab_v, "Wideo")
        self.tabs.addTab(self.tab_a, "Audio")
        self.tabs.addTab(self.tab_s, "Napisy")
        self.tabs.addTab(self.tab_f, "Filtry")

        # Kontener.
        self.mux_tab = QWidget()
        self.mux_lay = QVBoxLayout(self.mux_tab)
        self.mux_form = None
        self.mux_generic = OptionsForm(self.caps.generic_format_options(True))
        self.mux_generic.changed.connect(self.update_preview)
        self.mux_tabs = QTabWidget()
        self.mux_tabs.addTab(QLabel("Wybierz plik wyjściowy lub kontener."), "Opcje kontenera")
        self.mux_tabs.addTab(self.mux_generic, "Ogólne opcje zapisu")
        self.mux_lay.addWidget(self.mux_tabs)
        self.tabs.addTab(self.mux_tab, "Kontener")

        # Wejście (demuxer / ogólne opcje odczytu).
        self.in_form = OptionsForm(self.caps.generic_format_options(False))
        self.in_form.changed.connect(self.update_preview)
        in_tab = QWidget()
        iv = QVBoxLayout(in_tab)
        iv.addWidget(QLabel("Opcje odczytu stosowane do pierwszego pliku wejściowego."))
        iv.addWidget(self.in_form, 1)
        self.tabs.addTab(in_tab, "Odczyt wejścia")

        # Opcje ogólne z 'ffmpeg -h long'.
        specs = [OptSpec(name=g.name, type=g.arg, help=g.help, section=g.section,
                         deprecated="deprecated" in g.help.lower())
                 for g in self.caps.global_options()]
        self.global_form = OptionsForm(specs, placement=True)
        self.global_form.changed.connect(self.update_preview)
        g_tab = QWidget()
        gv = QVBoxLayout(g_tab)
        gv.addWidget(QLabel(
            "Wszystkie opcje programu ffmpeg. Kolumna „miejsce” decyduje, czy opcja "
            "trafi przed plik wejściowy (wejście), na początek (globalna) czy przed plik "
            "wyjściowy. Opcje bez wartości (np. -shortest) wystarczy zaznaczyć."))
        gv.addWidget(self.global_form, 1)
        self.tabs.addTab(g_tab, f"Opcje ogólne ({len(specs)})")

        # Sprzęt.
        hw_tab = QWidget()
        hf = QFormLayout(hw_tab)
        self.hw_combo = QComboBox()
        self.hw_combo.addItem("brak (dekodowanie na CPU)", "")
        self.hw_combo.addItem("auto", "auto")
        for h in self.caps.hwaccels():
            self.hw_combo.addItem(h, h)
        self.hw_combo.currentIndexChanged.connect(self.update_preview)
        hf.addRow("Dekodowanie sprzętowe (-hwaccel):", self.hw_combo)
        self.hw_dev = QLineEdit()
        self.hw_dev.setPlaceholderText("np. 0")
        self.hw_dev.textChanged.connect(self.update_preview)
        hf.addRow("Urządzenie (-hwaccel_device):", self.hw_dev)
        self.hw_fmt = QLineEdit()
        self.hw_fmt.setPlaceholderText("np. cuda, qsv, d3d11")
        self.hw_fmt.textChanged.connect(self.update_preview)
        hf.addRow("Format wyjścia (-hwaccel_output_format):", self.hw_fmt)
        hw_enc = [e.name for e in self.caps.encoders("V")
                  if any(x in e.name for x in ("nvenc", "qsv", "amf", "vaapi", "videotoolbox",
                                               "d3d12", "vulkan", "mf", "mediacodec"))]
        info = QLabel("Kodery sprzętowe w Twoim FFmpeg (wybierz je w zakładce Wideo):<br><b>"
                      + (", ".join(hw_enc) or "brak") + "</b>")
        info.setWordWrap(True)
        hf.addRow(info)
        self.tabs.addTab(hw_tab, "GPU / sprzęt")

        # Dodatkowe argumenty.
        ex_tab = QWidget()
        ef = QFormLayout(ex_tab)
        self.extra_in = QLineEdit()
        self.extra_in.setPlaceholderText("argumenty przed -i, np. -ss 00:01:00")
        self.extra_in.textChanged.connect(self.update_preview)
        ef.addRow("Przed wejściem:", self.extra_in)
        self.extra_out = QLineEdit()
        self.extra_out.setPlaceholderText("argumenty przed plikiem wyjściowym, np. -map 0 -t 30")
        self.extra_out.textChanged.connect(self.update_preview)
        ef.addRow("Przed wyjściem:", self.extra_out)
        self.tabs.addTab(ex_tab, "Własne argumenty")

        lay.addWidget(self.tabs, 1)

        # --- Podgląd polecenia ---
        lay.addWidget(QLabel("<b>Polecenie (buduje się automatycznie):</b>"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        self.preview.setFont(f)
        self.preview.setMaximumHeight(90)
        lay.addWidget(self.preview)

        btns = QHBoxLayout()
        b_copy = QPushButton("Kopiuj")
        b_copy.clicked.connect(lambda: QApplication.clipboard().setText(self.preview.toPlainText()))
        b_edit = QPushButton("Otwórz w edytorze poleceń")
        b_edit.clicked.connect(self._to_editor)
        b_queue = QPushButton("Dodaj do kolejki")
        b_queue.clicked.connect(self._to_queue)
        b_run = QPushButton("Uruchom")
        b_run.setDefault(True)
        b_run.clicked.connect(self._run)
        b_close = QPushButton("Zamknij")
        b_close.clicked.connect(self.close)
        btns.addWidget(b_copy)
        btns.addWidget(b_edit)
        btns.addStretch()
        btns.addWidget(b_queue)
        btns.addWidget(b_run)
        btns.addWidget(b_close)
        lay.addLayout(btns)

    # ------------------------------------------------------------------
    def _inputs(self) -> list:
        return [self.in_list.item(i).text() for i in range(self.in_list.count())]

    def _add_inputs(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Pliki wejściowe", "", "Wszystkie (*)")
        for p in paths:
            self.in_list.addItem(p)
        if paths and not self.out_edit.text():
            base, _ext = os.path.splitext(paths[0])
            self.out_edit.setText(base + "_wynik.mp4")
        self.update_preview()

    def _del_input(self):
        r = self.in_list.currentRow()
        if r >= 0:
            self.in_list.takeItem(r)
            self.update_preview()

    def _choose_output(self):
        p, _ = QFileDialog.getSaveFileName(self, "Plik wyjściowy", self.out_edit.text(),
                                           "Wszystkie (*)")
        if p:
            self.out_edit.setText(p)

    def _current_muxer(self) -> str:
        name = self.mux_combo.currentData()
        if name:
            return name
        txt = self.mux_combo.currentText()
        if txt and not txt.startswith("automatycznie"):
            return txt.split(" ")[0]
        ext = os.path.splitext(self.out_edit.text())[1].lower().lstrip(".")
        return EXT_TO_MUXER.get(ext, ext)

    def _output_changed(self, *args):
        self._muxer_changed()

    def _muxer_changed(self, *args):
        name = self._current_muxer()
        if getattr(self, "_shown_muxer", None) == name:
            self.update_preview()
            return
        self._shown_muxer = name
        specs = self.caps.muxer_options(name) if name else []
        self.mux_form = OptionsForm(specs, empty_text="Ten kontener nie ma własnych opcji.")
        self.mux_form.changed.connect(self.update_preview)
        self.mux_tabs.removeTab(0)
        self.mux_tabs.insertTab(0, self.mux_form, f"Opcje kontenera {name or ''} ({len(specs)})")
        self.mux_tabs.setCurrentIndex(0)
        self.update_preview()

    # ------------------------------------------------------------------
    def build_command(self) -> list:
        cmd = [self.ffmpeg, "-hide_banner"]
        cmd.append("-y" if self.chk_overwrite.isChecked() else "-n")

        g_in, g_out = [], []
        for name, val, place in self.global_form.values():
            part = [f"-{name}"] + ([val] if val else [])
            if place == PLACE_GLOBAL:
                cmd += part
            elif place == PLACE_INPUT:
                g_in += part
            else:
                g_out += part

        inputs = self._inputs() or ["WEJŚCIE"]
        for idx, inp in enumerate(inputs):
            if idx == 0:
                hw = self.hw_combo.currentData()
                if hw:
                    cmd += ["-hwaccel", hw]
                    if self.hw_dev.text().strip():
                        cmd += ["-hwaccel_device", self.hw_dev.text().strip()]
                    if self.hw_fmt.text().strip():
                        cmd += ["-hwaccel_output_format", self.hw_fmt.text().strip()]
                for name, val in self.in_form.values():
                    cmd += [f"-{name}"] + ([val] if val else [])
                cmd += g_in
                cmd += self.extra_in.text().split()
            cmd += ["-i", inp]

        vf, af, fc = self.tab_f.chains()
        if fc:
            cmd += ["-filter_complex", fc]

        cmd += self.tab_v.args()
        if vf and not fc:
            cmd += ["-vf", vf]
        cmd += self.tab_a.args()
        if af and not fc:
            cmd += ["-af", af]
        cmd += self.tab_s.args()

        if self.mux_form:
            for name, val in self.mux_form.values():
                cmd += [f"-{name}"] + ([val] if val else [])
        for name, val in self.mux_generic.values():
            cmd += [f"-{name}"] + ([val] if val else [])
        if self.mux_combo.currentData():
            cmd += ["-f", self.mux_combo.currentData()]
        cmd += g_out
        cmd += self.extra_out.text().split()
        cmd.append(self.out_edit.text().strip() or "WYJŚCIE")
        return cmd

    def update_preview(self, *args):
        if not getattr(self, "_ready", False):
            return
        self.preview.setPlainText(format_command(self.build_command()))

    def _check_ready(self) -> bool:
        if not self._inputs():
            QMessageBox.warning(self, "Brak pliku", "Dodaj plik wejściowy.")
            return False
        if not self.out_edit.text().strip():
            QMessageBox.warning(self, "Brak pliku", "Podaj plik wyjściowy.")
            return False
        return True

    def _run(self):
        if self._check_ready():
            self.main.start_ffmpeg(self.build_command())

    def _to_queue(self):
        if self._check_ready():
            cmd = self.build_command()
            self.main.add_command_to_queue(os.path.basename(self.out_edit.text()), cmd)

    def _to_editor(self):
        from dialogs.command_editor import CommandEditorDialog
        dlg = CommandEditorDialog(self, self.ffmpeg, "ffprobe")
        dlg.edit.setPlainText(self.preview.toPlainText())
        dlg.exec_()
