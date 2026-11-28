import os
import random
from typing import List, Optional
import streamlit as st
from generate_voices import get_voice_audio
from models import Challenge, ChallengeRepository, HymnChallenge, HymnRepository
from services import AudioProcessingService, ScoreService, VoiceService


class NotexApp:
    """Main Application Controller managing UI rendering and user interactions."""

    AVATAR_FILE = "notex.jfif"

    def __init__(self):
        self.repository = ChallengeRepository()
        self.hymn_repository = HymnRepository()
        self.voice_service = VoiceService()
        self.audio_processor = AudioProcessingService()
        self._init_session_state()

    def _init_session_state(self) -> None:
        defaults = {
            "points": 0,
            "stars": 0,
            "game_mode": "Hymn Audio Decoder" if self.hymn_repository.count() > 0 else "Interactive Challenges",
            "current_challenge_idx": 0,
            "selected_hymn_name": None,
            "selected_difficulty": "Low",
            "solved_challenges": [],
            "solved_hymns": [],
            "revealed_hymns": [],
            "hymn_hints": {},
            "voice_enabled": True,
            "latest_audio": None,
            "messages": [
                {
                    "role": "assistant",
                    "content": (
                        "Beep-boop! 🛸 Welcome to NOTEX! Pick a hymn and difficulty level "
                        "(Low, Medium, or High), listen to my warped signal, and guess the hymn!"
                    ),
                }
            ],
        }
        for key, value in defaults.items():
            if key not in st.session_state:
                st.session_state[key] = value

    def _get_bot_avatar(self) -> str:
        return self.AVATAR_FILE if os.path.exists(self.AVATAR_FILE) else "🤖"

    @staticmethod
    def _pick_random_hymn(
        display_names: List[str],
        solved_hymns: List[str],
        current_name: Optional[str],
    ) -> tuple[Optional[str], bool]:
        """Picks a random unsolved hymn when available; returns (name, all_solved)."""
        unsolved = [name for name in display_names if name not in solved_hymns]
        all_solved = len(unsolved) == 0

        pool = unsolved if unsolved else display_names
        if len(pool) > 1 and current_name in pool:
            pool = [name for name in pool if name != current_name]

        return (random.choice(pool) if pool else None), all_solved

    @staticmethod
    def _build_hymn_hint(hymn: HymnChallenge, hint_level: int) -> str:
        """Builds progressive word-count and starting-letter hints from the hymn's clean title."""
        words = [w for w in hymn.clean_title.split() if w.strip()]
        word_count = len(words)

        if word_count == 0:
            return "No title clue available for this hymn."

        if hint_level == 1:
            return f"Word count: {word_count} {'word' if word_count == 1 else 'words'}."

        initials = " ".join(f"{w[0]}..." for w in words)
        return (
            f"Word count: {word_count} {'word' if word_count == 1 else 'words'} | "
            f"Starting letters: {initials}"
        )

    @staticmethod
    def _handle_quick_command(user_input: str) -> Optional[str]:
        """Handles greeting and readiness commands before treating input as a hymn guess."""
        cleaned = " ".join(user_input.strip().lower().split())
        normalized = (
            cleaned.replace("أ", "ا")
            .replace("إ", "ا")
            .replace("آ", "ا")
            .replace("ى", "ي")
            .replace("ة", "ه")
        )

        if "جاهز" in normalized:
            return "أيوة جاهز! هقول الألحان وأنتم تحاولوا تعرفوا اللحن."

        greetings = {
            "اهلا",
            "هاي",
            "هالو",
            "سلام",
            "السلام عليكم",
            "ازيك",
            "صباح الخير",
            "مساء الخير",
        }
        first_word = normalized.split()[0] if normalized.split() else ""

        if normalized in greetings or first_word in {"اهلا", "هاي", "هالو", "سلام", "ازيك"}:
            return (
                "أهلاً! أنا روبوت وحافظ ألحان الكنيسة، لكن برنامج الألحان حصل فيه مشكلة "
                "وممكن أقول الألحان بطريقة متفهموهاش."
            )

        return None

    def _render_sidebar(self) -> None:
        with st.sidebar:
            st.markdown("### 👽 NOTEX Control Panel")
            st.markdown("---")

            level_display = ScoreService.get_level_display(st.session_state.points)
            st.metric(label="Level", value=level_display)
            st.metric(label="Stars ⭐", value=st.session_state.stars)
            st.metric(label="Points 🏆", value=st.session_state.points)

            st.markdown("---")
            mode_options = ["Hymn Audio Decoder", "Interactive Challenges"]
            current_mode_idx = (
                mode_options.index(st.session_state.game_mode)
                if st.session_state.game_mode in mode_options
                else 0
            )
            st.session_state.game_mode = st.radio(
                "🎮 Game Mode",
                options=mode_options,
                index=current_mode_idx,
            )

            st.session_state.voice_enabled = st.toggle(
                "🔊 NOTEX Voice Output", value=st.session_state.voice_enabled
            )
            st.markdown("---")

            if st.button("🔄 Reset Game Progress"):
                st.session_state.points = 0
                st.session_state.stars = 0
                st.session_state.current_challenge_idx = 0
                st.session_state.selected_difficulty = "Low"
                st.session_state.solved_challenges = []
                st.session_state.solved_hymns = []
                st.session_state.revealed_hymns = []
                st.session_state.latest_audio = None
                st.session_state.messages = [
                    {
                        "role": "assistant",
                        "content": "Memory rebooted! 🛸 Let's decode another hymn!",
                    }
                ]
                st.rerun()

    def _render_header(self) -> None:
        st.title("👽 NOTEX: Hymn Explorer")
        col1, col2 = st.columns([1, 2])

        with col1:
            if os.path.exists(self.AVATAR_FILE):
                st.image(self.AVATAR_FILE, caption="NOTEX v2.1", use_container_width=True)
            else:
                st.markdown(
                    """
                    <div style="background-color: #1E293B; border-radius: 15px; padding: 20px; text-align: center; border: 2px solid #38BDF8;">
                        <span style="font-size: 65px;">🤖</span><br>
                        <strong style="color: #38BDF8;">NOTEX v2.1</strong>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        with col2:
            st.markdown("### Mission: Fix My Memory! 🛠️")
            st.write(
                "Choose a hymn slot and difficulty tier to hear NOTEX's altered audio signal, "
                "then type the hymn name in the chat below to restore my memory banks."
            )

        st.markdown("---")

    def _handle_random_hymn_click(self, display_names: List[str]) -> None:
        """Callback that updates the selectbox session state before widget instantiation."""
        current = st.session_state.get("hymn_selector_box") or st.session_state.selected_hymn_name
        next_hymn, all_solved = self._pick_random_hymn(
            display_names=display_names,
            solved_hymns=st.session_state.solved_hymns,
            current_name=current,
        )
        if next_hymn:
            st.session_state.selected_hymn_name = next_hymn
            st.session_state["hymn_selector_box"] = next_hymn
            st.session_state.random_hymn_toast = (
                "All hymns solved! Picking a random replay hymn." if all_solved else None
            )

    def _render_hymn_decoder_section(self) -> HymnChallenge | None:
        self.hymn_repository.reload()
        hymns = self.hymn_repository.get_all()

        if not hymns:
            st.warning(
                "No batch-processed hymns found yet. Run `python process_hymns.py` first "
                "to generate `challenges_output/hymn_mapping.json`."
            )
            st.markdown("---")
            return None

        toast_msg = st.session_state.pop("random_hymn_toast", None)
        if toast_msg:
            st.toast(toast_msg)

        display_names = [h.display_name for h in hymns]
        if st.session_state.selected_hymn_name not in display_names:
            st.session_state.selected_hymn_name = display_names[0]

        if st.session_state.get("hymn_selector_box") not in display_names:
            st.session_state["hymn_selector_box"] = st.session_state.selected_hymn_name

        difficulty_options = ["Low", "Medium", "High"]
        if st.session_state.selected_difficulty not in difficulty_options:
            st.session_state.selected_difficulty = "Low"

        total_hymns = len(display_names)
        solved_count = sum(1 for name in display_names if name in st.session_state.solved_hymns)
        progress_ratio = solved_count / total_hymns if total_hymns > 0 else 0.0

        with st.container(border=True):
            st.subheader("🎧 Hymn Audio Decoder")
            st.caption(f"📊 **Decoded Progress:** {solved_count} / {total_hymns} hymns solved")
            st.progress(progress_ratio)

            pick_col, diff_col, rand_col = st.columns([2, 1.5, 1.2])

            with pick_col:
                chosen_display_name = st.selectbox(
                    "Select Hymn",
                    options=display_names,
                    key="hymn_selector_box",
                )
                st.session_state.selected_hymn_name = chosen_display_name

            with diff_col:
                chosen_difficulty = st.selectbox(
                    "Select Difficulty",
                    options=difficulty_options,
                    index=difficulty_options.index(st.session_state.selected_difficulty),
                    key="difficulty_selector_box",
                )
                st.session_state.selected_difficulty = chosen_difficulty

            with rand_col:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                st.button(
                    "🎲 Random Hymn",
                    use_container_width=True,
                    on_click=self._handle_random_hymn_click,
                    args=(display_names,),
                )

            selected_hymn = self.hymn_repository.get_by_display_name(
                st.session_state.selected_hymn_name
            )
            if selected_hymn is None:
                st.markdown("---")
                return None

            audio_path = selected_hymn.get_audio_path(chosen_difficulty)
            solved_badge = (
                " ✅ Solved" if selected_hymn.display_name in st.session_state.solved_hymns else ""
            )
            st.caption(
                f"🎯 **Active Target:** {selected_hymn.display_name}{solved_badge} — "
                f"**Difficulty:** {chosen_difficulty}"
            )

            if audio_path and os.path.exists(audio_path):
                st.markdown(f"**Warped Audio ({chosen_difficulty}):**")
                st.audio(audio_path, format="audio/mp3")
            else:
                st.error(
                    f"Audio file not found for {selected_hymn.display_name} ({chosen_difficulty})."
                )
            st.session_state.setdefault("hymn_hints", {})
            is_solved = selected_hymn.display_name in st.session_state.solved_hymns
            is_revealed = selected_hymn.display_name in st.session_state.revealed_hymns
            current_hint_level = st.session_state.hymn_hints.get(selected_hymn.display_name, 0)

            action_col1, action_col2 = st.columns(2)
            with action_col1:
                if not is_solved and not is_revealed:
                    hint_label = (
                        "💡 Hint: Word Count"
                        if current_hint_level == 0
                        else ("🔤 Hint: Starting Letters" if current_hint_level == 1 else "💡 Max Hints Shown")
                    )
                    if st.button(
                        hint_label,
                        key=f"hint_{selected_hymn.display_name}",
                        disabled=(current_hint_level >= 2),
                        use_container_width=True,
                    ):
                        st.session_state.hymn_hints[selected_hymn.display_name] = min(
                            current_hint_level + 1, 2
                        )
                        st.rerun()

            with action_col2:
                if not is_solved and not is_revealed:
                    if st.button(
                        "🔓 Reveal Original Hymn",
                        key=f"reveal_{selected_hymn.display_name}",
                        use_container_width=True,
                    ):
                        st.session_state.revealed_hymns.append(selected_hymn.display_name)
                        st.rerun()

            if current_hint_level > 0 and not is_solved and not is_revealed:
                hint_text = self._build_hymn_hint(selected_hymn, current_hint_level)
                st.info(f"💡 **Clue:** {hint_text}")

            if is_solved or is_revealed:
                st.success(f"📜 **Original Hymn:** {selected_hymn.clean_title}")
                if selected_hymn.original_file and os.path.exists(selected_hymn.original_file):
                    st.markdown("**Original Unedited Audio:**")
                    st.audio(selected_hymn.original_file, format="audio/mp3")

        st.markdown("---")
        return selected_hymn

    def _render_lyric_challenge_section(self) -> Challenge:
        idx = st.session_state.current_challenge_idx
        total = self.repository.count()
        challenge = self.repository.get_by_index(idx)

        nav_col1, nav_col2, nav_col3 = st.columns([1, 2, 1])
        with nav_col1:
            if st.button("⬅️ Previous", disabled=(idx == 0)):
                st.session_state.current_challenge_idx -= 1
                st.rerun()
        with nav_col2:
            st.markdown(
                f"<h4 style='text-align: center;'>{challenge.title}</h4>",
                unsafe_allow_html=True,
            )
        with nav_col3:
            if st.button("Next ➡️", disabled=(idx == total - 1)):
                st.session_state.current_challenge_idx += 1
                st.rerun()

        with st.container(border=True):
            st.caption(f"🎯 **Challenge Type:** {challenge.challenge_type}")
            st.markdown(f"**NOTEX Sings:**\n\n{challenge.notex_version}")
            st.info(f"❓ **NOTEX asks:** {challenge.question}")

            col_voice, col_hint = st.columns(2)
            with col_voice:
                if st.button("🗣️ Hear NOTEX Speak Challenge", key=f"speak_{challenge.id}"):
                    is_slow = challenge.id == 3
                    audio_bytes = get_voice_audio(challenge.spoken_text, slow=is_slow)
                    st.audio(audio_bytes, format="audio/mp3", autoplay=True)

            with col_hint:
                if st.button("💡 Need a Hint?", key=f"hint_{challenge.id}"):
                    st.warning(f"**Hint:** {challenge.hint}")

        st.markdown("---")
        return challenge

    def _handle_hymn_guess(self, hymn: HymnChallenge, user_input: str) -> str:
        if hymn.check_hymn_guess(user_input):
            difficulty = st.session_state.get("selected_difficulty", "Low")
            earned_points = ScoreService.get_points_for_difficulty(difficulty)

            if hymn.display_name not in st.session_state.solved_hymns:
                st.session_state.points += earned_points
                st.session_state.stars += 1
                st.session_state.solved_hymns.append(hymn.display_name)
                reward_text = (
                    f"\n\n🎉 **+{earned_points} Points ({difficulty}) & +1 Star ⭐ added to your score!** "
                    "Click **🎲 Random Hymn** or pick another hymn above!"
                )
                st.balloons()
            else:
                reward_text = "\n\n*(You already earned the star for this hymn—try another one!)*"

            return (
                f"✅ **BEEP-BOOP! SIGNAL DECODED!**\n\n"
                f"That was **{hymn.clean_title}**!{reward_text}"
            )

        return (
            "🤔 **Static interference—my audio sensors don't match that guess yet!**\n\n"
            "Try listening again, switching to **Low** difficulty first, or typing the hymn name."
        )

    def _handle_lyric_guess(self, challenge: Challenge, user_input: str) -> str:
        if challenge.check_answer(user_input):
            if challenge.id not in st.session_state.solved_challenges:
                st.session_state.points += ScoreService.POINTS_PER_CHALLENGE
                st.session_state.stars += 1
                st.session_state.solved_challenges.append(challenge.id)
                reward_text = (
                    "\n\n🎉 **+10 Points & +1 Star ⭐ added to your score!** "
                    "Click **Next ➡️** above for the next challenge!"
                )
                st.balloons()
            else:
                reward_text = (
                    "\n\n*(You already earned the star for this challenge—click "
                    "**Next ➡️** to try another one!)*"
                )

            return f"✅ **BEEP-BOOP! YOU GOT IT!**\n\n{challenge.correct_explanation}{reward_text}"

        return (
            "🤔 **Hmm, my sensors aren't sure about that one!**\n\n"
            "Try listening closely, or click **💡 Need a Hint?**!"
        )

    def _render_chat_section(self, active_target: HymnChallenge | Challenge | None) -> None:
        bot_avatar = self._get_bot_avatar()

        for message in st.session_state.messages:
            avatar_icon = bot_avatar if message["role"] == "assistant" else "🧑‍🚀"
            with st.chat_message(message["role"], avatar=avatar_icon):
                st.markdown(message["content"])

        if st.session_state.voice_enabled and st.session_state.latest_audio is not None:
            st.audio(st.session_state.latest_audio, format="audio/mp3", autoplay=True)
            st.session_state.latest_audio = None

        user_input = st.chat_input("Type the hymn name or mistake you found here...")

        if user_input:
            st.session_state.messages.append({"role": "user", "content": user_input})

            quick_reply = self._handle_quick_command(user_input)
            if quick_reply is not None:
                reply = quick_reply
            elif isinstance(active_target, HymnChallenge):
                reply = self._handle_hymn_guess(active_target, user_input)
            elif isinstance(active_target, Challenge):
                reply = self._handle_lyric_guess(active_target, user_input)
            else:
                reply = "Run `python process_hymns.py` first so I have hymns to decode!"

            st.session_state.messages.append({"role": "assistant", "content": reply})

            if st.session_state.voice_enabled:
                st.session_state.latest_audio = get_voice_audio(reply)

            st.rerun()

    def run(self) -> None:
        st.set_page_config(
            page_title="NOTEX - Alien Hymn Companion", page_icon="👽", layout="centered"
        )
        self._render_sidebar()
        self._render_header()

        if st.session_state.game_mode == "Hymn Audio Decoder":
            active_target = self._render_hymn_decoder_section()
        else:
            active_target = self._render_lyric_challenge_section()

        self._render_chat_section(active_target)


if __name__ == "__main__":
    app = NotexApp()
    app.run()