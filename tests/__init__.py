"""Shared test setup."""
import logging

from streamlit.logger import get_logger


class NoScriptRunContextWarning(logging.Filter):
    """Drop AppTest's bare-mode warning; it repeats on every widget and hides real failures."""

    def filter(self, record):
        return "missing ScriptRunContext" not in record.getMessage()


get_logger("streamlit.runtime.scriptrunner_utils.script_run_context").addFilter(NoScriptRunContextWarning())
