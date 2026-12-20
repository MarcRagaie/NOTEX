# process_hymns.py

from io import BytesIO
import json
import os
import subprocess

import imageio_ffmpeg
import numpy as np
from pydub import AudioSegment

# --------------------------------------------------------------------------- #
# "High" difficulty settings (tune these)
# --------------------------------------------------------------------------- #

REFERENCE_PATH = "chaos_bg.mp3"            # the sound High should match
REFERENCE_PROFILE_CACHE = "chaos_bg_profile.json"
REFERENCE_SKIP_SECONDS = 4.0               # first ~3.8 s of the reference is not hymn audio
HIGH_PITCH_FACTOR = 3                    # measured: reference is the hymn one octave up and 2x faster
HIGH_TEMPO_FACTOR = 1.0                   
HIGH_NOISE_REL_DB = -15.0                  # noise level relative to the voice (reference ~ -19 dB)
HIGH_NOISE_SLOPE = 0.7                     # noise ~ 1/f^0.7 amplitude (tilted, not white)
HIGH_TARGET_RMS = 0.132                    # loudness of the reference
HIGH_SMEAR_MS = 180                       # short time-smear (0 = off)  to make words hard to understand
HIGH_PHASE_JITTER = 1                     # 0..1, random phase = mushy choir-like texture, words unclear
HIGH_MAX_EQ_DB = 15.0                      # limit on spectral-matching boost/cut
PROFILE_FREQS = np.geomspace(50, 16000, 96)


print(f"Using bundled FFmpeg: {imageio_ffmpeg.get_ffmpeg_exe()}")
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
# High difficulty: match the tonal balance / noise / loudness of chaos_bg.mp3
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


def get_reference_profile() -> np.ndarray:
    """Spectrum of chaos_bg.mp3 (cached in a small JSON file)."""
    if os.path.exists(REFERENCE_PROFILE_CACHE):
        with open(REFERENCE_PROFILE_CACHE, "r", encoding="utf-8") as f:
            return np.array(json.load(f))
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
    return prof


