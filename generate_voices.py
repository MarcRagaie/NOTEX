import hashlib
from io import BytesIO
import json
import os
import re
import subprocess
from gtts import gTTS
import imageio_ffmpeg

VOICE_CACHE_DIR = "voice_cache"
MANIFEST_FILE = os.path.join(VOICE_CACHE_DIR, "voice_manifest.json")

# Edit the robot voice filter chain here in one place
# ROBOT_VOICE_FILTER = (
#     "[0:a]"
#     "asetrate=44100*1.06,aresample=44100,"
#     "atempo=1.08,"
#     "highpass=f=160,"
#     "lowpass=f=3800,"
#     "flanger=delay=2:depth=2:regen=35:width=50,"
#     "acompressor=threshold=0.15:ratio=3:attack=5:release=60,"
#     "volume=1.3"
#     "[out]"
VOICE_NOISE_AMP = 0.02

ROBOT_VOICE_FILTER = (
    f"[0:a]"
    f"asetrate=44100*0.78,aresample=44100,atempo=1.15,"
    f"highpass=f=220,lowpass=f=2800,"
    f"flanger=delay=6:depth=4:regen=55:width=70,"
    f"tremolo=f=12:d=0.35"
    f"[robot];"
    f"anoisesrc=color=white:amplitude={VOICE_NOISE_AMP}[noise];"
    f"[robot][noise]amix=inputs=2:duration=first:weights=1 1[out]"
)


def _apply_robot_effect_to_mp3(mp3_bytes: bytes) -> bytes:
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    process = subprocess.Popen(
        [
            ffmpeg_exe,
            "-y",
            "-i",
            "pipe:0",
            "-filter_complex",
            ROBOT_VOICE_FILTER,
            "-map",
            "[out]",
            "-f",
            "mp3",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "192k",
            "pipe:1",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = process.communicate(input=mp3_bytes)
    if process.returncode != 0 or not stdout:
        if stderr:
            print(f"[VOICE FILTER WARNING] {stderr.decode('utf-8', errors='ignore').strip()}")
        return mp3_bytes
    return stdout


CONSTANT_CHAT_LINES: dict[str, str] = {
    "greeting": (
        "أهلاً! أنا روبوت وحافظ ألحان الكنيسة، لكن برنامج الألحان حصل فيه مشكلة "
        "وممكن أقول الألحان بطريقة متفهموهاش."
    ),
    "ready": "أنا جاهز! هقول الألحان وأنتم تحاولوا تعرفوا اللحن.",
    "wrong_hymn": (
        "في تشويش في الإشارة ومستشعراتي مش مطابقة للتخمين ده! "
        "اسمع اللحن تاني، أو جرّب مستوى سهل الأول، أو اكتب اسم اللحنبشكل صحيح."
    ),
    "wrong_lyric": (
        "همم، مش متأكد من الإجابة دي أوي! "
        "ركّز في الكلام واسمع كويس، أو دوس على زرار محتاج تلميح."
    ),
    "already_solved_hymn": "أنت أخدت نجمة اللحن ده خلاص، يلا جرّب لحن تاني!",
    "already_solved_lyric": "أنت أخدت نجمة التحدي ده خلاص، دوس على التالي عشان تجرب اللي بعده!",
    "no_hymns": "شغّل ملف process_hymns.py الأول عشان أجهّز لك الألحان وأبدأ أسمّعها لك.",
}

_manifest_lookup: dict[str, str] | None = None


def _clean_text_for_speech(text: str) -> str:
    text = re.sub(r"[*_`#]", "", text)
    text = re.sub(r"[^\w\s\u0600-\u06FF.,!?'\"،؟-]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _contains_arabic(text: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF]", text))


def _text_key(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text.strip())
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16]



def generate_robot_voice_bytes(text: str, slow: bool = False) -> BytesIO:
    """Synthesizes speech with gTTS and applies the centralized robot effect."""
    cleaned = _clean_text_for_speech(text)
    if not cleaned:
        cleaned = "Beep boop!"

    lang = "ar" if _contains_arabic(cleaned) else "en"
    tts = gTTS(text=cleaned, lang=lang, slow=slow)
    raw_buf = BytesIO()
    tts.write_to_fp(raw_buf)

    processed = _apply_robot_effect_to_mp3(raw_buf.getvalue())
    return BytesIO(processed)


def _load_manifest_lookup() -> dict[str, str]:
    global _manifest_lookup
    if _manifest_lookup is not None:
        return _manifest_lookup

    lookup: dict[str, str] = {}
    if os.path.exists(MANIFEST_FILE):
        with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        for key, entry in manifest.items():
            rel_file = entry.get("file", "")
            full_path = os.path.join(VOICE_CACHE_DIR, rel_file)
            if os.path.exists(full_path):
                lookup[key] = full_path

    _manifest_lookup = lookup
    return lookup


def get_voice_audio(text: str, slow: bool = False) -> BytesIO:
    """Retrieves pre-rendered robot MP3 audio from voice_cache, or generates it with the robot effect."""
    lookup = _load_manifest_lookup()
    cached_path = lookup.get(_text_key(text))
    if cached_path and os.path.exists(cached_path):
        with open(cached_path, "rb") as f:
            return BytesIO(f.read())

    return generate_robot_voice_bytes(text=text, slow=slow)


def build_all_voices(output_dir: str = VOICE_CACHE_DIR) -> None:
    global _manifest_lookup
    os.makedirs(output_dir, exist_ok=True)
    manifest: dict[str, dict[str, str]] = {}

    for slug, line in CONSTANT_CHAT_LINES.items():
        key = _text_key(line)
        filename = f"{slug}_{key}.mp3"
        filepath = os.path.join(output_dir, filename)

        print(f"Generating robot voice [{slug}] -> {filepath}")
        audio_buf = generate_robot_voice_bytes(line, slow=False)
        with open(filepath, "wb") as f:
            f.write(audio_buf.getvalue())

        manifest[key] = {
            "slug": slug,
            "text": line,
            "file": filename,
        }

    with open(MANIFEST_FILE, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=4, ensure_ascii=False)

    _manifest_lookup = None
    print(f"Done. Saved {len(manifest)} robot voice files in '{output_dir}/'.")


if __name__ == "__main__":
    build_all_voices()