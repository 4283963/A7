import os
from typing import Tuple, List
from pypdf import PdfReader
from docx import Document
from .schemas import TextSegment
import uuid


class TextExtractor:
    @staticmethod
    def extract_from_pdf(file_path: str) -> Tuple[str, List[TextSegment]]:
        reader = PdfReader(file_path)
        full_text = ""
        segments = []
        current_pos = 0

        for page_num, page in enumerate(reader.pages):
            page_text = page.extract_text() or ""
            full_text += page_text + "\n\n"

            paragraphs = page_text.split('\n\n')
            para_pos = 0
            for para in paragraphs:
                if para.strip():
                    segment = TextSegment(
                        id=str(uuid.uuid4()),
                        text=para.strip(),
                        start_index=current_pos + para_pos,
                        end_index=current_pos + para_pos + len(para),
                        page=page_num + 1
                    )
                    segments.append(segment)
                para_pos += len(para) + 2

            current_pos += len(page_text) + 2

        return full_text.strip(), segments

    @staticmethod
    def extract_from_docx(file_path: str) -> Tuple[str, List[TextSegment]]:
        doc = Document(file_path)
        full_text = ""
        segments = []
        current_pos = 0

        for para_num, para in enumerate(doc.paragraphs):
            para_text = para.text
            if para_text.strip():
                full_text += para_text + "\n\n"
                segment = TextSegment(
                    id=str(uuid.uuid4()),
                    text=para_text.strip(),
                    start_index=current_pos,
                    end_index=current_pos + len(para_text)
                )
                segments.append(segment)
                current_pos += len(para_text) + 2

        return full_text.strip(), segments

    @staticmethod
    def extract_from_txt(file_path: str) -> Tuple[str, List[TextSegment]]:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        segments = []
        paragraphs = content.split('\n\n')
        current_pos = 0

        for para in paragraphs:
            if para.strip():
                segment = TextSegment(
                    id=str(uuid.uuid4()),
                    text=para.strip(),
                    start_index=current_pos,
                    end_index=current_pos + len(para)
                )
                segments.append(segment)
            current_pos += len(para) + 2

        return content.strip(), segments

    @classmethod
    def extract(cls, file_path: str) -> Tuple[str, List[TextSegment]]:
        _, ext = os.path.splitext(file_path.lower())

        if ext == '.pdf':
            return cls.extract_from_pdf(file_path)
        elif ext in ['.docx', '.doc']:
            return cls.extract_from_docx(file_path)
        elif ext == '.txt':
            return cls.extract_from_txt(file_path)
        else:
            raise ValueError(f"Unsupported file format: {ext}")