def _smooth_time(m: np.ndarray, k: int) -> np.ndarray:
    """Triangular moving average along the time axis (axis 0), width ~k frames."""
    half = max(1, k // 2)
    for _ in range(2):
        pad = np.pad(m, ((half + 1, half), (0, 0)), mode="edge")
        c = np.cumsum(pad, axis=0, dtype=np.float64)
        m = ((c[2 * half + 1:] - c[: -(2 * half + 1)]) / (2 * half + 1)).astype(np.float32)
    return m


def _smear_words(x: np.ndarray, sr: int = 44100, n: int = 4096, hop: int = 1024) -> np.ndarray:
    """Blurs fast spectral changes (consonants, word edges) but keeps pitch/harmonics,
    so the voice is still there but the words become unclear."""
    if HIGH_SMEAR_MS <= 0:
        return x
    win = np.hanning(n)
    padded = np.pad(x, (n, n + hop))
    frames = np.lib.stride_tricks.sliding_window_view(padded, n)[::hop]
    spec = np.fft.rfft(frames * win, axis=1).astype(np.complex64)
    mag, phase = np.abs(spec), np.angle(spec)
    mag = _smooth_time(mag, int(round(HIGH_SMEAR_MS / 1000 * sr / hop)))
    rng = np.random.default_rng(99)
    phase = phase + rng.uniform(-np.pi, np.pi, phase.shape).astype(np.float32) * HIGH_PHASE_JITTER
    out_frames = np.fft.irfft(mag * np.exp(1j * phase), n=n, axis=1) * win
    out = np.zeros(hop * (len(out_frames) - 1) + n)
    norm = np.zeros_like(out)
    for i, fr in enumerate(out_frames):
        out[i * hop: i * hop + n] += fr
        norm[i * hop: i * hop + n] += win ** 2
    out /= np.maximum(norm, 1e-8)
    return out[n: n + len(x)]


def _spectral_match(x: np.ndarray, ref_db: np.ndarray, sr: int = 44100) -> np.ndarray:
    """Zero-phase EQ so x's average spectrum follows the reference's."""
    gain_db = ref_db - _band_profile_db(x, sr)
    gain_db -= np.median(gain_db)
    gain_db = np.clip(gain_db, -HIGH_MAX_EQ_DB, HIGH_MAX_EQ_DB)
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


def save_high_difficulty_audio(audio: AudioSegment, output_path: str) -> None:
    """High = pitched/sped-up hymn, EQ-matched to chaos_bg.mp3, with tilted noise."""
    sr = 44100
    wav_io = BytesIO()
    audio.export(wav_io, format="wav")

    # 1) pitch + speed (same as before), mono float samples
    af = (
        f"asetrate={audio.frame_rate}*{HIGH_PITCH_FACTOR},aresample={sr},"
        f"atempo={HIGH_TEMPO_FACTOR}"
    )
    x = _ffmpeg_to_float(wav_io.getvalue(), af, sr)

    # 2a) smear the words so they are hard to understand
    x = _smear_words(x, sr)

    # 2b) match the reference's tonal balance
    x = _spectral_match(x, get_reference_profile(), sr)

    # 3) add low-level tilted noise (-19 dB relative to the voice)
    rng = np.random.default_rng(1234)
    noise_gain = x.std() * 10 ** (HIGH_NOISE_REL_DB / 20)
    x = x + _tilted_noise(len(x), HIGH_NOISE_SLOPE, rng) * noise_gain

    # 4) match loudness, soft-limit peaks
    x *= HIGH_TARGET_RMS / (x.std() + 1e-12)
    # soft limiter: untouched below 0.7, gently rounds peaks above it
    knee = 0.7
    over = np.abs(x) > knee
    x[over] = np.sign(x[over]) * (knee + (1 - knee) * np.tanh((np.abs(x[over]) - knee) / (1 - knee)))
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()

    # 5) encode to MP3 (mono source duplicated to stereo)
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
        raise RuntimeError(f"FFmpeg High encode failed for {output_path}: {p.stderr.decode('utf-8', errors='ignore')}")


def save_difficulty_audio(audio: AudioSegment, output_path: str, difficulty: str) -> None:
    """Applies speed, pitch, robot modulation, and noise filters for each difficulty."""
    if difficulty == "High":
        save_high_difficulty_audio(audio, output_path)
        return

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    wav_io = BytesIO()
    audio.export(wav_io, format="wav")
    wav_bytes = wav_io.getvalue()

    if os.path.exists(output_path):
        os.remove(output_path)

    if difficulty == "Low":
        chain = (
            "asetrate=44100*1.12,aresample=44100,atempo=1.5,"
            "highpass=f=320,lowpass=f=2800,flanger=delay=6:depth=3:regen=40:width=70"
        )
        noise_amp = 0.02
    elif difficulty == "Medium":
        chain = (
            "asetrate=44100*0.78,aresample=44100,atempo=2,"
            "highpass=f=220,lowpass=f=2800,"
            "flanger=delay=6:depth=4:regen=55:width=70,"
            "tremolo=f=12:d=0.35"
        )
        noise_amp = 0.015
    else:
        raise ValueError(f"Unknown difficulty: {difficulty}")

    filter_complex = (
        f"[0:a]{chain}[robot];"
        f"anoisesrc=color=white:amplitude={noise_amp}[noise];"
        f"[robot][noise]amix=inputs=2:duration=first:weights=1 1[out]"
    )

    process = subprocess.Popen(
        [
            ffmpeg_exe, "-y", "-i", "pipe:0",
            "-filter_complex", filter_complex,
            "-map", "[out]",
            "-codec:a", "libmp3lame", "-b:a", "192k", output_path,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    _, stderr = process.communicate(input=wav_bytes)
    if process.returncode != 0:
        raise RuntimeError(
            f"FFmpeg {difficulty} filter failed for {output_path}: "
            f"{stderr.decode('utf-8', errors='ignore')}"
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

        orig_output_path = os.path.join(output_folder, f"{base_id}_original.mp3")
        save_audio_safely(audio, orig_output_path)

        difficulty_files = {}
        for diff in ("Low", "Medium", "High"):
            diff_output_path = os.path.join(output_folder, f"{base_id}_{diff.lower()}.mp3")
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
