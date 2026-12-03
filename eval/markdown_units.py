"""Turning parser output (markdown or plain text) into comparable retrieval units."""
import html
import re
import statistics

FENCE = "```"
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
INLINED_IMAGE = re.compile(r"!\[[^\]]*\]\(data:[^)]*\)")  # images written into the markdown as base64
HTML_TAG = re.compile(r"</?[a-zA-Z][^<>]*>")          # some parsers write tables as HTML
HEADING_MARK = re.compile(r"(?m)^#{1,6}\s+")
EMPHASIS_UNDERSCORE = re.compile(r"(?<!\S)_(?=\S)|(?<=\S)_(?!\S)")
ESCAPED_CHAR = re.compile(r"\\([\\_*#\[\]()|.\-+!])")


def split_markdown_blocks(markdown):
    """Blocks separated by blank lines; a fenced code block is always a single block."""
    blocks = []
    current = []
    in_fence = False
    for line in markdown.split("\n"):
        is_fence = line.startswith(FENCE)
        ends_block = not in_fence and (is_fence or not line.strip())
        if ends_block and current:
            blocks.append("\n".join(current))
            current = []
        if is_fence:
            in_fence = not in_fence
        if line.strip() or in_fence:
            current.append(line)
        if is_fence and not in_fence:
            blocks.append("\n".join(current))
            current = []
    if current:
        blocks.append("\n".join(current))
    return blocks


def strip_markdown(text):
    """Remove formatting marks so a parser is judged on content, not on markdown syntax."""
    text = COMMENT.sub("", text)
    text = INLINED_IMAGE.sub("", text)
    text = text.replace(FENCE, "").replace("**", "").replace("`", "").replace("<br>", " ")
    text = HTML_TAG.sub(" ", text)
    text = HEADING_MARK.sub("", text)
    text = EMPHASIS_UNDERSCORE.sub("", text)
    text = ESCAPED_CHAR.sub(r"\1", text)
    return html.unescape(text)


def unit_stats(units_by_source):
    """(number of units, median length, longest length) in characters."""
    lengths = []
    for units in units_by_source.values():
        lengths.extend(len(unit) for unit in units)
    if not lengths:
        return (0, 0, 0)
    return (len(lengths), int(statistics.median(lengths)), max(lengths))
