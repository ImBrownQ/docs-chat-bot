"""An LLM decides whether a note/summary answer says everything the expected answer says.

String matching cannot score a paraphrase. Checked on 20 hand-labelled note/summary answers
(eval/reports/hand_labels-2026-12-21.json): qwen3.8:27b-mlx agreed 20/20, qwen3.5:9b-mlx 13/20,
string matching 15/20."""
import os

from pydantic import BaseModel, Field

JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "qwen3.8:27b-mlx")
JUDGED_KINDS = {"note", "summary"}
JUDGE_PROMPT = (
    "Bạn chấm câu trả lời của một trợ lý hỏi đáp tài liệu. Câu trả lời là ĐÚNG khi nó nêu đủ mọi ý "
    "trong đáp án chuẩn; diễn đạt khác hoặc có thêm ý khác vẫn là đúng. Thiếu bất kỳ ý nào của đáp án chuẩn, "
    "hoặc nêu sai số liệu, là SAI."
)


class Verdict(BaseModel):
    correct: bool = Field(description="true nếu câu trả lời nêu đủ mọi ý của đáp án chuẩn")


def judge_messages(question, answer_text):
    user_content = (f"Câu hỏi: {question.question}\n\nĐáp án chuẩn: {question.answer}\n\n"
                    f"Câu trả lời cần chấm: {answer_text}")
    return [{"role": "system", "content": JUDGE_PROMPT}, {"role": "user", "content": user_content}]


def judge_answer(chat, question, answer_text):
    verdict = chat.with_structured_output(Verdict).invoke(judge_messages(question, answer_text))
    return verdict.correct
