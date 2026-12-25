"""Choose the source table chunks a chart may use and capture them when the answer is saved."""

TABLE_KIND = "table"
CHART_WORDS = ("biểu đồ", "đồ thị", "chart")


def asks_for_chart(question):
    folded = (question or "").casefold()
    return any(word in folded for word in CHART_WORDS)


def is_table_chunk(chunk):
    return TABLE_KIND in chunk.element_kinds


def _loaded_chunks(source, load_chunks, cache):
    if source not in cache:
        cache[source] = tuple(load_chunks(source) or ())
    return cache[source]


def _all_source_tables(answer, load_chunks):
    cache = {}
    selected = []
    seen = set()
    for retrieved in answer.chunks:
        if retrieved.source in cache:
            continue
        loaded = _loaded_chunks(retrieved.source, load_chunks, cache)
        tables = [chunk for chunk in loaded if is_table_chunk(chunk)]
        if not tables:
            tables = [chunk for chunk in answer.chunks
                      if chunk.source == retrieved.source and is_table_chunk(chunk)]
        for chunk in tables:
            if chunk.chunk_id not in seen:
                seen.add(chunk.chunk_id)
                selected.append(chunk)
    return tuple(selected)


def _related_table_parts(source, table_id, cited, answer, load_chunks, cache):
    loaded = _loaded_chunks(source, load_chunks, cache)
    related = [chunk for chunk in loaded
               if is_table_chunk(chunk) and chunk.source == source and chunk.table_id == table_id]
    if related:
        return related
    related = [chunk for chunk in answer.chunks
               if is_table_chunk(chunk) and chunk.source == source and chunk.table_id == table_id]
    return related or [cited]


def _cited_tables(answer, load_chunks):
    cache = {}
    selected = []
    seen = set()
    for _number, cited in answer.citations:
        if not is_table_chunk(cited):
            continue
        if cited.table_id:
            table_key = (cited.source, cited.table_id)
        else:
            table_key = (cited.source, cited.chunk_id)
        if table_key in seen:
            continue
        seen.add(table_key)
        if cited.table_id:
            parts = _related_table_parts(cited.source, cited.table_id, cited, answer, load_chunks, cache)
        else:
            parts = [cited]
        for chunk in parts:
            if chunk.chunk_id not in {item.chunk_id for item in selected}:
                selected.append(chunk)
    return tuple(selected)


def chart_table_chunks(question, answer, load_chunks):
    """Every part of the tables a chart may use, in reading order: all tables of the retrieved sources when
    the question asks for a chart, else only the cited tables."""
    if answer is None:
        return ()
    if asks_for_chart(question):
        return _all_source_tables(answer, load_chunks)
    return _cited_tables(answer, load_chunks)
