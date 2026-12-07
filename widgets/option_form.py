# Automatycznie generowany formularz opcji FFmpeg (koder, filtr, kontener, opcje ogólne).
#
# Każda opcja to wiersz: [✓ nazwa] [pole wartości] [miejsce]  opis.
# Zaznaczenie pola lub wpisanie wartości dodaje opcję do polecenia.

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLineEdit, QCheckBox,
    QComboBox, QLabel, QScrollArea, QSizePolicy
)
from PyQt5.QtCore import Qt, pyqtSignal

from ffmpeg_caps import OptSpec


# Miejsce opcji w poleceniu (dla opcji ogólnych).
PLACE_GLOBAL = "globalna"
PLACE_INPUT = "wejście"
PLACE_OUTPUT = "wyjście"

# Opcje ogólne, które zwykle podaje się przed plikiem wejściowym.
INPUT_SIDE_OPTIONS = {
    "hwaccel", "hwaccel_device", "hwaccel_output_format", "re", "readrate",
    "readrate_initial_burst", "stream_loop", "itsoffset", "itsscale", "sseof",
    "thread_queue_size", "accurate_seek", "seek_timestamp", "find_stream_info",
    "guess_layout_max", "autorotate", "display_rotation", "display_hflip",
    "display_vflip", "copyts", "start_at_zero", "dump_attachment",
}


def _tooltip(spec: OptSpec) -> str:
    parts = [f"<b>{spec.name}</b> &lt;{spec.type}&gt;"]
    if spec.help:
        parts.append(spec.help)
    if spec.default:
        parts.append(f"Domyślnie: {spec.default}")
    if spec.min or spec.max:
        parts.append(f"Zakres: {spec.min} … {spec.max}")
    if spec.consts:
        rows = []
        for c in spec.consts[:40]:
            val = f" = {c.value}" if c.value else ""
            hlp = f" — {c.help}" if c.help else ""
            rows.append(f"• {c.name}{val}{hlp}")
        parts.append("Dozwolone wartości:<br>" + "<br>".join(rows))
    return "<br>".join(parts)


class _Row:
    """Jeden wiersz formularza."""

    def __init__(self, spec: OptSpec, placement: bool, default_place: str):
        self.spec = spec
        self.chk = QCheckBox(spec.name)
        self.chk.setToolTip(_tooltip(spec))

        if spec.consts or spec.type == "boolean":
            self.edit = QComboBox()
            self.edit.setEditable(True)
            self.edit.setInsertPolicy(QComboBox.NoInsert)
            items = [c.name for c in spec.consts]
            if spec.type == "boolean" and not items:
                items = ["true", "false"]
            self.edit.addItem("")
            self.edit.addItems(items)
            if spec.type == "flags":
                self.edit.lineEdit().setPlaceholderText("np. +flaga1+flaga2")
            elif spec.default:
                self.edit.lineEdit().setPlaceholderText(f"domyślnie: {spec.default}")
        else:
            self.edit = QLineEdit()
            ph = spec.default or spec.type or ""
            if spec.min or spec.max:
                ph = f"{ph}  ({spec.min}…{spec.max})" if ph else f"{spec.min}…{spec.max}"
            self.edit.setPlaceholderText(ph)
        self.edit.setToolTip(_tooltip(spec))
        self.edit.setMinimumWidth(160)

        self.place = None
        if placement:
            self.place = QComboBox()
            self.place.addItems([PLACE_GLOBAL, PLACE_INPUT, PLACE_OUTPUT])
            self.place.setCurrentText(default_place)

        txt = spec.help + ("  [przestarzała]" if spec.deprecated else "")
        self.lbl = QLabel(txt)
        self.lbl.setWordWrap(True)
        self.lbl.setStyleSheet("color: gray;")
        self.lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def text(self) -> str:
        if isinstance(self.edit, QComboBox):
            return self.edit.currentText().strip()
        return self.edit.text().strip()

    def set_text(self, value: str):
        if isinstance(self.edit, QComboBox):
            self.edit.setEditText(value)
        else:
            self.edit.setText(value)

    def widgets(self):
        w = [self.chk, self.edit]
        if self.place:
            w.append(self.place)
        w.append(self.lbl)
        return w

    def set_visible(self, v: bool):
        for w in self.widgets():
            w.setVisible(v)


