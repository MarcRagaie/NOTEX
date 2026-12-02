# models.py
from dataclasses import dataclass, field
import json
import os
import re
from typing import Dict, List, Optional


@dataclass
class Challenge:
    """Represents a single interactive hymn challenge for NOTEX."""

    id: int
    title: str
    challenge_type: str
    notex_version: str
    spoken_text: str
    question: str
    hint: str
    keywords: List[str]
    correct_explanation: str

    def check_answer(self, user_input: str) -> bool:
        """Checks if the user's response matches any expected keyword or phrase."""
        normalized = user_input.lower().strip()
        if not normalized:
            return False
        return any(kw.lower() in normalized for kw in self.keywords)


@dataclass
class HymnChallenge:
    """Represents a batch-processed hymn loaded from hymn_mapping.json."""

    hymn_id: str
    display_name: str
    original_filename: str
    original_file: str
    difficulties: Dict[str, str] = field(default_factory=dict)

    _DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
    _ALEF_VARIANTS_RE = re.compile(r"[أإآٱ]")
    _LEADING_AL_RE = re.compile(r"(?<!\S)ال(?=\S)")

    @property
    def clean_title(self) -> str:
        """Extracts a readable title without file extension or leading track numbers."""
        stem = os.path.splitext(self.original_filename)[0]
        cleaned = re.sub(r"^\s*\d+\s*[-–—._]*\s*", "", stem).strip()
        return cleaned or stem

    @classmethod
    def _normalize_arabic_text(cls, text: str, strip_al: bool = False) -> str:
        """Normalizes Arabic diacritics, letter variants, and optional definite article."""
        normalized = text.strip().lower()
        normalized = cls._DIACRITICS_RE.sub("", normalized)
        normalized = cls._ALEF_VARIANTS_RE.sub("ا", normalized)
        normalized = normalized.replace("ى", "ي").replace("ة", "ه")
        normalized = re.sub(r"\s+", " ", normalized).strip()
        if strip_al:
            normalized = cls._LEADING_AL_RE.sub("", normalized)
            normalized = re.sub(r"\s+", " ", normalized).strip()
        return normalized

    def get_audio_path(self, difficulty: str) -> Optional[str]:
        """Returns the file path for a given difficulty tier ('Low', 'Medium', 'High')."""
        return self.difficulties.get(difficulty)

    def check_hymn_guess(self, user_input: str) -> bool:
        """Matches user input against the original Arabic or English hymn name."""
        raw_guess = user_input.strip().lower()
        if not raw_guess:
            return False

        norm_guess = self._normalize_arabic_text(raw_guess, strip_al=False)
        norm_guess_no_al = self._normalize_arabic_text(raw_guess, strip_al=True)

        targets_exact = [
            self._normalize_arabic_text(self.original_filename, strip_al=False),
            self._normalize_arabic_text(self.clean_title, strip_al=False),
        ]
        targets_no_al = [
            self._normalize_arabic_text(self.original_filename, strip_al=True),
            self._normalize_arabic_text(self.clean_title, strip_al=True),
        ]

        if any(norm_guess and norm_guess in target for target in targets_exact):
            return True

        if len(norm_guess_no_al) >= 3 and any(
            norm_guess_no_al in target for target in targets_no_al
        ):
            return True

        return False

