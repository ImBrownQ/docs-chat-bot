import json
from dataclasses import asdict, dataclass, field

DATA_DIRECTORY = "data"                             # question sources are relative to it
GOLDEN_QUESTIONS = "eval/golden_questions.json"
SAMPLE_QUESTIONS = "eval/sample_questions.json"


@dataclass
class Question:
    id: str
    question: str
    answer: str
    source: str                 # path relative to the data directory
    evidence: list              # strings that must appear together in one retrieved unit
    kind: str                   # summary | note | table_row | appendix_code | ledger | ...
    requires: str               # text | ocr | vlm
    answer_evidence: list = field(default_factory=list)   # strings a right answer contains; [] = not scored by string


def save_questions(questions, path):
    records = [asdict(question) for question in questions]
    with open(path, "w", encoding="utf-8") as file:
        json.dump(records, file, ensure_ascii=False, indent=2)
        file.write("\n")


def load_questions(path):
    with open(path, encoding="utf-8") as file:
        records = json.load(file)
    return [Question(**record) for record in records]
