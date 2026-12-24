import dataclasses
import unittest

from streamlit.testing.v1 import AppTest

from tests.store_fakes import make_chunk
from ui.components.charts.drawing import (
    BAR,
    BAR_SIZE,
    CHART_HEIGHT,
    LINE,
    PIE,
    build_chart,
    chart_kinds,
    chart_png,
    chart_rows,
    vietnamese_number,
)
from ui.components.charts.maker import chartable
from ui.components.charts.table_data import Column, TableData

MONTHS = TableData(("Tháng 1", "Tháng 2"), (Column("Thu", "", (10, None)), Column("Chi", "", (4, 5))), False)
TARGETS = "| Mục | Mục tiêu | Thực tế |\n|---|---|---|\n| Giao hàng | 96 | 97 |\n| Tồn kho | 21 | 23 |"


def page(tables, question):
    from ui.components.charts.maker import render_chart_maker
    render_chart_maker(tables, "r1", question)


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
        self.assertEqual(
            chart_rows(MONTHS, MONTHS.columns[:1]),
            [{"label": "Tháng 1", "series": "Thu", "value": 10, "shown": "10"}])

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

        app.pills[0].set_value(["Mục tiêu", "Thực tế"]).run()

        self.assertEqual(len(charts(app)), 1)

    def test_columns_of_different_scales_get_a_chart_each(self):
        app = self.open(table_chunk(0, (
            "| Mục | SL | Giá |\n|---|---|---|\n"
            "| A | 6 | 18.600.000 |\n| B | 8 | 3.200.000 |")))

        app.pills[0].set_value(["SL", "Giá"]).run()

        self.assertEqual(len(charts(app)), 2)

    def test_question_chooses_the_columns_and_the_kind_it_names(self):
        both = self.open(table_chunk(0, TARGETS), question="Vẽ biểu đồ mục tiêu và thực tế")
        pie = self.open(table_chunk(0, TARGETS), question="Vẽ biểu đồ tròn cho thực tế")

        self.assertEqual(both.pills[0].value, ["Mục tiêu", "Thực tế"])
        self.assertEqual((pie.pills[0].value, pie.segmented_control[0].value), (["Thực tế"], PIE))

    def test_kind_that_no_longer_fits_goes_back_to_bars(self):
        app = self.open(table_chunk(0, TARGETS))
        app.segmented_control[0].set_value(PIE).run()

        app.pills[0].set_value(["Mục tiêu", "Thực tế"]).run()

        self.assertEqual(app.exception, [])
        self.assertEqual(app.segmented_control[0].value, BAR)

    def test_parts_of_one_table_across_pages_make_one_choice(self):
        first = dataclasses.replace(table_chunk(0, "| Tháng | Thu |\n|---|---|\n" + "\n".join(
            f"| Tháng {month} | {month * 10} |" for month in range(1, 9))),
            table_id="data/a.pdf#table-1", table_part=0, pages=(1,))
        second = dataclasses.replace(table_chunk(1, "| Tháng | Thu |\n|---|---|\n" + "\n".join(
            f"| Tháng {month} | {month * 10} |" for month in range(9, 13))),
            table_id="data/a.pdf#table-1", table_part=1, pages=(2,))

        choices = chartable([(1, first, "Báo cáo"), (1, second, "Báo cáo")])

        self.assertEqual(len(choices), 1)
        self.assertEqual(len(choices[0][2].labels), 12)
        self.assertIn("trang 1–2", choices[0][3])

    def test_different_tables_stay_separate_choices(self):
        first = dataclasses.replace(table_chunk(0, TARGETS), table_id="data/a.pdf#table-1", table_part=0)
        second = dataclasses.replace(table_chunk(1, TARGETS), table_id="data/a.pdf#table-2", table_part=0)

        self.assertEqual(len(chartable([(1, first, "Báo cáo"), (2, second, "Báo cáo")])), 2)

    def test_chart_draws_all_parts_of_one_table(self):
        first = dataclasses.replace(table_chunk(0, "| Tháng | Thu |\n|---|---|\n" + "\n".join(
            f"| Tháng {month} | {month * 10} |" for month in range(1, 9))),
            table_id="data/a.pdf#table-1", table_part=0)
        second = dataclasses.replace(table_chunk(1, "| Tháng | Thu |\n|---|---|\n" + "\n".join(
            f"| Tháng {month} | {month * 10} |" for month in range(9, 13))),
            table_id="data/a.pdf#table-1", table_part=1)
        app = self.open(first, second)

        self.assertEqual(app.exception, [])
        self.assertEqual(len(app.selectbox), 0)
        self.assertEqual(len(charts(app)), 1)

    def test_no_chartable_table_draws_nothing(self):
        app = self.open(make_chunk(0, "chỉ có chữ"))

        self.assertEqual(len(app.expander), 0)


