

from io import BytesIO
import json
import os
import subprocess

import imageio_ffmpeg
import numpy as np
from pydub import AudioSegment
from pathlib import Path
# --------------------------------------------------------------------------- #
# Reference sound (all levels copy its tone and loudness)
# --------------------------------------------------------------------------- #
REFERENCE_PATH = "chaos_bg.mp3"            # the sound the levels should be based on
REFERENCE_PROFILE_CACHE = "chaos_bg_profile.json"
REFERENCE_SKIP_SECONDS = 4.0               # first ~3.8 s of the reference is not hymn audio
PROFILE_FREQS = np.geomspace(50, 16000, 96)

# --------------------------------------------------------------------------- #
# HIGH
# --------------------------------------------------------------------------- #
HIGH_PITCH_FACTOR = 3                      # pitch up + speed up together (1.0 = unchanged)
HIGH_TEMPO_FACTOR = 1.5                    # extra speed without changing pitch
HIGH_NOISE_REL_DB = -14.0                  # hiss level relative to the voice
HIGH_NOISE_SLOPE = 0.7                     # noise ~ 1/f^0.7 amplitude (tilted, not white)
HIGH_TARGET_RMS = 0.132                    # overall loudness
HIGH_SMEAR_MS = 180                        # time-smear, words hard to understand (0 = off)
HIGH_PHASE_JITTER = 1                      # 0..1, random phase = mushy choir-like texture
HIGH_MAX_EQ_DB = 15.0                      # limit on spectral-matching boost/cut

# --------------------------------------------------------------------------- #
# MEDIUM
# --------------------------------------------------------------------------- #
MEDIUM_PITCH_FACTOR = 2.0
MEDIUM_TEMPO_FACTOR = 1.5
MEDIUM_NOISE_REL_DB = -17.0
MEDIUM_NOISE_SLOPE = 0.7
MEDIUM_TARGET_RMS = 0.132
MEDIUM_SMEAR_MS = 150
MEDIUM_PHASE_JITTER = 0.7
MEDIUM_MAX_EQ_DB = 15.0

# --------------------------------------------------------------------------- #
# LOW
# --------------------------------------------------------------------------- #
LOW_PITCH_FACTOR = 1.5
LOW_TEMPO_FACTOR = 1.0
LOW_NOISE_REL_DB = -20.0
LOW_NOISE_SLOPE = 0.7
LOW_TARGET_RMS = 0.132
LOW_SMEAR_MS = 100
LOW_PHASE_JITTER = 0.4
LOW_MAX_EQ_DB = 15.0

DIFFICULTY_SETTINGS = {
    "Low": {
        "pitch": LOW_PITCH_FACTOR, "tempo": LOW_TEMPO_FACTOR,
        "noise_db": LOW_NOISE_REL_DB, "noise_slope": LOW_NOISE_SLOPE,
        "rms": LOW_TARGET_RMS, "smear_ms": LOW_SMEAR_MS,
        "jitter": LOW_PHASE_JITTER, "max_eq_db": LOW_MAX_EQ_DB,
    },
    "Medium": {
        "pitch": MEDIUM_PITCH_FACTOR, "tempo": MEDIUM_TEMPO_FACTOR,
        "noise_db": MEDIUM_NOISE_REL_DB, "noise_slope": MEDIUM_NOISE_SLOPE,
        "rms": MEDIUM_TARGET_RMS, "smear_ms": MEDIUM_SMEAR_MS,
        "jitter": MEDIUM_PHASE_JITTER, "max_eq_db": MEDIUM_MAX_EQ_DB,
    },
    "High": {
        "pitch": HIGH_PITCH_FACTOR, "tempo": HIGH_TEMPO_FACTOR,
        "noise_db": HIGH_NOISE_REL_DB, "noise_slope": HIGH_NOISE_SLOPE,
        "rms": HIGH_TARGET_RMS, "smear_ms": HIGH_SMEAR_MS,
        "jitter": HIGH_PHASE_JITTER, "max_eq_db": HIGH_MAX_EQ_DB,
    },
}


