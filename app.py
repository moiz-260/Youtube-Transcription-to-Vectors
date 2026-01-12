import os
import re
import hashlib
from typing import List, Dict, Optional
import numpy as np
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv

load_dotenv()


class ExactHeadingChunker:
    """
    Auto heading extraction from DOCX + semantic chunking
    """

    def __init__(
        self,
        max_chunk_size: int = 1000,
        similarity_threshold: float = 0.65,
        min_chunk_size: int = 200
    ):
        self.max_chunk_size = max_chunk_size
        self.similarity_threshold = similarity_threshold
        self.min_chunk_size = min_chunk_size

        print("📦 Loading semantic model...")
        self.semantic_model = SentenceTransformer("all-MiniLM-L6-v2")

    # ---------------- DOCX PARSING ---------------- #

    def parse_docx_with_auto_headings(self, docx_path: str) -> List[Dict[str, str]]:
        from docx import Document

        print(f"\n📄 Reading DOCX: {docx_path}")
        doc = Document(docx_path)

        sections = []
        current_heading = None
        current_content = []

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            if self._is_heading_1_paragraph(para):
                if current_heading and current_content:
                    sections.append({
                        "heading": current_heading,
                        "text": "\n".join(current_content).strip()
                    })

                current_heading = text
                current_content = []
            else:
                if not current_heading:
                    current_heading = "[No Heading]"
                current_content.append(text)

        if current_heading and current_content:
            sections.append({
                "heading": current_heading,
                "text": "\n".join(current_content).strip()
            })

        print(f"✅ Sections extracted: {len(sections)}")
        return sections

    def _is_heading_1_paragraph(self, para) -> bool:
        style = para.style.name.lower()
        return style in {"heading 1", "title"}

    # ---------------- SEMANTIC CHUNKING ---------------- #

    def semantic_chunk_with_heading(
        self,
        heading: str,
        content: str,
        source: str,
        adaptive_chunk_size: Optional[int] = None
    ) -> List[Dict[str, str]]:

        max_size = adaptive_chunk_size or self.max_chunk_size
        sentences = self._split_sentences(content)

        if not sentences:
            return []

        embeddings = self.semantic_model.encode(sentences)

        chunks = []
        current = [sentences[0]]
        size = len(sentences[0])

        for i in range(1, len(sentences)):
            sim = self._cosine_similarity(embeddings[i - 1], embeddings[i])
            sent = sentences[i]

            if sim < self.similarity_threshold or size + len(sent) > max_size:
                if size >= self.min_chunk_size:
                    chunks.append(self._build_chunk(heading, current, source, len(chunks)))
                    current = [sent]
                    size = len(sent)
                else:
                    current.append(sent)
                    size += len(sent)
            else:
                current.append(sent)
                size += len(sent)

        if current:
            chunks.append(self._build_chunk(heading, current, source, len(chunks)))

        return chunks

    def _build_chunk(self, heading, sentences, source, idx):
        text = " ".join(sentences)
        return {
            "source": source,
            "heading": heading,
            "text": text,
            "text_with_heading": f"{heading}\n\n{text}",
            "chunk_index": idx,
            "method": "semantic"
        }

    def _split_sentences(self, text: str) -> List[str]:
        return [s.strip() for s in re.split(r'(?<=[.!?।])\s+', text) if s.strip()]

    def _cosine_similarity(self, a, b):
        return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

    # ---------------- PIPELINE ---------------- #

    def process_transcript(self, file_path: str) -> List[Dict[str, str]]:
        source = os.path.basename(file_path)
        sections = self.parse_docx_with_auto_headings(file_path)

        all_chunks = []
        for sec in sections:
            all_chunks.extend(
                self.semantic_chunk_with_heading(
                    heading=sec["heading"],
                    content=sec["text"],
                    source=source
                )
            )

        print(f"✅ Total chunks created: {len(all_chunks)}")
        return all_chunks
from pinecone import Pinecone, ServerlessSpec
from langchain_openai import OpenAIEmbeddings
import json


class PineconeUploader:
    def __init__(self, index_name="youtube-transcriptions", clear_existing=False):
        self.pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
        self.index_name = index_name
        self.embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
        self._setup_index(clear_existing)

    def _setup_index(self, clear_existing):
        existing = [i.name for i in self.pc.list_indexes()]

        if self.index_name in existing and clear_existing:
            self.pc.delete_index(self.index_name)

        if self.index_name not in existing:
            self.pc.create_index(
                name=self.index_name,
                dimension=1536,
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1")
            )

        self.index = self.pc.Index(self.index_name)

    def upload_chunks(self, chunks: List[Dict]):
        print(f"🚀 Uploading {len(chunks)} chunks")

        vectors = []
        for c in chunks:
            full_text = c["text"]
            preview = full_text[:2000]
            text_hash = hashlib.sha256(full_text.encode()).hexdigest()

            metadata = {
                "source": c["source"],
                "heading": c["heading"][:500],
                "preview_text": preview,
                "text_hash": text_hash,
                "chunk_index": c["chunk_index"],
                "method": c["method"]
            }

            vectors.append({
                "id": self._stable_id(c),
                "values": self.embeddings.embed_documents([c["text_with_heading"]])[0],
                "metadata": metadata
            })

        self.index.upsert(vectors)
        print("✅ Upload complete")

    def _stable_id(self, c):
        key = f"{c['source']}_{c['heading']}_{c['chunk_index']}"
        return "chunk_" + hashlib.md5(key.encode()).hexdigest()[:16]
def main():
    chunker = ExactHeadingChunker()

    file_path = r"c:\Users\Mergestack\Desktop\Trancript\data\cleaned_transcript.docx"
    chunks = chunker.process_transcript(file_path)

    uploader = PineconeUploader(clear_existing=True)
    uploader.upload_chunks(chunks)


if __name__ == "__main__":
    main()