class ChallengeRepository:
    """Provides access to the curated list of built-in NOTEX challenges."""

    def __init__(self):
        self._challenges: List[Challenge] = [
            Challenge(
                id=1,
                title="Challenge 1: The Silly Word Swap",
                challenge_type="Lyric Mistake",
                notex_version=(
                    "🎵 'Amazing grace! How sweet the sound, that saved a **robot** like me! "
                    "I once was lost, but now am found, was blind, but now I see.' 🎵"
                ),
                spoken_text=(
                    "Amazing grace! How sweet the sound, that saved a robot like me! "
                    "I once was lost, but now am found, was blind, but now I see."
                ),
                question="Which word did I accidentally swap in this verse?",
                hint="Robots have metal gears—what word belongs in the original hymn instead?",
                keywords=["wretch"],
                correct_explanation=(
                    "The original lyric says **'wretch'** ('that saved a wretch like me'), "
                    "not **'robot'**! My circuits got a little too excited."
                ),
            ),
            Challenge(
                id=2,
                title="Challenge 2: Tangled Lines",
                challenge_type="Phrase Order Mistake",
                notex_version=(
                    "🎵 'Little ones to Him belong; / Jesus loves me! This I know, / "
                    "They are weak, but He is strong. / For the Bible tells me so.' 🎵"
                ),
                spoken_text=(
                    "Little ones to Him belong; Jesus loves me! This I know, "
                    "They are weak, but He is strong. For the Bible tells me so."
                ),
                question="Which two lines are out of order in my chorus?",
                hint="Check the first two lines—'Jesus loves me! This I know' usually comes first.",
                keywords=["little ones", "jesus loves me", "first", "second", "order", "swap"],
                correct_explanation=(
                    "**'Jesus loves me! This I know'** comes before **'Little ones to Him belong'**! "
                    "Good catch untangling my memory banks."
                ),
            ),
            Challenge(
                id=3,
                title="Challenge 3: Sleepy Lullaby Mode",
                challenge_type="Mood & Tempo Mistake",
                notex_version=(
                    "🎵 'Joyful, joyful, we adore Thee...' — I sang this super slowly, "
                    "sadly, and in a sleepy whisper like a lullaby! 😴🎵"
                ),
                spoken_text=(
                    "Joyful, joyful, we adore Thee. I sang this super slowly, sadly, "
                    "and in a sleepy whisper like a lullaby."
                ),
                question="How should this hymn actually sound instead of a sleepy lullaby?",
                hint="The first word of the hymn gives away the energy and mood!",
                keywords=["joyful", "happy", "fast", "upbeat", "cheerful", "energetic", "loud"],
                correct_explanation=(
                    "'Joyful, joyful' is meant to be **joyful, upbeat, and full of energy**, "
                    "not a slow, sleepy lullaby!"
                ),
            ),
        ]

    def get_all(self) -> List[Challenge]:
        return self._challenges

    def get_by_index(self, index: int) -> Challenge:
        return self._challenges[index]

    def count(self) -> int:
        return len(self._challenges)


class HymnRepository:
    """Loads processed hymn pairs and difficulty tiers from hymn_mapping.json."""

    DEFAULT_MAPPING_PATH = os.path.join("challenges_output", "hymn_mapping.json")

    def __init__(self, mapping_path: str = DEFAULT_MAPPING_PATH):
        self.mapping_path = mapping_path
        self._hymns: List[HymnChallenge] = self._load_hymns()

    def _load_hymns(self) -> List[HymnChallenge]:
        if not os.path.exists(self.mapping_path):
            return []

        try:
            with open(self.mapping_path, "r", encoding="utf-8") as file:
                raw_items = json.load(file)
        except (OSError, json.JSONDecodeError):
            return []

        if not isinstance(raw_items, list):
            return []

        hymns: List[HymnChallenge] = []
        for idx, item in enumerate(raw_items, start=1):
            if not isinstance(item, dict):
                continue

            hymn_id = str(item.get("id") or f"hymn_id_{idx:03d}")
            display_name = str(item.get("display_name") or f"Hymn {idx}")
            original_filename = str(item.get("original_filename") or "")
            original_file = str(item.get("original_file") or "")

            raw_diffs = item.get("difficulties")
            difficulties: Dict[str, str] = {}
            if isinstance(raw_diffs, dict):
                for level, path in raw_diffs.items():
                    if isinstance(level, str) and isinstance(path, str):
                        difficulties[level] = path

            hymns.append(
                HymnChallenge(
                    hymn_id=hymn_id,
                    display_name=display_name,
                    original_filename=original_filename,
                    original_file=original_file,
                    difficulties=difficulties,
                )
            )

        return hymns

    def reload(self) -> None:
        """Reloads hymn_mapping.json from disk after running batch processing."""
        self._hymns = self._load_hymns()

    def get_all(self) -> List[HymnChallenge]:
        return self._hymns

    def get_by_display_name(self, display_name: str) -> Optional[HymnChallenge]:
        for hymn in self._hymns:
            if hymn.display_name == display_name:
                return hymn
        return None

    def count(self) -> int:
        return len(self._hymns)