if __name__ == "__main__":
    unittest.main()


class ChartCardTest(unittest.TestCase):
    def open(self, *chunks):
        tables = [(number, chunk, f"Bảng {number}") for number, chunk in enumerate(chunks, 1)]
        return AppTest.from_function(page, args=(tables, "")).run()

    def test_chart_can_be_downloaded_as_png(self):
        app = self.open(table_chunk(0, TARGETS))

        downloads = [button for button in app.get("download_button") if button.label == "Tải hình"]
        self.assertEqual(len(downloads), 1)
        data = TableData(("A", "B"), (Column("Thu", "", (1, 2)),), False)
        chart = build_chart(data, list(data.columns), BAR, {"Thu": "#257de0"})
        self.assertTrue(chart_png(chart).startswith(b"\x89PNG"))

    def test_pinned_chart_is_kept_for_the_report(self):
        from ui.components.charts.maker import PIN_BUTTON
        from ui.state.report import CHARTS_KEY
        app = self.open(table_chunk(0, TARGETS))

        [pin] = [button for button in app.button if button.label == PIN_BUTTON]
        pin.click().run()

        self.assertEqual(app.exception, [])
        [entry] = app.session_state[CHARTS_KEY]
        self.assertEqual((entry["kind"], entry["columns"]), (BAR, ("Mục tiêu",)))
        self.assertIn("Đã đưa vào báo cáo.", [caption.value for caption in app.caption])


class ChartScaleTest(unittest.TestCase):
    def test_bar_height_grows_with_the_number_of_rows(self):
        labels = tuple(f"Mục {index}" for index in range(30))
        values = tuple(index + 1 for index in range(30))
        data = TableData(labels, (Column("Số liệu", "", values),), False)

        tall = build_chart(data, list(data.columns), BAR, {"Số liệu": "#257de0"})
        months = TableData(("Tháng 1", "Tháng 2"), (Column("Thu", "", (10, 20)),), False)
        short = build_chart(months, list(months.columns), BAR, {"Thu": "#257de0"})

        height = tall.to_dict()["height"]
        self.assertGreaterEqual(height, 30 * BAR_SIZE)
        self.assertEqual(short.to_dict()["height"], CHART_HEIGHT)

    def test_pills_selecting_more_than_three_columns_uses_only_three(self):
        wide = ("| Mục | A | B | C | D | E |\n|---|---|---|---|---|---|\n"
                "| X | 1 | 2 | 3 | 4 | 5 |\n| Y | 2 | 3 | 4 | 5 | 6 |")
        tables = [(1, dataclasses.replace(make_chunk(0, wide), element_kinds=("table",)), "Bảng")]
        app = AppTest.from_function(page, args=(tables, "")).run()

        app.pills[0].set_value(["A", "B", "C", "D", "E"]).run()

        self.assertEqual(app.exception, [])
        [chart] = charts(app)
        import json
        spec = json.loads(chart.proto.spec)
        series = spec["encoding"]["color"]["scale"]["domain"]
        self.assertEqual(series, ["A", "B", "C"])
        self.assertIn("Chỉ vẽ tối đa 3 cột số liệu.", [caption.value for caption in app.caption])
