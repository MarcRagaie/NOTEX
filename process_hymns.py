# process_hymns.py

from io import BytesIO
import json
import os
import subprocess
import imageio_ffmpeg
from pydub import AudioSegment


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
            ffmpeg_exe,
            "-y",
            "-i",
            "pipe:0",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "192k",
            output_path,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = process.communicate(input=wav_bytes)
    if process.returncode != 0:
        raise RuntimeError(f"FFmpeg export failed: {stderr.decode('utf-8', errors='ignore')}")

AudioSegment.converter = imageio_ffmpeg.get_ffmpeg_exe()


def save_difficulty_audio(audio: AudioSegment, output_path: str, difficulty: str) -> None:
    """Applies speed, pitch, robot modulation, and noise filters for each difficulty."""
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
    elif difficulty == "High":
        chain = (
            "asetrate=44100*1.32,aresample=44100,"
            "atempo=1.25,"
            "highpass=f=350,lowpass=f=7500,"
            "tremolo=f=28:d=0.75,"
            "flanger=delay=4:depth=6:regen=75:width=85,"
            "aecho=0.8:0.85:65:0.35,"
            "acompressor=threshold=0.06:ratio=8:attack=2:release=30,"
            "volume=2.2"
        )
        noise_amp = 0.06
    filter_complex = (
        f"[0:a]{chain}[robot];"
        f"anoisesrc=color=white:amplitude={noise_amp}[noise];"
        f"[robot][noise]amix=inputs=2:duration=first:weights=1 1[out]"
    )

    process = subprocess.Popen(
        [
            ffmpeg_exe,
            "-y",
            "-i",
            "pipe:0",
            "-filter_complex",
            filter_complex,
            "-map",
            "[out]",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "192k",
            output_path,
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