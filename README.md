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