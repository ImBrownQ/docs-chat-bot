import os

from eval.reference_text import reference_text
from eval.text_match import contains_evidence


def missing_evidence(question, text):
    missing = []
    for evidence in question.evidence:
        if not contains_evidence(text, evidence):
            missing.append(evidence)
    return missing


def find_unsupported(questions, data_directory):
    """{question id: missing evidence} for 'text' questions. OCR/VLM ones cannot be checked this way."""
    texts = {}
    unsupported = {}
    for question in questions:
        if question.requires != "text":
            continue
        if question.source not in texts:
            texts[question.source] = reference_text(os.path.join(data_directory, question.source))
        missing = missing_evidence(question, texts[question.source])
        if missing or not question.evidence:
            unsupported[question.id] = missing
    return unsupported
