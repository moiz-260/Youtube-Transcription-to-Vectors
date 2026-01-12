import os
import re
from typing import List, Dict, Optional
from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec
from langchain_openai import OpenAIEmbeddings
import hashlib
import tiktoken
import math

load_dotenv()

class TokenBasedChunker:
    """
    Token-based chunking with equal distribution and overlap
    - Heading-based: Extracts Heading 1 from DOCX
    - Fixed token chunks: Uses tiktoken for accurate counting
    - Equal distribution: Splits evenly (not max first, remainder last)
    - 50 token overlap: Context preservation between chunks
    """
    
    def __init__(
        self, 
        max_chunk_tokens: int = 600,
        overlap_tokens: int = 50,
        model_name: str = "text-embedding-ada-002"
    ):
        self.max_chunk_tokens = max_chunk_tokens
        self.overlap_tokens = overlap_tokens
        self.model_name = model_name
        
        print(f"📦 Loading tiktoken encoder for {model_name}...")
        try:
            self.encoder = tiktoken.encoding_for_model(model_name)
        except:
            self.encoder = tiktoken.get_encoding("cl100k_base")
        
        print(f"✅ Encoder loaded: {self.encoder.name}")
        print(f"   Max tokens per chunk: {max_chunk_tokens}")
        print(f"   Overlap tokens: {overlap_tokens}")
        
        self.LAST_CONTENT_MARKER = "Yaad aati rahegi"
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text using tiktoken"""
        tokens = self.encoder.encode(text)
        return len(tokens)


        
    
    def parse_docx_with_auto_headings(self, docx_path: str) -> List[Dict[str, str]]:
        """
        Extract Heading 1 paragraphs as section headings
        Everything after "Yaad aati rahegi" uses [No Heading]
        """
        try:
            from docx import Document
        except ImportError:
            raise ImportError("❌ python-docx not installed! Install with: pip install python-docx")
        
        print(f"\n📄 Reading DOCX: {docx_path}")
        doc = Document(docx_path)
        print(f"📊 Total paragraphs: {len(doc.paragraphs)}")
        
        sections = []
        current_heading = None
        current_content = []
        found_end_marker = False
        heading_count = 0
        
        print(f"\n🔍 Extracting Heading 1 style paragraphs...")
        
        for para in doc.paragraphs:
            para_text = para.text.strip()
            
            if not para_text:
                if current_heading:
                    current_content.append('')
                continue
            
            if not found_end_marker and self.LAST_CONTENT_MARKER.lower() in para_text.lower():
                found_end_marker = True
                if current_heading:
                    current_content.append(para_text)
                
                if current_heading and current_content:
                    content_text = '\n'.join(current_content).strip()
                    if content_text:
                        sections.append({
                            'heading': current_heading,
                            'text': content_text
                        })
                        heading_count += 1
                
                current_heading = "[No Heading]"
                current_content = []
                continue
            
            if found_end_marker:
                current_content.append(para_text)
                continue
            
            is_heading = self._is_heading_1_paragraph(para)
            
            if is_heading:
                # Save previous section
                if current_heading and current_content:
                    content_text = '\n'.join(current_content).strip()
                    if content_text:
                        sections.append({
                            'heading': current_heading,
                            'text': content_text
                        })
                        heading_count += 1
                
                # Start new section
                current_heading = para_text
                current_content = []
                print(f"   ✓ Heading {heading_count + 1}: {para_text[:70]}...")
            else:
                if current_heading:
                    current_content.append(para_text)
                else:
                    if not current_content:
                        current_heading = "[No Heading]"
                        current_content = []
                    current_content.append(para_text)
        
        # Save last section
        if current_heading and current_content:
            content_text = '\n'.join(current_content).strip()
            if content_text:
                sections.append({
                    'heading': current_heading,
                    'text': content_text
                })
                heading_count += 1
        
        print(f"\n✅ Extracted {heading_count} sections")
        return sections
    
    def _is_heading_1_paragraph(self, para) -> bool:
        """Check if paragraph is Heading 1 or Title style"""
        style_name = para.style.name.lower()
        
        # Check for Heading 1
        if 'heading 1' in style_name or style_name == 'heading1':
            return True
        
        # Check for Title
        if style_name == 'title':
            return True
        
        # Exclude "Tab"
        text = para.text.strip().lower()
        if 'tab' in text and len(text.split()) <= 3:
            return False
        
        return False
    
    def fixed_token_chunk_with_heading(
        self, 
        heading: str, 
        content: str
    ) -> List[Dict[str, str]]:
        """
        Chunk content using fixed token sizes with equal distribution and overlap
        
        Algorithm:
        1. Count total tokens
        2. If <= max_chunk_tokens: single chunk
        3. If > max_chunk_tokens: 
           - Calculate number of chunks needed
           - Distribute tokens equally across chunks
           - Add overlap between consecutive chunks
        """
        # Encode content to tokens
        content_tokens = self.encoder.encode(content)
        total_tokens = len(content_tokens)
        
        # If content fits in one chunk, return as-is
        if total_tokens <= self.max_chunk_tokens:
            return [{
                'heading': heading,
                'text': content,
                'text_with_heading': f"{heading}\n\n{content}",
                'token_count': total_tokens
            }]
        
        # Calculate how many chunks we need
        # We need enough chunks so that when distributed equally, each <= max_chunk_tokens
        num_chunks = math.ceil(total_tokens / self.max_chunk_tokens)
        
        # Calculate tokens per chunk (equal distribution)
        tokens_per_chunk = total_tokens / num_chunks
        tokens_per_chunk = math.ceil(tokens_per_chunk)
        
        print(f"   📊 Section '{heading[:50]}...': {total_tokens} tokens → {num_chunks} chunks (~{tokens_per_chunk} tokens each)")
        
        chunks = []
        start_idx = 0
        
        for i in range(num_chunks):
            # Calculate end index for this chunk
            if i == num_chunks - 1:
                # Last chunk: take all remaining tokens
                end_idx = total_tokens
            else:
                # Not last chunk: take tokens_per_chunk tokens
                end_idx = start_idx + tokens_per_chunk
            
            # Extract tokens for this chunk
            chunk_tokens = content_tokens[start_idx:end_idx]
            
            # Decode tokens back to text
            chunk_text = self.encoder.decode(chunk_tokens)
            
            # Create chunk object
            chunks.append({
                'heading': heading,
                'text': chunk_text,
                'text_with_heading': f"{heading}\n\n{chunk_text}",
                'token_count': len(chunk_tokens)
            })
            
            # Move start index for next chunk
            # Subtract overlap so next chunk includes last N tokens of this chunk
            start_idx = end_idx - self.overlap_tokens
            
            # Ensure we don't go backwards
            if start_idx < 0:
                start_idx = 0
        
        return chunks
    
    def process_transcript(self, file_path: str, is_docx: bool = True) -> List[Dict[str, str]]:
        """
        Complete pipeline: DOCX → sections → token-based chunks
        """
        if not is_docx:
            raise ValueError("Only DOCX files supported. Use is_docx=True")
        
        # Parse DOCX
        sections = self.parse_docx_with_auto_headings(file_path)
        
        # Chunk each section with token-based splitting
        print(f"\n✂️ Chunking {len(sections)} sections with token-based splitting...")
        all_chunks = []
        
        for section in sections:
            section_chunks = self.fixed_token_chunk_with_heading(
                heading=section['heading'],
                content=section['text']
            )
            all_chunks.extend(section_chunks)
        
        print(f"\n✅ Created {len(all_chunks)} chunks total")
        
        # Show statistics
        from collections import Counter
        heading_counts = Counter([c['heading'] for c in all_chunks])
        token_counts = [c['token_count'] for c in all_chunks]
        
        print(f"\n📊 Chunk Statistics:")
        print(f"   Total chunks: {len(all_chunks)}")
        print(f"   Unique headings: {len(heading_counts)}")
        print(f"   Avg chunks per heading: {len(all_chunks) / len(heading_counts):.1f}")
        print(f"   Avg tokens per chunk: {sum(token_counts) / len(token_counts):.1f}")
        print(f"   Min tokens: {min(token_counts)}")
        print(f"   Max tokens: {max(token_counts)}")
        
        return all_chunks


class PineconeUploader:
    """Upload chunks to Pinecone with simplified metadata"""
    
    def __init__(self, index_name: str = "sheela-assistant", clear_existing: bool = False):
        self.index_name = index_name
        PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
        self.pc = Pinecone(api_key=PINECONE_API_KEY)
        self._setup_index(clear_existing)
        self.embeddings = OpenAIEmbeddings(model="text-embedding-ada-002")
    
    def _setup_index(self, clear_existing: bool = False):
        """Create or clear Pinecone index"""
        existing = [idx.name for idx in self.pc.list_indexes()]
        
        if self.index_name in existing:
            if clear_existing:
                print(f"🗑️ Deleting existing index: {self.index_name}")
                self.pc.delete_index(self.index_name)
                import time
                time.sleep(5)
                existing.remove(self.index_name)
            else:
                print(f"📊 Using existing index: {self.index_name}")
                self.index = self.pc.Index(self.index_name)
                stats = self.index.describe_index_stats()
                print(f"   Current vectors: {stats['total_vector_count']}")
                return
        
        if self.index_name not in existing:
            print(f"📦 Creating new index: {self.index_name}")
            self.pc.create_index(
                name=self.index_name,
                dimension=1536,
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1")
            )
        
        self.index = self.pc.Index(self.index_name)
    
    def _ensure_metadata_size(self, metadata: Dict, max_size_bytes: int = 40000) -> Dict:
        """Ensure metadata doesn't exceed Pinecone's 40KB limit"""
        import json
        
        json_str = json.dumps(metadata, ensure_ascii=False)
        size_bytes = len(json_str.encode('utf-8'))
        
        if size_bytes <= max_size_bytes:
            return metadata
        
        # Truncate context if too large
        if 'context' in metadata:
            # Leave room for heading and other fields (~5KB)
            max_context_bytes = max_size_bytes - 5000
            max_chars = max_context_bytes // 3  # Conservative estimate for UTF-8
            metadata['context'] = metadata['context'][:max_chars]
        
        # Truncate heading if still too large
        json_str = json.dumps(metadata, ensure_ascii=False)
        size_bytes = len(json_str.encode('utf-8'))
        
        if size_bytes > max_size_bytes and 'heading' in metadata:
            max_heading_chars = 500
            metadata['heading'] = metadata['heading'][:max_heading_chars]
        
        return metadata
    
    def upload_chunks(self, chunks: List[Dict[str, str]], clear_before_upload: bool = False, file_name: str = "unknown"):
        """
        Upload chunks to Pinecone

        Metadata:
        - heading
        - context (full chunk text)
        - file_name
        """

        if clear_before_upload:
            print("🗑️ Clearing all vectors...")
            self.index.delete(delete_all=True)

        print(f"\n🚀 Uploading {len(chunks)} chunks to Pinecone...")

        batch_size = 100
        failed_chunks = []

        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            batch_num = i // batch_size + 1
            total_batches = (len(chunks) - 1) // batch_size + 1
            print(f"📦 Batch {batch_num}/{total_batches}...")

            ids = []
            texts_to_embed = []
            metadatas = []

            for chunk in batch:
                # Create stable content-based ID
                chunk_id = self._create_content_based_id(
                    chunk["heading"],
                    chunk["text"]
                )

                # Text sent to embedding model
                text_with_heading = chunk["text_with_heading"]

                # Metadata (NOW includes file_name)
                metadata = {
                    "heading": chunk["heading"],
                    "context": chunk["text"],
                    "source": file_name
                }

                # Ensure Pinecone metadata size safety
                metadata = self._ensure_metadata_size(metadata)

                ids.append(chunk_id)
                texts_to_embed.append(text_with_heading)
                metadatas.append(metadata)

            try:
                # Embed batch
                embeds = self.embeddings.embed_documents(texts_to_embed)

                vectors = [
                    {
                        "id": ids[j],
                        "values": embeds[j],
                        "metadata": metadatas[j]
                    }
                    for j in range(len(embeds))
                ]

                self.index.upsert(vectors=vectors)

            except Exception as e:
                print(f"   ⚠️ Batch upload failed: {str(e)[:100]}")

                # Fallback: upload chunks individually
                for j, chunk in enumerate(batch):
                    try:
                        chunk_id = ids[j]
                        text_with_heading = texts_to_embed[j]
                        metadata = metadatas[j]

                        # Safety truncation for embeddings
                        if len(text_with_heading) > 8000:
                            heading_part = chunk["heading"] + "\n\n"
                            max_content = 8000 - len(heading_part)
                            truncated_text = chunk["text"][:max_content]
                            text_with_heading = heading_part + truncated_text

                        embed = self.embeddings.embed_documents([text_with_heading])

                        vector = [{
                            "id": chunk_id,
                            "values": embed[0],
                            "metadata": metadata
                        }]

                        self.index.upsert(vectors=vector)

                    except Exception as chunk_error:
                        print(
                            f"   ✗ Failed: {chunk['heading'][:40]}... "
                            f"- {str(chunk_error)[:50]}"
                        )
                        failed_chunks.append(chunk)

        # Final index stats
        stats = self.index.describe_index_stats()
        print("\n✅ Upload complete!")
        print(f"📊 Total vectors in index: {stats['total_vector_count']}")

        if failed_chunks:
            print(f"⚠️ {len(failed_chunks)} chunks failed to upload")

    
    def _create_content_based_id(self, heading: str, text: str) -> str:
        """
        Create stable ID based on heading + first 100 chars of content
        This ensures same content = same ID across runs
        """
        # Use heading + first part of content for uniqueness
        content_sample = text[:100] if len(text) > 100 else text
        id_source = f"{heading}_{content_sample}"
        
        # Create hash
        hash_obj = hashlib.md5(id_source.encode())
        return f"chunk_{hash_obj.hexdigest()[:16]}"


def main():
    """
    Complete pipeline with token-based chunking
    """
    print("="*70)
    print("🎯 TOKEN-BASED CHUNKING WITH EQUAL DISTRIBUTION")
    print("="*70)
    
    # Initialize chunker
    chunker = TokenBasedChunker(
        max_chunk_tokens=600,    # Max tokens per chunk
        overlap_tokens=50,       # Overlap between chunks
        model_name="text-embedding-ada-002"
    )
    
    # Process DOCX file
    file_path = r'c:\Users\Mergestack\Desktop\Trancript\data\Transcriptions - wisdom , YT.docx'
    file_name = os.path.basename(file_path)
    
    print("\n" + "="*70)
    print("📄 PROCESSING DOCUMENT")
    print("="*70)
    
    chunks = chunker.process_transcript(file_path, is_docx=True)
    
    # Preview first 5 chunks
    print("\n" + "="*70)
    print("📄 PREVIEW: First 5 chunks")
    print("="*70)
    
    for i, chunk in enumerate(chunks[:5], 1):
        print(f"\n--- Chunk {i} ---")
        print(f"Heading: {chunk['heading'][:80]}...")
        print(f"Token count: {chunk['token_count']}")
        print(f"Text preview: {chunk['text'][:150]}...")
        print(f"Has overlap: {'Yes' if i > 1 else 'First chunk'}")
    
    # Show metadata structure
    print("\n" + "="*70)
    print("📋 METADATA STRUCTURE (Simplified)")
    print("="*70)
    print("Each chunk will have:")
    print("  • heading: The section heading")
    print("  • context: Full chunk text")
    print("  ✗ NO chunk_index")
    print("  ✗ NO method field")
    
    # Upload option
    print("\n" + "="*70)
    response = input("Upload to Pinecone? (yes/no): ")
    
    if response.lower() == 'yes':
        uploader = PineconeUploader(
            index_name="sheela-assistant",
            clear_existing=True
        )
        uploader.upload_chunks(chunks, file_name=file_name)
    else:
        print("✅ Processing complete! Upload skipped.")


if __name__ == "__main__":
    main()