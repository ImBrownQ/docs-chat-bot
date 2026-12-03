project/
├── ingestion/ # parse, chunk, embed, lưu vào vector DB
├── retrieval/ # tìm kiếm, (hybrid, rerank sau này)
├── generation/ # ghép prompt, gọi LLM
├── api/ # FastAPI
├── ui/ # Streamlit/Chainlit
├── eval/ # bộ câu hỏi mẫu + đáp án
└── data/ # tài liệu mẫu
