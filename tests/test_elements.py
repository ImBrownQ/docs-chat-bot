import unicodedata
import unittest

from docling_core.types.doc import (
    BoundingBox,
    CoordOrigin,
    DocItemLabel,
    DoclingDocument,
    PictureMeta,
    ProvenanceItem,
    Size,
    TableCell,
    TableData,
    TabularChartMetaField,
)
from docling_core.types.doc.common.content_layer import ContentLayer

from ingestion.documents.elements import elements_from_document


def two_row_table():
    cells = []
    for row, text in enumerate(("K", "9")):
        cells.append(TableCell(text=text, start_row_offset_idx=row, end_row_offset_idx=row + 1,
                               start_col_offset_idx=0, end_col_offset_idx=1))
    return TableData(num_rows=2, num_cols=1, table_cells=cells)


def one_cell_table(text):
    cell = TableCell(text=text, start_row_offset_idx=0, end_row_offset_idx=1,
                     start_col_offset_idx=0, end_col_offset_idx=1)
    return TableData(num_rows=1, num_cols=1, table_cells=[cell])


def build_document():
    document = DoclingDocument(name="x")
    document.add_title("Tiêu đề")
    document.add_heading("Mục 1", level=1)
    document.add_list_item("gạch đầu dòng")
    picture = document.add_picture()
    document.add_text(label=DocItemLabel.TEXT, text="chữ trong ảnh", parent=picture)
    document.add_text(label=DocItemLabel.TEXT, text="ghi chú slide", content_layer=ContentLayer.NOTES)
    document.add_text(label=DocItemLabel.TEXT, text="chân trang", content_layer=ContentLayer.FURNITURE)
    return document


class TestElementsFromDocument(unittest.TestCase):
    def setUp(self):
        self.elements = elements_from_document(build_document(), "a.pdf")
        self.texts = [element.text for element in self.elements]

    def test_kinds_in_reading_order(self):
        first = [(element.kind, element.text) for element in self.elements[:3]]
        self.assertEqual(first, [("heading", "Tiêu đề"), ("heading", "Mục 1"), ("list", "gạch đầu dòng")])

    def test_heading_path(self):
        self.assertEqual(self.elements[2].heading_path, ("Tiêu đề", "Mục 1"))
        self.assertEqual(self.elements[1].heading_path, ("Tiêu đề",))

    def test_text_under_picture_is_kept(self):
        self.assertIn("chữ trong ảnh", self.texts)

    def test_speaker_notes_kept_and_furniture_dropped(self):
        self.assertIn("ghi chú slide", self.texts)
        self.assertNotIn("chân trang", self.texts)

    def test_empty_items_are_skipped(self):
        self.assertNotIn("", self.texts)

    def test_without_provenance(self):
        self.assertIsNone(self.elements[0].page)
        self.assertIsNone(self.elements[0].bbox)
        self.assertEqual(self.elements[0].source, "a.pdf")


class TestTables(unittest.TestCase):
    def test_table_is_markdown(self):
        document = DoclingDocument(name="x")
        document.add_table(data=two_row_table())
        element = elements_from_document(document, "a.docx")[0]
        self.assertEqual(element.kind, "table")
        for expected in ("|", "K", "9", "\n"):
            self.assertIn(expected, element.text)

    def test_chart_data_becomes_a_table(self):
        document = DoclingDocument(name="x")
        picture = document.add_picture()
        picture.meta = PictureMeta(tabular_chart=TabularChartMetaField(chart_data=two_row_table()))
        elements = elements_from_document(document, "a.pptx")
        self.assertEqual([element.kind for element in elements], ["table"])
        self.assertIn("9", elements[0].text)
        self.assertNotIn("<!--", elements[0].text)


    def test_rich_cell_text_is_not_repeated_after_table(self):
        # as Docling builds DOCX tables with formatted cells: the cell text also hangs under the table
        document = DoclingDocument(name="x")
        table = document.add_table(data=one_cell_table("Mức"))
        cell_group = document.add_group(parent=table)
        document.add_text(label=DocItemLabel.TEXT, text="Mức", parent=cell_group)
        elements = elements_from_document(document, "a.docx")
        self.assertEqual([element.kind for element in elements], ["table"])
        self.assertEqual(all_text(elements).count("Mức"), 1)


class TestTableNormalization(unittest.TestCase):
    def test_table_text_is_nfc(self):
        document = DoclingDocument(name="x")
        document.add_table(data=one_cell_table(unicodedata.normalize("NFD", "Tiền lương")))
        self.assertIn("Tiền lương", elements_from_document(document, "a.xlsx")[0].text)


def all_text(elements):
    return " ".join(element.text for element in elements)


class TestCaptions(unittest.TestCase):
    def test_table_caption_is_not_repeated(self):
        document = DoclingDocument(name="x")
        table = document.add_table(data=two_row_table())
        caption = document.add_text(label=DocItemLabel.CAPTION, text="Bảng 1", parent=table)
        table.captions.append(caption.get_ref())
        elements = elements_from_document(document, "a.pdf")
        self.assertEqual(all_text(elements).count("Bảng 1"), 1)
        self.assertEqual([element.kind for element in elements], ["table"])

    def test_chart_caption_outside_the_chart_is_not_repeated(self):
        # as Docling builds XLSX charts: the caption is a sibling, referenced from the picture
        document = DoclingDocument(name="x")
        caption = document.add_text(label=DocItemLabel.CAPTION, text="Ngân sách")
        picture = document.add_picture()
        picture.meta = PictureMeta(tabular_chart=TabularChartMetaField(chart_data=two_row_table()))
        picture.captions.append(caption.get_ref())
        self.assertEqual(all_text(elements_from_document(document, "a.xlsx")).count("Ngân sách"), 1)

    def test_plain_picture_caption_is_kept(self):
        document = DoclingDocument(name="x")
        caption = document.add_text(label=DocItemLabel.CAPTION, text="Hình 1")
        picture = document.add_picture()
        picture.captions.append(caption.get_ref())
        elements = elements_from_document(document, "a.pdf")
        self.assertEqual([(element.kind, element.text) for element in elements], [("paragraph", "Hình 1")])


class TestProvenance(unittest.TestCase):
    def test_page_and_top_left_bbox(self):
        document = DoclingDocument(name="x")
        document.add_page(page_no=1, size=Size(width=100, height=200))
        box = BoundingBox(l=10, t=190, r=50, b=170, coord_origin=CoordOrigin.BOTTOMLEFT)
        document.add_text(label=DocItemLabel.TEXT, text="a",
                          prov=ProvenanceItem(page_no=1, bbox=box, charspan=(0, 1)))
        element = elements_from_document(document, "a.pdf")[0]
        self.assertEqual((element.page, element.bbox), (1, (10, 10, 50, 30)))


if __name__ == "__main__":
    unittest.main()
