# 👽 NOTEX

NOTEX is an interactive Streamlit application where players decode altered hymn audio, complete lyric challenges, and chat with an Egyptian-colloquial alien robot assistant.

Voice synthesis, robot audio filtering via FFmpeg, and cached voice lookups are centralized in `generate_voices.py`.

## Project Structure

- `app.py` — Streamlit UI, game modes, score/star tracking, and assistant chat loop.
- `services.py` — Core game logic, audio helpers, and voice service integration.
- `generate_voices.py` — Text-to-speech synthesis, FFmpeg robot voice filter chain, and `voice_cache/` generation.
- `process_hymns.py` — Batch audio processor that generates difficulty-tiered hymn files into `challenges_output/`.
- `models.py` — Data models and repositories for hymns and challenges.
- `.gitignore` — Excludes local audio directories (`raw_hymns/`, `challenges_output/`, `voice_cache/`), `chaos_bg`, virtual environments, and cache files.

## Prerequisites

- **Python 3.10+** (tested with Python 3.13)
- **Git** (for cloning and version control)
- **Internet access** (for initial TTS voice generation if generating new lines)

## How to Run the Project

1. **Clone the repository and enter the project folder**

   ```bash
   git clone <your-repository-url>
   cd notex
   ```

2. **Create and activate a virtual environment**

   On Windows (PowerShell):

   ```bash
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   On macOS / Linux:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

4. **Prepare local audio assets**

   - Place raw hymn audio files inside `raw_hymns/` (ignored by Git).
   - Place any local background/noise asset (such as `chaos_bg`) in its expected path if used by `process_hymns.py`.

5. **Generate the robot voice cache**

   ```bash
   python generate_voices.py
   ```

   This generates the robot voice lines in `voice_cache/` and writes `voice_cache/voice_manifest.json`.

6. **Process hymn challenges**

   ```bash
   python process_hymns.py
   ```

   This creates the difficulty-processed audio files and challenge outputs in `challenges_output/`.

7. **Launch the Streamlit app**

   ```bash
   streamlit run app.py
   ```

   Open the local URL shown in your terminal (typically `http://localhost:8501`) in your browser.

## Tuning Audio Filters

- **Robot assistant voice:** Edit `ROBOT_VOICE_FILTER` (and `VOICE_NOISE_AMP` if used) inside `generate_voices.py`, then re-run `python generate_voices.py` to refresh `voice_cache/`.
- **Hymn difficulty levels:** Adjust the FFmpeg chains inside `process_hymns.py`, then re-run `python process_hymns.py` to regenerate `challenges_output/`.


## Audio Processing Configuration (`process_hymns.py`)

Adjust these constants in `process_hymns.py` to tune the **High** difficulty warped hymn audio before regenerating the files in `challenges_output/`.

### Speed, Pitch & Blur (Most Impactful)

| Setting | Purpose & Tuning Guide |
| --- | --- |
| `HIGH_PITCH_FACTOR` | Raises the pitch **and** speeds the hymn up by the same amount (like a sped-up tape). `1.0` = unchanged, `2.0` = one octave up & 2× faster, `3` = ~19 semitones up & 3× faster. At `3×`, the rhythm is hard for children to follow—try **`1.5` to `2.0`**. |
| `HIGH_TEMPO_FACTOR` | Speeds up the track **without** changing the pitch. `1.0` = no extra speed. Keep at `1.0` unless you want the hymn even faster. |
| `HIGH_SMEAR_MS` | Blurs fast-changing sounds such as consonants. Higher values blur words more, though notes can get mushy (`60` blurs a little, `120` blurs more). Lower it if the melody becomes hard to follow. |
| `HIGH_PHASE_JITTER` | Scrambles fine timing inside the sound, turning words into a crowd-like blur while keeping pitch intact (`0` = off, `1` = strongest). Lower it for a clearer melody; raise it if words are still understandable. |

### Noise & Loudness

| Setting | Purpose & Tuning Guide |
| --- | --- |
| `HIGH_NOISE_REL_DB` | Sets how loud the hiss is relative to the voice. `-19` is quiet; `-12` is much noisier. Louder hiss hides words more, but also masks the melody—try **`-15`** for a bit more hiss. |
| `HIGH_NOISE_SLOPE` | Controls the character of the hiss (`0` = bright white-noise static, `~1` = darker rumble). Leave at **`0.7`** unless the hiss sounds wrong. |
| `HIGH_TARGET_RMS` | Controls overall output volume. **`0.132`** matches the reference track. Lower it to play quieter. |

### Tone Matching

| Setting | Purpose & Tuning Guide |
| --- | --- |
| `HIGH_MAX_EQ_DB` | Limits how far the script reshapes the tone to match the reference audio. Larger values follow the reference more closely; smaller values preserve more of the original sound. |
| `REFERENCE_PATH`, `REFERENCE_PROFILE_CACHE`, `REFERENCE_SKIP_SECONDS` | Control which file the tone is copied from. The first ~4 seconds of the reference aren't hymn audio, so they are skipped. **If you change the reference file, delete the cache file** so it is measured again. |
| `PROFILE_FREQS` | Frequency points used to measure the tone. Leave as-is. |