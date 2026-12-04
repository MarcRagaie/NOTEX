from io import BytesIO
import json
import os
import subprocess

import imageio_ffmpeg
from pydub import AudioSegment


FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
AudioSegment.converter = FFMPEG_EXE


def _run_ffmpeg(command: list[str], input_bytes: bytes, error_context: str) -> None:
    """Run bundled FFmpeg and raise a useful error if it fails."""
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    _, stderr = process.communicate(input=input_bytes)
    if process.returncode != 0:
        raise RuntimeError(
            f"{error_context}: {stderr.decode('utf-8', errors='ignore')}"
        )


def load_audio_safely(input_path: str) -> AudioSegment:
    """Load an audio stream using the bundled FFmpeg executable."""
    process = subprocess.Popen(
        [
            FFMPEG_EXE,
            "-v", "error",
            "-i", input_path,
            "-map", "0:a:0",
            "-vn",
            "-f", "wav",
            "pipe:1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = process.communicate()
    if process.returncode != 0:
        raise RuntimeError(
            f"FFmpeg load failed for {input_path}: "
            f"{stderr.decode('utf-8', errors='ignore')}"
        )
    return AudioSegment.from_wav(BytesIO(stdout))


def _audio_to_wav_bytes(audio: AudioSegment) -> bytes:
    wav_io = BytesIO()
    audio.export(wav_io, format="wav")
    return wav_io.getvalue()


def save_audio_safely(audio: AudioSegment, output_path: str) -> None:
    """Export an unmodified AudioSegment to MP3 via bundled FFmpeg."""
    wav_bytes = _audio_to_wav_bytes(audio)
    _run_ffmpeg(
        [
            FFMPEG_EXE,
            "-y",
            "-v", "error",
            "-i", "pipe:0",
            "-codec:a", "libmp3lame",
            "-b:a", "192k",
            output_path,
        ],
        wav_bytes,
        f"FFmpeg export failed for {output_path}",
    )


def save_difficulty_audio(
    audio: AudioSegment, output_path: str, difficulty: str
) -> None:
    """Create the selected difficulty version of a hymn."""
    wav_bytes = _audio_to_wav_bytes(audio)

    if os.path.exists(output_path):
        os.remove(output_path)

    noise_amp = 0.0
    noise_weight = 0.0

    if difficulty == "Low":
        chain = (
            "asetrate=44100*1.12,aresample=44100,atempo=1.5,"
            "highpass=f=320,lowpass=f=2800,"
            "flanger=delay=6:depth=3:regen=40:width=70"
        )
        noise_amp = 0.02
        noise_weight = 1.0  # Keep the original Low mix behavior.

    elif difficulty == "Medium":
        chain = (
            "asetrate=44100*0.78,aresample=44100,atempo=2,"
            "highpass=f=220,lowpass=f=2800,"
            "flanger=delay=6:depth=4:regen=55:width=70,"
            "tremolo=f=12:d=0.35"
        )
        noise_amp = 0.015
        noise_weight = 1.0  # Keep the original Medium mix behavior.

    elif difficulty == "High":
        # Tuned toward the uploaded chaos_bg reference:
        # pitched-up/fast, metallic and wobbly, digitally rough, compressed,
        # with a short echo and a restrained layer of hiss.
# HIGH DIFFICULTY AUDIO EFFECTS
        chain = (
            # Ensures the audio is resampled to 44.1 kHz.
            "aresample=44100,"

            # INCREASE PITCH:
            # Raises the pitch by 32%, making voices sound higher and more artificial.
            "asetrate=44100*1.3,"

            # Returns the audio to a standard 44.1 kHz sample rate.
            "aresample=44100,"

            # INCREASE SPEED:
            # Speeds up playback by 1.25x without additional pitch shifting.
            "atempo=2,"

            # FREQUENCY FILTERING:
            # Removes low-frequency sounds below 250 Hz.
            "highpass=f=250,"

            # Removes high-frequency sounds above 9000 Hz.
            "lowpass=f=9000,"

            # BITCRUSHER / DIGITAL DISTORTION:
            # Reduces audio bit depth to 7 bits.
            # Creates a crunchy, retro video-game/8-bit sound.
            # mix=0.42 controls the amount of crushed signal.
            # mode=log determines the quantization curve.
            # aa=0.4 controls anti-aliasing.
            # samples=2 controls sample reduction.
            "acrusher=bits=7:mix=0.42:mode=log:aa=0.4:samples=2,"

            # VIBRATO:
            # Creates periodic pitch fluctuations.
            # f=6.5 means 6.5 oscillations per second.
            # d=0.28 controls the modulation depth.
            "vibrato=f=6.5:d=0.3,"

            # TREMOLO:
            # Creates rapid volume fluctuations.
            # f=23 means 23 volume oscillations per second.
            # d=0.72 controls the modulation depth.
            "tremolo=f=23:d=0.72,"

            # FLANGER:
            # Creates a metallic, swirling, robotic sound.
            # delay=4 sets the base delay in milliseconds.
            # depth=5 controls modulation depth.
            # regen=58 controls feedback intensity.
            # width=82 controls stereo width.
            # speed=0.55 controls modulation speed.
            "flanger=delay=4:depth=5:regen=58:width=82:speed=0.55,"

            # ECHO:
            # Adds multiple delayed copies of the audio.
            # 0.85 = input signal volume.
            # 0.65 = output signal volume.
            # 45|90 = echo delays in milliseconds.
            # 0.28|0.14 = volume of each delayed echo.
            "aecho=0.85:0.65:45|90:0.28|0.14,"

            # COMPRESSOR:
            # Reduces the difference between loud and quiet sounds.
            # threshold=0.07 sets the compression threshold.
            # ratio=7 applies strong compression.
            # attack=2 controls how quickly compression starts.
            # release=35 controls how quickly compression stops.
            # makeup=1.3 adds output gain.
            "acompressor=threshold=0.07:ratio=7:attack=2:release=35:makeup=1.3,"

            # SOFT CLIPPING / SATURATION:
            # Adds nonlinear distortion to make the audio sound harsher.
            # type=atan selects the arctangent clipping curve.
            # threshold=0.55 controls when clipping starts.
            # output=0.95 controls output level.
            # oversample=4 improves clipping quality.
            "asoftclip=type=atan:threshold=0.55:output=0.95:oversample=4"
        )

        # BACKGROUND NOISE:
        # Controls the amplitude of generated white noise.
        # Higher values produce more noticeable background hiss.
        noise_amp = 0.015

        # NOISE MIXING:
        # Controls the noise contribution in the final audio mix.
        # Higher values make the background noise more prominent.
        noise_weight = 0.20
#         Most important parameters for sound customization
# If you want to experiment with the sound:
# - More robotic: Increase acrusher intensity.
# - More metallic: Increase flanger feedback (regen).
# - More unstable: Increase vibrato depth (d).
# - More glitchy: Increase tremolo depth (d).
# - More distorted: Lower the soft-clip threshold.
# - More echo: Increase echo delays or feedback levels.
# - More noisy: Increase noise_amp or noise_weight.
    else:
        raise ValueError(
            f"Unknown difficulty {difficulty!r}. Use 'Low', 'Medium', or 'High'."
        )

    if noise_amp > 0:
        filter_complex = (
            f"[0:a]{chain}[processed];"
            f"anoisesrc=color=white:amplitude={noise_amp}:sample_rate=44100[noise];"
            "[processed][noise]"
            f"amix=inputs=2:duration=first:weights='1 {noise_weight}':normalize=0,"
            "alimiter=limit=0.94[out]"
        )
        command = [
            FFMPEG_EXE,
            "-y",
            "-v", "error",
            "-i", "pipe:0",
            "-filter_complex", filter_complex,
            "-map", "[out]",
            "-codec:a", "libmp3lame",
            "-b:a", "192k",
            output_path,
        ]
    else:
        command = [
            FFMPEG_EXE,
            "-y",
            "-v", "error",
            "-i", "pipe:0",
            "-af", chain,
            "-codec:a", "libmp3lame",
            "-b:a", "192k",
            output_path,
        ]

    _run_ffmpeg(command, wav_bytes, f"FFmpeg {difficulty} filter failed for {output_path}")


def process_hymns_batch(
    input_folder: str = "raw_hymns",
    output_folder: str = "challenges_output",
) -> None:
    """Generate original/Low/Medium/High files and write hymn_mapping.json."""
    if not os.path.exists(input_folder):
        os.makedirs(input_folder)
        print(f"Created '{input_folder}'. Put hymn audio files inside and run again.")
        return

    os.makedirs(output_folder, exist_ok=True)
    audio_files = sorted(
        filename
        for filename in os.listdir(input_folder)
        if filename.lower().endswith((".mp3", ".wav", ".m4a"))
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
        for difficulty in ("Low", "Medium", "High"):
            diff_output_path = os.path.join(
                output_folder, f"{base_id}_{difficulty.lower()}.mp3"
            )
            save_difficulty_audio(audio, diff_output_path, difficulty)
            difficulty_files[difficulty] = diff_output_path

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
    with open(json_path, "w", encoding="utf-8") as mapping_file:
        json.dump(mapping_data, mapping_file, indent=4, ensure_ascii=False)

    print(f"Done. Generated {len(mapping_data)} hymn sets in '{output_folder}/'.")


if __name__ == "__main__":
    process_hymns_batch()
