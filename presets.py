# Presety jakości, rozdzielczości, FPS i kodeków.
# Używane w oknie konwersji. Kodery, których nie ma w zainstalowanym FFmpeg,
# są automatycznie ukrywane (patrz dialogs/convert.py).

QUALITY_PRESETS = {
    "Bezstratny (CRF 0)":       {"crf": "0",  "preset": "veryslow"},
    "Bardzo wysoka (CRF 15)":   {"crf": "15", "preset": "slow"},
    "Wysoka (CRF 18)":          {"crf": "18", "preset": "medium"},
    "Standardowa (CRF 23)":     {"crf": "23", "preset": "medium"},
    "Niska (CRF 28)":           {"crf": "28", "preset": "fast"},
    "Bardzo niska (CRF 32)":    {"crf": "32", "preset": "veryfast"},
}

RESOLUTION_PRESETS = {
    "Bez zmiany":       None,
    "3840x2160 (4K)":   "3840:2160",
    "2560x1440 (2K)":   "2560:1440",
    "1920x1080 (FHD)":  "1920:1080",
    "1280x720 (HD)":    "1280:720",
    "854x480 (SD)":     "854:480",
    "640x360 (360p)":   "640:360",
    "320x240 (240p)":   "320:240",
}

FPS_PRESETS = {
    "Bez zmiany": None,
    "120 fps": 120, "60 fps": 60, "50 fps": 50, "30 fps": 30, "29.97 fps": "30000/1001",
    "25 fps": 25, "24 fps": 24, "23.976 fps": "24000/1001", "15 fps": 15, "10 fps": 10,
}

VIDEO_CODECS = {
    "H.264 (libx264)":                  "libx264",
    "H.265 / HEVC (libx265)":           "libx265",
    "AV1 (libsvtav1 — szybki)":         "libsvtav1",
    "AV1 (libaom-av1)":                 "libaom-av1",
    "VP9 (libvpx-vp9)":                 "libvpx-vp9",
    "H.266 / VVC (libvvenc)":           "libvvenc",
    "H.264 — NVIDIA (h264_nvenc)":      "h264_nvenc",
    "H.265 — NVIDIA (hevc_nvenc)":      "hevc_nvenc",
    "AV1 — NVIDIA (av1_nvenc)":         "av1_nvenc",
    "H.264 — Intel (h264_qsv)":         "h264_qsv",
    "H.265 — Intel (hevc_qsv)":         "hevc_qsv",
    "AV1 — Intel (av1_qsv)":            "av1_qsv",
    "H.264 — AMD (h264_amf)":           "h264_amf",
    "H.265 — AMD (hevc_amf)":           "hevc_amf",
    "AV1 — AMD (av1_amf)":              "av1_amf",
    "ProRes (prores_ks)":               "prores_ks",
    "MPEG-4 (mpeg4)":                   "mpeg4",
    "MPEG-2 (mpeg2video)":              "mpeg2video",
    "WMV 2 (wmv2)":                     "wmv2",
    "GIF (gif)":                        "gif",
    "Kopiuj (bez rekompresji)":         "copy",
}

AUDIO_CODECS = {
    "AAC":                  "aac",
    "MP3 (libmp3lame)":     "libmp3lame",
    "Opus (libopus)":       "libopus",
    "Vorbis (libvorbis)":   "libvorbis",
    "AC-3 (ac3)":           "ac3",
    "E-AC-3 (eac3)":        "eac3",
    "FLAC (bezstratny)":    "flac",
    "ALAC (bezstratny)":    "alac",
    "PCM 16-bit (WAV)":     "pcm_s16le",
    "WMA v2 (wmav2)":       "wmav2",
    "Kopiuj":               "copy",
    "Brak audio":           None,
}

AUDIO_BITRATES = {
    "Bez zmiany": None, "96 kbps": "96k", "128 kbps": "128k",
    "192 kbps": "192k", "256 kbps": "256k", "320 kbps": "320k",
}

