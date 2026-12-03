"""Tables drawn without rules: find_tables cannot see them, but their cells share a baseline
inside one text block and their columns line up over consecutive rows."""
from ingestion.pdf.geometry import center_y, union_rects
from ingestion.pdf.models import LayoutItem
from ingestion.pdf.tables import table_to_markdown

BASELINE_TOLERANCE = 3              # points between cell centers of the same row
COLUMN_TOLERANCE = 3                # points between left edges of the same column
MAX_ROW_PITCH_RATIO = 4             # distance between row centers, relative to the font size
MIN_CELLS = 2
MIN_ROWS = 2
MAX_CELL_LENGTH = 40                # longer cells are more likely columns of prose


def is_same_row(first, line):
    if first.block_index != line.block_index:
        return False
    return abs(center_y(first) - center_y(line)) <= BASELINE_TOLERANCE


def cell_position(line):
    return line.visual_rect.x0


def split_into_rows(lines):
    rows = []
    for line in lines:
        if rows and is_same_row(rows[-1][0], line):
            rows[-1].append(line)
        else:
            rows.append([line])
    for row in rows:
        row.sort(key=cell_position)
    return rows


def is_candidate_row(row):
    if len(row) < MIN_CELLS:
        return False
    for cell in row:
        if len(cell.text) > MAX_CELL_LENGTH:
            return False
    return True


def continues_table(previous_row, row):
    if len(previous_row) != len(row):
        return False
    for above, below in zip(previous_row, row):
        if abs(above.visual_rect.x0 - below.visual_rect.x0) > COLUMN_TOLERANCE:
            return False
    pitch = center_y(row[0]) - center_y(previous_row[0])
    return 0 < pitch <= MAX_ROW_PITCH_RATIO * row[0].font_size


def find_table_runs(rows):
    runs = []
    current = []
    for row in rows:
        if not is_candidate_row(row):
            runs.append(current)
            current = []
            continue
        if current and not continues_table(current[-1], row):
            runs.append(current)
            current = []
        current.append(row)
    runs.append(current)
    return [run for run in runs if len(run) >= MIN_ROWS]


def run_to_item(run):
    texts = []
    rects = []
    for row in run:
        texts.append([cell.text for cell in row])
        rects.extend(cell.visual_rect for cell in row)
    return LayoutItem("table", table_to_markdown(texts), union_rects(rects))


def extract_borderless_tables(lines):
    """Returns (lines left over, table LayoutItems)."""
    table_items = []
    used_lines = []
    for run in find_table_runs(split_into_rows(lines)):
        table_items.append(run_to_item(run))
        for row in run:
            used_lines.extend(row)
    remaining_lines = [line for line in lines if line not in used_lines]
    return remaining_lines, table_items
