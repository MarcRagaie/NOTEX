# servicees.py
from io import BytesIO
import subprocess
import imageio_ffmpeg
from pydub import AudioSegment
from generate_voices import generate_robot_voice_bytes, get_voice_audio


class VoiceService:
    """Service Layer: Delegates voice generation and cached retrieval to generate_voices."""

    def get_cached_voice_bytes(
        self,
        text: str,
        slow: bool = False,
        robot: bool = True,
    ) -> BytesIO:
        """Returns pre-rendered or generated robot MP3 audio bytes."""
        return get_voice_audio(text=text, slow=slow)

    def generate_speech_bytes(
        self,
        text: str,
        slow: bool = False,
        robot: bool = True,
    ) -> BytesIO:
        """Generates MP3 audio bytes with the centralized robot effect."""
        return generate_robot_voice_bytes(text=text, slow=slow)


class AudioProcessingService:
    """Service Layer: Programmatically alters and slows down audio using bundled FFmpeg."""

    @staticmethod
    def _convert_to_wav(audio_file_or_bytes) -> BytesIO:
        """Converts any uploaded audio (MP3, WAV, etc.) to standard WAV using bundled ffmpeg (bypassing ffprobe)."""
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

        if hasattr(audio_file_or_bytes, "read"):
            audio_file_or_bytes.seek(0)
            input_data = audio_file_or_bytes.read()
        else:
            input_data = audio_file_or_bytes

        process = subprocess.Popen(
            [
                ffmpeg_exe,
                "-i",
                "pipe:0",
                "-f",
                "wav",
                "pipe:1",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        stdout, stderr = process.communicate(input=input_data)
        if process.returncode != 0:
            raise RuntimeError(
                f"FFmpeg conversion failed: {stderr.decode('utf-8', errors='ignore')}"
            )

        return BytesIO(stdout)

    @classmethod
    def apply_lullaby_effect(cls, audio_file_or_bytes) -> BytesIO:
        """Programmatically slows down tempo and deepens pitch for Challenge 3 (Lullaby Mode)."""
        wav_stream = cls._convert_to_wav(audio_file_or_bytes)
        audio = AudioSegment.from_wav(wav_stream)

        slower_audio = audio._spawn(
            audio.raw_data, overrides={"frame_rate": int(audio.frame_rate * 0.70)}
        ).set_frame_rate(audio.frame_rate)

        output_buffer = BytesIO()
        slower_audio.export(output_buffer, format="mp3")
        output_buffer.seek(0)
        return output_buffer

    @classmethod
    def apply_robot_glitch_effect(cls, audio_file_or_bytes) -> BytesIO:
        """Applies a robotic pitch shift and glitch effect to an audio file."""
        wav_stream = cls._convert_to_wav(audio_file_or_bytes)
        audio = AudioSegment.from_wav(wav_stream)

        robotic_audio = audio._spawn(
            audio.raw_data, overrides={"frame_rate": int(audio.frame_rate * 1.30)}
        ).set_frame_rate(audio.frame_rate)

        output_buffer = BytesIO()
        robotic_audio.export(output_buffer, format="mp3")
        output_buffer.seek(0)
        return output_buffer


class ScoreService:
    """Handles score calculation, difficulty point rewards, and rank progression."""

    POINTS_PER_CHALLENGE = 10
    DIFFICULTY_POINTS = {
        "Low": 10,
        "Medium": 20,
        "High": 30,
    }

    @classmethod
    def get_points_for_difficulty(cls, difficulty: str | None) -> int:
        """Returns points awarded for solving a hymn at the given difficulty tier."""
        if not difficulty:
            return cls.POINTS_PER_CHALLENGE
        normalized = difficulty.strip().capitalize()
        return cls.DIFFICULTY_POINTS.get(normalized, cls.POINTS_PER_CHALLENGE)

    @staticmethod
    def get_level_display(points: int) -> str:
        """Returns the player's rank/level title based on total points."""
        if points >= 60:
            return "🌟 Master Hymn Explorer"
        if points >= 30:
            return "🚀 Sound Detective"
        if points >= 10:
            return "🛸 Cadet Listener"
        return "🌱 Rookie Explorer"