# Kodery, które nie przyjmują -b:a (bezstratne / PCM).
LOSSLESS_AUDIO = {"flac", "alac", "pcm_s16le", "copy"}


# Przeliczenie nazw presetów x264 na odpowiedniki innych koderów.
_SVT_PRESET = {"veryslow": "2", "slower": "4", "slow": "5", "medium": "7",
               "fast": "9", "faster": "10", "veryfast": "11", "ultrafast": "12"}
_AOM_CPU = {"veryslow": "1", "slower": "2", "slow": "3", "medium": "4",
            "fast": "5", "faster": "6", "veryfast": "7", "ultrafast": "8"}
_NVENC_PRESET = {"veryslow": "p7", "slower": "p6", "slow": "p6", "medium": "p4",
                 "fast": "p3", "faster": "p2", "veryfast": "p1", "ultrafast": "p1"}
_AMF_QUALITY = {"veryslow": "quality", "slower": "quality", "slow": "quality",
                "medium": "balanced", "fast": "speed", "faster": "speed",
                "veryfast": "speed", "ultrafast": "speed"}
_VVENC_PRESET = {"veryslow": "slower", "slower": "slower", "slow": "slow",
                 "medium": "medium", "fast": "fast", "faster": "faster",
                 "veryfast": "faster", "ultrafast": "faster"}


def quality_args(vcodec: str, crf: str, preset: str) -> list:
    """
    Zwraca argumenty jakości właściwe dla danego kodera.
    Każdy koder w FFmpeg ma inną skalę i inne nazwy opcji, więc wspólny
    „CRF + preset” trzeba przetłumaczyć.
    """
    c = int(crf)
    if vcodec in ("libx264", "libx265"):
        return ["-crf", crf, "-preset", preset]
    if vcodec == "libvvenc":
        return ["-qp", str(min(63, c + 9)), "-preset", _VVENC_PRESET.get(preset, "medium")]
    if vcodec == "libsvtav1":
        # Skala AV1 (0–63) jest „szersza” niż x264 — CRF 23 ≈ 32.
        return ["-crf", str(min(63, max(1, round(c * 1.4)))),
                "-preset", _SVT_PRESET.get(preset, "7")]
    if vcodec == "libaom-av1":
        return ["-crf", str(min(63, max(0, round(c * 1.4)))), "-b:v", "0",
                "-cpu-used", _AOM_CPU.get(preset, "4"), "-row-mt", "1"]
    if vcodec == "libvpx-vp9":
        if c == 0:
            return ["-lossless", "1"]
        return ["-crf", str(min(63, round(c * 1.4))), "-b:v", "0",
                "-deadline", "good", "-cpu-used", "2", "-row-mt", "1"]
    if vcodec.endswith("_nvenc"):
        return ["-preset", _NVENC_PRESET.get(preset, "p4"), "-rc", "vbr",
                "-cq", str(max(1, c)), "-b:v", "0"]
    if vcodec.endswith("_qsv"):
        return ["-global_quality", str(max(1, c)), "-preset", preset
                if preset in ("veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow")
                else "medium"]
    if vcodec.endswith("_amf"):
        q = str(max(0, c))
        return ["-rc", "cqp", "-qp_i", q, "-qp_p", q,
                "-quality", _AMF_QUALITY.get(preset, "balanced")]
    if vcodec == "prores_ks":
        # 0=proxy 1=lt 2=standard 3=hq
        prof = "3" if c <= 15 else "2" if c <= 23 else "1" if c <= 28 else "0"
        return ["-profile:v", prof]
    if vcodec in ("mpeg4", "mpeg2video", "wmv2", "msmpeg4", "flv", "mjpeg"):
        # Stała jakość -q:v (1 = najlepsza, 31 = najgorsza).
        q = 1 if c == 0 else max(1, min(31, round(c / 5)))
        return ["-q:v", str(q)]
    return []
