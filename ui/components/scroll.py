"""Bring a new question into view, once.

Streamlit's own scrolling follows the bottom of the page whenever its height changes, so opening the sources
threw the reader to the end. The chat page turns it off (see st.bottom there) and scrolls only for a question."""
import streamlit as st

ASKED = "asked"
ANSWERED = "answered"
SLOT_KEY_PREFIX = "scroll-to-question-"     # hidden in style.css, so that the slot takes no room
# The answer comes seconds later: the page then moves only if the reader still has the question in view.
SCRIPT = """<script>
/* {step} {number} */
(() => {{
  const avatars = document.querySelectorAll('[data-testid="stChatMessageAvatarUser"]');
  const question = avatars[avatars.length - 1]?.closest('[data-testid="stChatMessage"]');
  if (!question) return;
  const box = question.getBoundingClientRect();
  const inView = box.bottom > 0 && box.top < window.innerHeight;
  if ("{step}" === "answered" && !inView) return;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  question.scrollIntoView({{block: "start", behavior: calm ? "auto" : "smooth"}});
}})();
</script>"""


def scroll_to_question(slot, step, number):
    """slot: an st.empty() above the chat, so that filling it moves nothing.
    step: ASKED or ANSWERED.
    number: makes each script new, as the browser does not run the same one twice."""
    with slot.container(key=SLOT_KEY_PREFIX + step):
        st.html(SCRIPT.format(step=step, number=number), unsafe_allow_javascript=True)
