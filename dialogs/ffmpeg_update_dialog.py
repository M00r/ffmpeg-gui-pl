# Okno aktualizacji samego FFmpeg (ffmpeg.exe, ffprobe.exe, ffplay.exe).

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QFileDialog, QProgressBar, QCheckBox, QMessageBox, QApplication
)
from PyQt5.QtCore import Qt

from config import load_config, save_config
from ffmpeg_caps import FFmpegCaps
from ffmpeg_update import (
    find_latest_release, FFmpegDownloadWorker, default_install_dir, add_to_user_path
)


class FFmpegUpdateDialog(QDialog):
    def __init__(self, parent=None, ffmpeg_path: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Aktualizacja FFmpeg")
        self.setMinimumWidth(640)
        self.ffmpeg_path = ffmpeg_path
        self.release = None
        self.worker = None
        self.result = None

        lay = QVBoxLayout(self)
        cur = FFmpegCaps.get(ffmpeg_path).version_line() if ffmpeg_path else "brak"
        self.lbl_cur = QLabel(f"<b>Zainstalowany:</b> {cur}<br><b>Ścieżka:</b> {ffmpeg_path or '—'}")
        self.lbl_cur.setWordWrap(True)
        lay.addWidget(self.lbl_cur)

        self.lbl_new = QLabel("<b>Najnowsza wersja:</b> sprawdzanie…")
        lay.addWidget(self.lbl_new)

        row = QHBoxLayout()
        row.addWidget(QLabel("Zainstaluj do:"))
        self.edit_dir = QLineEdit(str(default_install_dir()))
        row.addWidget(self.edit_dir, 1)
        b = QPushButton("Wybierz…")
        b.clicked.connect(self._choose_dir)
        row.addWidget(b)
        lay.addLayout(row)

        self.chk_path = QCheckBox("Dodaj też do zmiennej PATH użytkownika "
                                  "(wtedy nowy ffmpeg działa też w wierszu poleceń)")
        lay.addWidget(self.chk_path)

        note = QLabel("<i>Pobierana jest kompilacja „full” dla Windows 64-bit z gyan.dev "
                      "(zapasowo BtbN) — obie są polecane na ffmpeg.org. Program po instalacji "
                      "sam ustawi ścieżki do ffmpeg, ffprobe i ffplay.</i>")
        note.setWordWrap(True)
        lay.addWidget(note)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.lbl_status = QLabel("")
        lay.addWidget(self.bar)
        lay.addWidget(self.lbl_status)

        btns = QHBoxLayout()
        self.btn_go = QPushButton("Pobierz i zainstaluj")
        self.btn_go.setEnabled(False)
        self.btn_go.clicked.connect(self._start)
        self.btn_close = QPushButton("Zamknij")
        self.btn_close.clicked.connect(self._close)
        btns.addStretch()
        btns.addWidget(self.btn_go)
        btns.addWidget(self.btn_close)
        lay.addLayout(btns)

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.release = find_latest_release()
            self.lbl_new.setText(
                f"<b>Najnowsza wersja:</b> FFmpeg {self.release['version']} "
                f"({self.release['source']}, {self.release['size'] // 1048576} MB)")
            self.btn_go.setEnabled(True)
        except Exception as e:
            self.lbl_new.setText(f"<b>Najnowsza wersja:</b> nie udało się sprawdzić ({e})")
        finally:
            QApplication.restoreOverrideCursor()

    def _choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Katalog instalacji FFmpeg", self.edit_dir.text())
        if d:
            self.edit_dir.setText(d)

    def _start(self):
        if not self.release:
            return
        self.btn_go.setEnabled(False)
        self.worker = FFmpegDownloadWorker(self.release, self.edit_dir.text().strip())
        self.worker.progress.connect(self._progress)
        self.worker.done.connect(self._done)
        self.worker.error.connect(self._error)
        self.worker.start()

    def _progress(self, pct, text):
        self.bar.setValue(pct)
        self.lbl_status.setText(text)

    def _done(self, info: dict):
        cfg = load_config()
        cfg["ffmpeg_path"] = info["ffmpeg"]
        cfg["ffprobe_path"] = info["ffprobe"]
        cfg["ffplay_path"] = info["ffplay"]
        save_config(cfg)
        FFmpegCaps.invalidate()
        self.result = info
        msg = f"Zainstalowano FFmpeg {info['version']} w:\n{info['bin_dir']}"
        if self.chk_path.isChecked():
            try:
                add_to_user_path(info["bin_dir"])
                msg += "\n\nDodano do PATH (zadziała w nowo otwartych oknach konsoli)."
            except Exception as e:
                msg += f"\n\nNie udało się dodać do PATH: {e}"
        QMessageBox.information(self, "Gotowe", msg)
        self.accept()

    def _error(self, msg):
        self.btn_go.setEnabled(True)
        self.lbl_status.setText("Błąd: " + msg)
        QMessageBox.warning(self, "Błąd aktualizacji", msg)

    def _close(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(3000)
        self.reject()
