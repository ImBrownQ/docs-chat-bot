import dataclasses
import unittest

from streamlit.testing.v1 import AppTest

from tests.store_fakes import make_chunk
from ui.components.charts.drawing import BAR, LINE, PIE, chart_kinds, chart_rows, vietnamese_number
from ui.components.charts.table_data import Column, TableData

MONTHS = TableData(("Tháng 1", "Tháng 2"), (Column("Thu", "", (10, None)), Column("Chi", "", (4, 5))), False)
TARGETS = "| Mục | Mục tiêu | Thực tế |\n|---|---|---|\n| Giao hàng | 96 | 97 |\n| Tồn kho | 21 | 23 |"


def page(tables, question):
    from ui.components.charts.maker import render_chart_maker
    render_chart_maker(tables, "r1", question, opened=True)


def table_chunk(index, text):
    return dataclasses.replace(make_chunk(index, text), element_kinds=("table",))


def charts(app):
    return app.get("vega_lite_chart")


class ChartKindsTest(unittest.TestCase):
    def test_line_only_over_time(self):
        self.assertIn(LINE, chart_kinds(MONTHS, MONTHS.columns[1:]))
        self.assertNotIn(LINE, chart_kinds(TableData(("A", "B"), MONTHS.columns, False), MONTHS.columns))

    def test_pie_needs_one_complete_positive_column(self):
        parts = TableData(("A", "B"), (), False)
        self.assertIn(PIE, chart_kinds(parts, [Column("Thu", "", (1, 2))]))
        self.assertNotIn(PIE, chart_kinds(parts, [Column("Thu", "", (1, -2))]))
        self.assertNotIn(PIE, chart_kinds(parts, [Column("Thu", "", (1, None))]))
        self.assertNotIn(PIE, chart_kinds(parts, MONTHS.columns))

    def test_rows_leave_gaps_out(self):
        self.assertEqual(chart_rows(MONTHS, MONTHS.columns[:1]), [{"label": "Tháng 1", "series": "Thu", "value": 10, "shown": "10"}])

    def test_numbers_are_written_the_vietnamese_way(self):
        shown = [vietnamese_number(value) for value in (18600000, 1234.5, -0.1, 0)]
        self.assertEqual(shown, ["18.600.000", "1.234,5", "-0,1", "0"])


class ChartMakerTest(unittest.TestCase):
    def open(self, *chunks, question=""):
        tables = [(number, chunk, f"Bảng {number}") for number, chunk in enumerate(chunks, 1)]
        return AppTest.from_function(page, args=(tables, question)).run()

    def test_first_column_is_drawn_as_bars(self):
        app = self.open(table_chunk(0, TARGETS))

        self.assertEqual(app.exception, [])
        self.assertEqual(len(charts(app)), 1)
        self.assertEqual(app.segmented_control[0].value, BAR)

    def test_two_columns_of_one_scale_share_a_chart(self):
        app = self.open(table_chunk(0, TARGETS))

        app.multiselect[0].set_value(["Mục tiêu", "Thực tế"]).run()

        self.assertEqual(len(charts(app)), 1)

    def test_columns_of_different_scales_get_a_chart_each(self):
        app = self.open(table_chunk(0, "| Mục | SL | Giá |\n|---|---|---|\n| A | 6 | 18.600.000 |\n| B | 8 | 3.200.000 |"))

        app.multiselect[0].set_value(["SL", "Giá"]).run()

        self.assertEqual(len(charts(app)), 2)

    def test_question_chooses_the_columns_and_the_kind_it_names(self):
        both = self.open(table_chunk(0, TARGETS), question="Vẽ biểu đồ mục tiêu và thực tế")
        pie = self.open(table_chunk(0, TARGETS), question="Vẽ biểu đồ tròn cho thực tế")

        self.assertEqual(both.multiselect[0].value, ["Mục tiêu", "Thực tế"])
        self.assertEqual((pie.multiselect[0].value, pie.segmented_control[0].value), (["Thực tế"], PIE))

    def test_kind_that_no_longer_fits_goes_back_to_bars(self):
        app = self.open(table_chunk(0, TARGETS))
        app.segmented_control[0].set_value(PIE).run()

        app.multiselect[0].set_value(["Mục tiêu", "Thực tế"]).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.segmented_control[0].value, BAR)

    def test_no_chartable_table_draws_nothing(self):
        app = self.open(make_chunk(0, "chỉ có chữ"))

        self.assertEqual(len(app.expander), 0)


if __name__ == "__main__":
    unittest.main()
