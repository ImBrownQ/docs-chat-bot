"""Converters (path -> markdown) for libraries that each live in their own virtual environment.
Used only by library_worker. Every converter keeps the library local: no cloud service."""
import os
import subprocess
import sys
import tempfile

TESSDATA_DIRECTORY = os.path.abspath(".venvs/tessdata")
SECONDS_PER_FILE_LIMIT = 300             # a hung converter must not stall the whole comparison


def script_of_this_environment(name):
    return os.path.join(os.path.dirname(sys.executable), name)


def mineru_tier(path, pdf_tier):
    """MinerU parses Office files only at its 'flash' tier."""
    if path.lower().endswith(".pdf"):
        return pdf_tier
    return "flash"


def marker_environment(environment):
    """macOS: Marker renders Office files with Homebrew libraries (pango) that are not on the default path."""
    return dict(environment, DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib")


class PaddleConverter:
    def __init__(self, **model_choice):
        from paddleocr import PPStructureV3

        self.pipeline = PPStructureV3(use_doc_orientation_classify=True, use_doc_unwarping=False,
                                      use_formula_recognition=False, use_chart_recognition=False,
                                      **model_choice)

    def __call__(self, path):
        pages = []
        for result in self.pipeline.predict(path):
            pages.append(result.markdown["markdown_texts"])
        return "\n\n".join(pages)


class MarkerConverter:
    """Command line with its default mode (fast on CPU/MPS). Each file reloads the models."""

    def __call__(self, path):
        command = [script_of_this_environment("marker_single"), "--stdout", path]
        completed = subprocess.run(command, capture_output=True, text=True, check=True,
                                   timeout=SECONDS_PER_FILE_LIMIT, env=marker_environment(os.environ))
        return completed.stdout


class MinerUConverter:
    """Local batch command (never --remote). Each file reloads the models."""

    def __init__(self, tier):
        self.tier = tier

    def __call__(self, path):
        environment = dict(os.environ, MINERU_TELEMETRY_DISABLED="1")
        with tempfile.TemporaryDirectory() as folder:
            command = [script_of_this_environment("mineru-kit"), "parse", path,
                       "-o", folder, "--tier", mineru_tier(path, self.tier)]
            subprocess.run(command, capture_output=True, check=True, env=environment,
                           timeout=SECONDS_PER_FILE_LIMIT)
            stem = os.path.splitext(os.path.basename(path))[0]
            with open(os.path.join(folder, stem + ".md"), encoding="utf-8") as file:
                return file.read()


def element_markdown(element):
    """Tables keep their structure only in the HTML field."""
    table_html = getattr(element.metadata, "text_as_html", None)
    return table_html or element.text


class UnstructuredConverter:
    def __init__(self):
        from unstructured.partition.auto import partition

        os.environ["TESSDATA_PREFIX"] = TESSDATA_DIRECTORY
        self.partition = partition

    def __call__(self, path):
        elements = self.partition(filename=path, strategy="hi_res", languages=["vie", "eng"],
                                  infer_table_structure=True)
        return "\n\n".join(element_markdown(element) for element in elements)
