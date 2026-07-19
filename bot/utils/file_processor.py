from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import aiohttp
from loguru import logger

from config.settings import settings


@dataclass(frozen=True, slots=True)
class ProcessedDocument:
    filename: str
    mime_type: str
    text: str
    char_count: int
    truncated: bool


class FileProcessor:
    """Скачивает и извлекает текст из документов (PDF, DOCX, TXT)."""

    MAX_CHARS = 12_000  # ~3k токенов, безопасный лимит для контекста

    SUPPORTED_MIME = {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "text/plain",
        "text/csv",
        "application/json",
    }

    SUPPORTED_EXT = {".pdf", ".docx", ".txt", ".csv", ".json", ".md"}

    async def process(
        self,
        bot_token: str,
        file_id: str,
        filename: str,
        file_size: int,
        mime_type: str | None,
    ) -> ProcessedDocument:
        """Скачивает файл и возвращает извлечённый текст."""
        if file_size > settings.max_document_bytes:
            raise ValueError(
                f"Файл слишком большой ({file_size / 1_048_576:.1f} МБ). "
                f"Максимум {settings.max_document_size_mb} МБ."
            )

        ext = Path(filename).suffix.lower()
        if ext not in self.SUPPORTED_EXT and mime_type not in self.SUPPORTED_MIME:
            raise ValueError(
                f"Неподдерживаемый формат файла: {ext or mime_type}\n"
                f"Поддерживаются: PDF, DOCX, TXT, CSV, JSON, MD"
            )

        raw = await self._download(bot_token, file_id)
        logger.info(f"Document downloaded | name={filename} | size={len(raw)} bytes")

        text = await self._extract_text(raw, ext, mime_type)
        truncated = len(text) > self.MAX_CHARS
        if truncated:
            text = text[: self.MAX_CHARS]

        return ProcessedDocument(
            filename=filename,
            mime_type=mime_type or "application/octet-stream",
            text=text,
            char_count=len(text),
            truncated=truncated,
        )

    async def _extract_text(
        self,
        raw: bytes,
        ext: str,
        mime_type: str | None,
    ) -> str:
        if ext == ".pdf" or mime_type == "application/pdf":
            return self._extract_pdf(raw)
        if ext == ".docx" or "wordprocessingml" in (mime_type or ""):
            return self._extract_docx(raw)
        # TXT, CSV, JSON, MD — читаем как текст
        for encoding in ("utf-8", "cp1251", "latin-1"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    def _extract_pdf(self, raw: bytes) -> str:
        import pdfplumber
        text_parts: list[str] = []
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
        return "\n\n".join(text_parts)

    def _extract_docx(self, raw: bytes) -> str:
        from docx import Document
        doc = Document(io.BytesIO(raw))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs)

    async def _download(self, bot_token: str, file_id: str) -> bytes:
        api_base = f"https://api.telegram.org/bot{bot_token}"
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{api_base}/getFile", params={"file_id": file_id}
            ) as resp:
                data = await resp.json()
                if not data.get("ok"):
                    raise RuntimeError(f"getFile failed: {data}")
                file_path = data["result"]["file_path"]

            async with session.get(
                f"https://api.telegram.org/file/bot{bot_token}/{file_path}"
            ) as resp:
                return await resp.read()


file_processor = FileProcessor()
