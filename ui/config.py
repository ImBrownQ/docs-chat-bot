"""Settings and texts the whole interface shares."""
from pathlib import Path

APP_NAME = "Trợ lý tài liệu"
STYLE_FILE = Path(__file__).with_name("style.css")
MAX_UPLOAD_MB = 50
# What users read when something fails; the technical reason goes to the logs only.
SERVICE_ERROR = "Trợ lý đang tạm gián đoạn. Bạn thử lại sau ít phút, nếu vẫn lỗi hãy báo người quản trị."