def load_audio_safely(input_path: str) -> AudioSegment:
    """Loads an audio file using bundled FFmpeg via subprocess."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    process = subprocess.Popen(
        [ffmpeg_exe, "-i", input_path, "-f", "wav", "pipe:1"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = process.communicate()
    if process.returncode != 0:
        raise RuntimeError(f"FFmpeg load failed: {stderr.decode('utf-8', errors='ignore')}")
    return AudioSegment.from_wav(BytesIO(stdout))


def save_audio_safely(audio: AudioSegment, output_path: str) -> None:
    """Exports an unmodified AudioSegment to MP3 via bundled FFmpeg."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    wav_io = BytesIO()
    audio.export(wav_io, format="wav")
    wav_bytes = wav_io.getvalue()

    process = subprocess.Popen(
        [
            ffmpeg_exe, "-y", "-i", "pipe:0",
            "-codec:a", "libmp3lame", "-b:a", "192k", output_path,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = process.communicate(input=wav_bytes)
    if process.returncode != 0:
        raise RuntimeError(f"FFmpeg export failed: {stderr.decode('utf-8', errors='ignore')}")


AudioSegment.converter = imageio_ffmpeg.get_ffmpeg_exe()


# --------------------------------------------------------------------------- #
# Difficulty processing: speed/pitch, word smear, tone matching, noise, loudness
# --------------------------------------------------------------------------- #
def _ffmpeg_to_float(source, af: str, sr: int = 44100) -> np.ndarray:
    """Decodes a file path (str) or wav bytes through ffmpeg (optional filter) -> mono float samples."""
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", source if isinstance(source, str) else "pipe:0", "-vn"]
    if af:
        cmd += ["-af", af]
    cmd += ["-ac", "1", "-ar", str(sr), "-f", "f32le", "pipe:1"]
    p = subprocess.run(
        cmd,
        input=None if isinstance(source, str) else source,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if p.returncode != 0:
        raise RuntimeError(f"FFmpeg failed: {p.stderr.decode('utf-8', errors='ignore')}")
    return np.frombuffer(p.stdout, dtype=np.float32).astype(np.float64)


def _band_profile_db(x: np.ndarray, sr: int = 44100) -> np.ndarray:
    """Long-term average power spectrum, resampled onto PROFILE_FREQS, in dB."""
    n = 4096
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    win = np.hanning(n)
    hop = n // 2
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    power = (np.abs(np.fft.rfft(frames * win, axis=1)) ** 2).mean(axis=0)
    freqs = np.fft.rfftfreq(n, 1 / sr)
    edges = np.sqrt(PROFILE_FREQS[:-1] * PROFILE_FREQS[1:])
    edges = np.concatenate(([PROFILE_FREQS[0] / 1.1], edges, [PROFILE_FREQS[-1] * 1.1]))
    out = np.empty(len(PROFILE_FREQS))
    for i in range(len(PROFILE_FREQS)):
        m = (freqs >= edges[i]) & (freqs < edges[i + 1])
        out[i] = power[m].mean() if m.any() else power[np.argmin(abs(freqs - PROFILE_FREQS[i]))]
    return 10 * np.log10(out + 1e-20)


_REFERENCE_PROFILE = None


def get_reference_profile() -> np.ndarray:
    """Spectrum of chaos_bg.mp3 (cached in memory and in a small JSON file)."""
    global _REFERENCE_PROFILE
    if _REFERENCE_PROFILE is not None:
        return _REFERENCE_PROFILE
    if os.path.exists(REFERENCE_PROFILE_CACHE):
        with open(REFERENCE_PROFILE_CACHE, "r", encoding="utf-8") as f:
            _REFERENCE_PROFILE = np.array(json.load(f))
        return _REFERENCE_PROFILE
    if not os.path.exists(REFERENCE_PATH):
        raise FileNotFoundError(f"Reference sound '{REFERENCE_PATH}' not found next to the script.")
    # pass the path (not a pipe): chaos_bg.mp3 is really an MP4 video and needs seeking
    x = _ffmpeg_to_float(REFERENCE_PATH, "")
    x = x[int(REFERENCE_SKIP_SECONDS * 44100):]
    if len(x) < 44100 * 5 or np.abs(x).max() < 1e-4:
        raise RuntimeError(f"Could not read audio from '{REFERENCE_PATH}'.")
    prof = _band_profile_db(x)
    with open(REFERENCE_PROFILE_CACHE, "w", encoding="utf-8") as f:
        json.dump(prof.tolist(), f)
    _REFERENCE_PROFILE = prof
    return prof


def _smooth_time(m: np.ndarray, k: int) -> np.ndarray:
    """Triangular moving average along the time axis (axis 0), width ~k frames."""
    half = max(1, k // 2)
    for _ in range(2):
        pad = np.pad(m, ((half + 1, half), (0, 0)), mode="edge")
        c = np.cumsum(pad, axis=0, dtype=np.float64)
        m = ((c[2 * half + 1:] - c[: -(2 * half + 1)]) / (2 * half + 1)).astype(np.float32)
    return m


def _smear_words(
    x: np.ndarray, smear_ms: float, jitter: float, sr: int = 44100, n: int = 4096, hop: int = 1024
) -> np.ndarray:
    """Blurs fast spectral changes (consonants, word edges) but keeps pitch/harmonics,
    so the voice is still there but the words become unclear."""
    if smear_ms <= 0 and jitter <= 0:
        return x
    win = np.hanning(n)
    padded = np.pad(x, (n, n + hop))
    frames = np.lib.stride_tricks.sliding_window_view(padded, n)[::hop]
    spec = np.fft.rfft(frames * win, axis=1).astype(np.complex64)
    mag, phase = np.abs(spec), np.angle(spec)
    if smear_ms > 0:
        mag = _smooth_time(mag, int(round(smear_ms / 1000 * sr / hop)))
    rng = np.random.default_rng(99)
    phase = phase + rng.uniform(-np.pi, np.pi, phase.shape).astype(np.float32) * jitter
    out_frames = np.fft.irfft(mag * np.exp(1j * phase), n=n, axis=1) * win
    out = np.zeros(hop * (len(out_frames) - 1) + n)
    norm = np.zeros_like(out)
    for i, fr in enumerate(out_frames):
        out[i * hop: i * hop + n] += fr
        norm[i * hop: i * hop + n] += win ** 2
    out /= np.maximum(norm, 1e-8)
    return out[n: n + len(x)]


def _spectral_match(x: np.ndarray, ref_db: np.ndarray, max_eq_db: float, sr: int = 44100) -> np.ndarray:
    """Zero-phase EQ so x's average spectrum follows the reference's."""
    gain_db = ref_db - _band_profile_db(x, sr)
    gain_db -= np.median(gain_db)
    gain_db = np.clip(gain_db, -max_eq_db, max_eq_db)
    gain_db = np.convolve(np.pad(gain_db, 1, mode="edge"), np.ones(3) / 3, mode="valid")

    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / sr)
    g = 10 ** (np.interp(np.log(np.maximum(freqs, 1.0)), np.log(PROFILE_FREQS), gain_db) / 20)
    # the reference has no content above ~15 kHz: taper to zero between 14 and 16 kHz
    g *= np.clip((16000 - freqs) / 2000, 0, 1)
    g[freqs < 40] *= freqs[freqs < 40] / 40
    return np.fft.irfft(spec * g, n=len(x))


def _tilted_noise(n: int, slope: float, rng: np.random.Generator) -> np.ndarray:
    spec = np.fft.rfft(rng.standard_normal(n))
    freqs = np.fft.rfftfreq(n, 1 / 44100)
    spec *= 1 / np.maximum(freqs, 20.0) ** slope
    spec[freqs > 15000] = 0
    noise = np.fft.irfft(spec, n=n)
    return noise / (noise.std() + 1e-12)


def save_difficulty_audio(audio: AudioSegment, output_path: str, difficulty: str) -> None:
    """Builds the Low / Medium / High track from the settings at the top of the file."""
    if difficulty not in DIFFICULTY_SETTINGS:
        raise ValueError(f"Unknown difficulty: {difficulty}")
    cfg = DIFFICULTY_SETTINGS[difficulty]
    sr = 44100

    wav_io = BytesIO()
    audio.export(wav_io, format="wav")

    # 1) pitch + speed, mono float samples
    af = (
        f"asetrate={audio.frame_rate}*{cfg['pitch']},aresample={sr},"
        f"atempo={cfg['tempo']}"
    )
    x = _ffmpeg_to_float(wav_io.getvalue(), af, sr)

    # 2) smear the words so they are hard to understand
    x = _smear_words(x, cfg["smear_ms"], cfg["jitter"], sr)

    # 3) match the reference's tonal balance
    x = _spectral_match(x, get_reference_profile(), cfg["max_eq_db"], sr)

    # 4) add low-level tilted noise relative to the voice
    rng = np.random.default_rng(1234)
    noise_gain = x.std() * 10 ** (cfg["noise_db"] / 20)
    x = x + _tilted_noise(len(x), cfg["noise_slope"], rng) * noise_gain

    # 5) match loudness, soft-limit peaks (untouched below 0.7)
    x *= cfg["rms"] / (x.std() + 1e-12)
    knee = 0.7
    over = np.abs(x) > knee
    x[over] = np.sign(x[over]) * (knee + (1 - knee) * np.tanh((np.abs(x[over]) - knee) / (1 - knee)))
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()

    # 6) encode to MP3 (mono source duplicated to both channels)
    if os.path.exists(output_path):
        os.remove(output_path)
    p = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-v", "error",
            "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0",
            "-af", "pan=stereo|c0=c0|c1=c0", "-codec:a", "libmp3lame", "-b:a", "192k", output_path,
        ],
        input=pcm, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if p.returncode != 0:
        raise RuntimeError(
            f"FFmpeg {difficulty} encode failed for {output_path}: "
            f"{p.stderr.decode('utf-8', errors='ignore')}"
        )


def process_hymns_batch(
    input_folder: str = "raw_hymns", output_folder: str = "challenges_output"
) -> None:
    """Scans raw hymns, generates Low/Medium/High tracks, and writes hymn_mapping.json."""
    if not os.path.exists(input_folder):
        os.makedirs(input_folder)
        print(f"Created '{input_folder}'. Put hymn audio files inside and run again.")
        return

    os.makedirs(output_folder, exist_ok=True)
    audio_files = sorted(
        f for f in os.listdir(input_folder) if f.lower().endswith((".mp3", ".wav", ".m4a"))
    )

    if not audio_files:
        print(f"No audio files found in '{input_folder}'.")
        return

    mapping_data = []
    print(f"Processing {len(audio_files)} hymns...")

    for index, filename in enumerate(audio_files, start=1):
        base_id = f"hymn_id_{index:03d}"
        display_name = f"Hymn {index}"
        input_path = os.path.join(input_folder, filename)
        print(f"  [{display_name}] {filename}")

        audio = load_audio_safely(input_path)

        orig_output_path = Path(output_folder, f"{base_id}_original.mp3").as_posix()
        save_audio_safely(audio, orig_output_path)

        difficulty_files = {}
        for diff in ("Low", "Medium", "High"):
            diff_output_path = Path(output_folder, f"{base_id}_{diff.lower()}.mp3").as_posix()
            save_difficulty_audio(audio, diff_output_path, diff)
            difficulty_files[diff] = diff_output_path

        mapping_data.append(
            {
                "id": base_id,
                "display_name": display_name,
                "original_filename": filename,
                "original_file": orig_output_path,
                "difficulties": difficulty_files,
            }
        )

    json_path = os.path.join(output_folder, "hymn_mapping.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(mapping_data, f, indent=4, ensure_ascii=False)

    print(f"Done. Generated {len(mapping_data)} hymn sets in '{output_folder}/'.")


if __name__ == "__main__":
    process_hymns_batch()