class OptionsForm(QWidget):
    """Formularz opcji z wyszukiwarką. Sygnał 'changed' po każdej zmianie."""
    changed = pyqtSignal()

    def __init__(self, specs: list, placement: bool = False,
                 empty_text: str = "(brak dodatkowych opcji)", parent=None):
        super().__init__(parent)
        self.rows = []
        self.placement = placement
        self._building = True

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Szukaj opcji (nazwa lub opis)…")
        self.search.textChanged.connect(self._filter)
        self.chk_only = QCheckBox("Tylko wybrane")
        self.chk_only.toggled.connect(self._filter)
        self.chk_depr = QCheckBox("Pokaż przestarzałe")
        self.chk_depr.toggled.connect(self._filter)
        top.addWidget(self.search, 1)
        top.addWidget(self.chk_only)
        top.addWidget(self.chk_depr)
        lay.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        self.grid = QGridLayout(inner)
        self.grid.setAlignment(Qt.AlignTop)
        self.grid.setColumnStretch(3 if placement else 2, 1)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        if not specs:
            self.grid.addWidget(QLabel(empty_text), 0, 0)

        last_section = None
        r = 0
        for spec in specs:
            if spec.section and spec.section != last_section and len({s.section for s in specs}) > 1:
                hdr = QLabel(f"<b>{spec.section}</b>")
                self.grid.addWidget(hdr, r, 0, 1, 4)
                r += 1
                last_section = spec.section
            default_place = PLACE_OUTPUT
            if placement:
                sec = spec.section.lower()
                if "global" in sec:
                    default_place = PLACE_GLOBAL
                elif spec.name in INPUT_SIDE_OPTIONS:
                    default_place = PLACE_INPUT
            row = _Row(spec, placement, default_place)
            for c, w in enumerate(row.widgets()):
                self.grid.addWidget(w, r, c)
            row.chk.toggled.connect(self._emit)
            if isinstance(row.edit, QComboBox):
                row.edit.editTextChanged.connect(lambda _t, rw=row: self._on_edit(rw))
            else:
                row.edit.textChanged.connect(lambda _t, rw=row: self._on_edit(rw))
            if row.place:
                row.place.currentIndexChanged.connect(self._emit)
            self.rows.append(row)
            r += 1

        self._building = False
        self._filter()

    def _on_edit(self, row: _Row):
        if self._building:
            return
        # Wpisanie wartości automatycznie zaznacza opcję.
        if row.text() and not row.chk.isChecked():
            row.chk.blockSignals(True)
            row.chk.setChecked(True)
            row.chk.blockSignals(False)
        self._emit()

    def _emit(self, *args):
        if not self._building:
            self.changed.emit()

    def _filter(self, *args):
        q = self.search.text().strip().lower()
        only = self.chk_only.isChecked()
        depr = self.chk_depr.isChecked()
        for row in self.rows:
            vis = True
            if q and q not in row.spec.name.lower() and q not in row.spec.help.lower():
                vis = False
            if only and not row.chk.isChecked():
                vis = False
            if row.spec.deprecated and not depr and not row.chk.isChecked():
                vis = False
            row.set_visible(vis)

    # --- API ---
    def values(self) -> list:
        """Lista (nazwa, wartość[, miejsce]) zaznaczonych opcji."""
        out = []
        for row in self.rows:
            if not row.chk.isChecked():
                continue
            if self.placement:
                out.append((row.spec.name, row.text(), row.place.currentText()))
            else:
                out.append((row.spec.name, row.text()))
        return out

    def values_dict(self) -> dict:
        return {v[0]: v[1] for v in self.values()}

    def set_values(self, values: dict):
        self._building = True
        for row in self.rows:
            if row.spec.name in values:
                row.set_text(values[row.spec.name])
                row.chk.setChecked(True)
        self._building = False
        self._filter()

    def clear_values(self):
        self._building = True
        for row in self.rows:
            row.chk.setChecked(False)
            row.set_text("")
        self._building = False
        self.changed.emit()
