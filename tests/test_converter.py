import os
import subprocess
import unittest
from unittest import mock

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import TesseractCliOcrOptions

from ingestion.documents.converter import OCR_LANGUAGES, build_converter, check_tesseract
from ingestion.models import ParseError


def lists_languages(*languages):
    def run(command, **options):
        output = "List of available languages (3):\n" + "\n".join(languages) + "\n"
        return subprocess.CompletedProcess(command, 0, stdout=output, stderr="")
    return run


def command_not_found(command, **options):
    raise FileNotFoundError(command[0])


def accept(tessdata_directory):
    return None


class TestCheckTesseract(unittest.TestCase):
    def test_missing_command(self):
        with self.assertRaisesRegex(ParseError, "Tesseract"):
            check_tesseract(None, run=command_not_found)

    def test_missing_vietnamese_data(self):
        with self.assertRaisesRegex(ParseError, "vie"):
            check_tesseract(None, run=lists_languages("eng", "osd"))

    def test_all_languages_present(self):
        check_tesseract(None, run=lists_languages("eng", "osd", "vie"))

    def test_missing_orientation_data(self):
        with self.assertRaisesRegex(ParseError, "osd"):
            check_tesseract(None, run=lists_languages("eng", "vie"))

    def test_unloadable_language_data(self):
        # a wrong download is listed by name, then Tesseract silently reads with the other language
        def run(command, **options):
            if "--list-langs" in command:
                return lists_languages("eng", "osd", "vie")(command)
            failed = command[command.index("-l") + 1] == "vie"
            message = "Failed loading language 'vie'" if failed else ""
            return subprocess.CompletedProcess(command, int(failed), stdout="", stderr=message)

        with self.assertRaisesRegex(ParseError, "vie"):
            check_tesseract(None, run=run)

    def test_directory_is_passed_to_tesseract(self):
        commands = []

        def run(command, **options):
            commands.append(command)
            return lists_languages("eng", "osd", "vie")(command)

        check_tesseract("/data", run=run)
        self.assertEqual(commands[0][-2:], ["--tessdata-dir", "/data"])


class TestBuildConverter(unittest.TestCase):
    def ocr_options(self, converter):
        return converter.format_to_options[InputFormat.PDF].pipeline_options.ocr_options

    @mock.patch.dict(os.environ, {}, clear=False)
    def test_converter_uses_tesseract(self):
        os.environ.pop("TESSDATA_PREFIX", None)
        options = self.ocr_options(build_converter(check=accept))
        self.assertIsInstance(options, TesseractCliOcrOptions)
        self.assertEqual(options.lang, list(OCR_LANGUAGES))
        self.assertFalse(options.force_full_page_ocr)
        self.assertIsNone(options.path)

    @mock.patch.dict(os.environ, {}, clear=False)
    def test_directory_is_set_for_docling_too(self):
        options = self.ocr_options(build_converter("/data", check=accept))
        self.assertEqual((options.path, os.environ["TESSDATA_PREFIX"]), ("/data", "/data"))

    @mock.patch.dict(os.environ, {"TESSDATA_PREFIX": "/from-environment"})
    def test_directory_falls_back_to_the_environment(self):
        self.assertEqual(self.ocr_options(build_converter(check=accept)).path, "/from-environment")


if __name__ == "__main__":
    unittest.main()
