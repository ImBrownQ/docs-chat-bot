import unittest
from types import SimpleNamespace

from eval.library_worker import DoclingConverter, convert_one


class RecordingDocument:
    def __init__(self):
        self.options = None

    def export_to_markdown(self, **options):
        self.options = options
        return "markdown"


def broken_converter(path):
    raise ValueError("cannot read")


class TestConvertOne(unittest.TestCase):
    def test_a_failing_file_is_recorded_not_raised(self):
        record = convert_one(broken_converter, "a.pdf")
        self.assertEqual((record["markdown"], record["error"]), ("", "ValueError: cannot read"))


class TestDoclingConverter(unittest.TestCase):
    def test_export_keeps_text_nested_under_pictures(self):
        # a scanned page classified as one picture holds all its OCR text under that picture
        document = RecordingDocument()
        converter = DoclingConverter.__new__(DoclingConverter)
        converter.converter = SimpleNamespace(convert=lambda path: SimpleNamespace(document=document))
        self.assertEqual(converter("a.pdf"), "markdown")
        self.assertEqual(document.options, {"traverse_pictures": True})


if __name__ == "__main__":
    unittest.main()
