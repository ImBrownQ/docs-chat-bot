"""Turns the golden dataset manifest into questions with evidence strings."""
import os
import re

from eval.question import Question

IMAGE_ONLY_MODES = {"image_only", "rotated_image_only", "image_only_low_resolution"}
# Places where the dataset's files disagree with its manifest, found by eval.validation.
NOT_IN_FILE = {
    "gs_xlsx_01_cong_no_phai_thu-summary",
    "gs_xlsx_05_theo_doi_don_mua-summary",
    "gs_xlsx_08_pipeline_kinh_doanh-summary",
}
# hidden text runs past the page edge, so normal extraction cuts the end of the sentence
TEXT_LAYER_INCOMPLETE = {"gs_pdf_07_phieu_kiem_tra_scan_ocr-summary"}
SUMMARY_PHRASE_WORDS = 4
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-ỸĐ])")


def split_sentences(text):
    return SENTENCE_BOUNDARY.split(text.strip())


def edge_words(sentence, from_start):
    words = sentence.rstrip(".!?").split()
    if from_start:
        return " ".join(words[:SUMMARY_PHRASE_WORDS])
    return " ".join(words[-SUMMARY_PHRASE_WORDS:])


def summary_phrases(summary):
    """Opening words of the summary plus closing words of every sentence: all of it must be kept
    together, without depending on how a parser formats the middle."""
    sentences = split_sentences(summary)
    candidates = [edge_words(sentences[0], from_start=True)]
    for sentence in sentences:
        candidates.append(edge_words(sentence, from_start=False))
    return list(dict.fromkeys(candidates))


def base_requirement(entry):
    if entry["mode"] in IMAGE_ONLY_MODES:
        return "ocr"
    return "text"


def make_question(entry, folder, suffix, question, answer, evidence, kind, requires=None, answer_evidence=None):
    stem = os.path.splitext(entry["path"])[0]
    return Question(
        id=f"{stem}-{suffix}",
        question=question,
        answer=answer,
        source=f"{folder}/{entry['path']}",
        evidence=evidence,
        kind=kind,
        requires=requires or base_requirement(entry),
        answer_evidence=answer_evidence or [],
    )


def prose_questions(entry, folder):
    title = entry["title"]
    summary = make_question(entry, folder, "summary", f"Nội dung chính của '{title}' là gì?",
                            entry["summary"], summary_phrases(entry["summary"]), "summary")
    note = make_question(entry, folder, "note", f"'{title}' có lưu ý gì cần thực hiện hoặc ghi nhớ?",
                         entry["note"], split_sentences(entry["note"]), "note")
    return [summary, note]


def column_titles(entry):
    """A native chart stores series names and categories, but no title for the category column."""
    if entry.get("metric_object") == "native_chart":
        return entry["heads"][1:]
    return entry["heads"]


def row_question(entry, folder, index, row):
    heads = entry["heads"]
    columns = " và ".join(heads[1:])
    text = f"Trong '{entry['title']}', {columns} của {heads[0]} '{row[0]}' là bao nhiêu?"
    pairs = [f"{head}: {value}" for head, value in zip(heads[1:], row[1:], strict=True)]
    values = [str(value) for value in row]
    evidence = column_titles(entry) + values    # without the column names the numbers cannot be interpreted
    asked_values = values[1:]                   # row[0] is already in the question
    return make_question(entry, folder, f"row{index}", text, "; ".join(pairs), evidence, "table_row",
                         answer_evidence=asked_values)


def appendix_question(entry, folder):
    text = f"Mã phụ lục bản chụp trong '{entry['title']}' là gì?"
    code = entry["scan"]
    return make_question(entry, folder, "appendix", text, code, [code], "appendix_code", "ocr",
                         answer_evidence=[code])


def ledger_questions(entry, folder):
    ledger = entry["ledger"]
    questions = []
    for suffix, label, key in (("first", "đầu tiên", "first_id"), ("last", "cuối cùng", "last_id")):
        text = f"Mã bản ghi {label} trong sheet '{ledger['sheet']}' của '{entry['title']}' là gì?"
        value = ledger[key]
        questions.append(make_question(entry, folder, f"ledger-{suffix}", text, value, [value], "ledger",
                                       answer_evidence=[value]))
    return questions


def entry_questions(entry, folder):
    questions = prose_questions(entry, folder)
    for index, row in enumerate(entry["rows"], start=1):
        questions.append(row_question(entry, folder, index, row))
    if "scan" in entry:
        questions.append(appendix_question(entry, folder))
    if "ledger" in entry:
        questions.extend(ledger_questions(entry, folder))
    return questions


def apply_known_issues(questions):
    kept = []
    for question in questions:
        if question.id in NOT_IN_FILE:
            continue
        if question.id in TEXT_LAYER_INCOMPLETE:
            question.requires = "ocr"
        kept.append(question)
    return kept


def build_questions(entries, folder):
    questions = []
    for entry in entries:
        questions.extend(entry_questions(entry, folder))
    return apply_known_issues(questions)
