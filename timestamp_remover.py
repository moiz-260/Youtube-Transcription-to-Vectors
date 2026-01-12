import re
from typing import Optional, List
import os

class AdvancedTimestampRemover:
    """
    Advanced timestamp removal with multiple PDF extraction methods
    Handles complex layouts and preserves text structure
    """
    
    def __init__(self):
        self.patterns = self._compile_patterns()
    
    def _compile_patterns(self):
        """Compile all timestamp regex patterns"""
        return [
            re.compile(r'\(\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\)'),
            re.compile(r'\[\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\]'),
            re.compile(r'<\d{1,2}:\d{2}:\d{2}(?:\.\d+)?>'),
            re.compile(r'\[\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\s*[-→—]\s*\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\]'),
            re.compile(r'\b\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\s*[-–—]\s*\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\b'),
            re.compile(r'\b\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?\b'),
            re.compile(r'^\s*\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\s*', re.MULTILINE),
        ]
    
    def remove_timestamps(self, text: str) -> str:
        """Remove all timestamp formats from text"""
        if not text:
            return ""
        
        cleaned_text = text
        for pattern in self.patterns:
            cleaned_text = pattern.sub('', cleaned_text)
        
        cleaned_text = self._cleanup_whitespace(cleaned_text)
        return cleaned_text
    
    def _cleanup_whitespace(self, text: str) -> str:
        """Clean up excessive whitespace"""
        text = re.sub(r' +', ' ', text)
        text = re.sub(r'(?m)^\s+|\s+$', '', text)
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = '\n'.join(line for line in text.split('\n') if line.strip())
        return text.strip()
    
    def _fix_broken_lines(self, text: str) -> str:
     
        lines = text.split('\n')
        fixed_lines = []
        current_sentence = []
        
        for line in lines:
            line = line.strip()
            if not line:
                if current_sentence:
                    fixed_lines.append(' '.join(current_sentence))
                    current_sentence = []
                continue
            
            if self._is_likely_heading(line):
                if current_sentence:
                    fixed_lines.append(' '.join(current_sentence))
                    current_sentence = []
                fixed_lines.append('')
                fixed_lines.append(line)
                fixed_lines.append('')
            else:
                current_sentence.append(line)
                
                if line.endswith(('.', '!', '?', '।')): 
                    fixed_lines.append(' '.join(current_sentence))
                    current_sentence = []
        
        if current_sentence:
            fixed_lines.append(' '.join(current_sentence))
        
        return '\n'.join(fixed_lines)
    
    def _is_likely_heading(self, line: str) -> bool:
        """
        Detect if a line is likely a heading
        """
        clean_line = re.sub(r'[^\w\s]', '', line)
        
        is_short = len(line.split()) <= 8
        is_capitalized = line[0].isupper() if line else False
        has_pipes = '|' in line
        is_all_caps = line.isupper() if len(line) > 2 else False
        contains_numbers = bool(re.search(r'\d+', line))
        
        heading_keywords = ['tarot', 'numerology', 'prediction', 'mulank', 'शीला', 'bajaj']
        has_keyword = any(keyword in line.lower() for keyword in heading_keywords)
        
        if has_pipes:  
            return True
        if is_all_caps and is_short:
            return True
        if is_short and (has_keyword or contains_numbers):
            return True
        
        return False
    
    def process_pdf_method1_pypdf2(self, pdf_path: str) -> str:
        """Method 1: PyPDF2 (basic)"""
        try:
            import PyPDF2
            print("📖 Method 1: Using PyPDF2...")
            
            with open(pdf_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text_parts = []
                
                for page_num, page in enumerate(pdf_reader.pages):
                    if (page_num + 1) % 100 == 0:
                        print(f"   Processing page {page_num + 1}...")
                    text_parts.append(page.extract_text())
                
                return '\n\n'.join(text_parts)
        except Exception as e:
            print(f"❌ PyPDF2 failed: {e}")
            return None
    
    def process_pdf_method2_pdfplumber(self, pdf_path: str) -> str:
        """Method 2: pdfplumber (better layout preservation)"""
        try:
            import pdfplumber
            print("📖 Method 2: Using pdfplumber...")
            
            text_parts = []
            with pdfplumber.open(pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages):
                    if (page_num + 1) % 100 == 0:
                        print(f"   Processing page {page_num + 1}...")
                    text_parts.append(page.extract_text())
            
            return '\n\n'.join(text_parts)
        except Exception as e:
            print(f"❌ pdfplumber failed: {e}")
            return None
    
    def process_pdf_method3_pymupdf(self, pdf_path: str) -> str:
        """Method 3: PyMuPDF/fitz (best for complex layouts)"""
        try:
            import fitz 
            print("📖 Method 3: Using PyMuPDF...")
            
            doc = fitz.open(pdf_path)
            text_parts = []
            
            for page_num in range(len(doc)):
                if (page_num + 1) % 100 == 0:
                    print(f"   Processing page {page_num + 1}...")
                page = doc[page_num]
                text_parts.append(page.get_text())
            
            doc.close()
            return '\n\n'.join(text_parts)
        except Exception as e:
            print(f"❌ PyMuPDF failed: {e}")
            return None
    
    def process_pdf_smart(self, pdf_path: str, output_path: Optional[str] = None) -> str:
        """
        Smart PDF processing - tries multiple methods and picks the best
        """
        print(f"📄 Reading PDF: {pdf_path}")
        print("="*60)
        
        methods = [
            ('PyMuPDF (fitz)', self.process_pdf_method3_pymupdf),
            ('pdfplumber', self.process_pdf_method2_pdfplumber),
            ('PyPDF2', self.process_pdf_method1_pypdf2),
        ]
        
        raw_text = None
        method_used = None
        
        # Try each method until one works
        for method_name, method_func in methods:
            try:
                raw_text = method_func(pdf_path)
                if raw_text and len(raw_text.strip()) > 100:
                    method_used = method_name
                    print(f"✅ Successfully extracted using {method_name}")
                    break
            except Exception as e:
                continue
        
        if not raw_text:
            raise Exception("❌ All PDF extraction methods failed!")
        
        print(f"\n📊 Raw extraction stats:")
        print(f"   Characters: {len(raw_text):,}")
        print(f"   Lines: {len(raw_text.splitlines()):,}")
        
        # Step 1: Remove timestamps
        print(f"\n🧹 Removing timestamps...")
        cleaned_text = self.remove_timestamps(raw_text)
        
        # Step 2: Fix broken lines (THIS IS THE KEY STEP!)
        print(f"🔧 Fixing broken text structure...")
        fixed_text = self._fix_broken_lines(cleaned_text)
        
        print(f"\n📊 Final stats:")
        print(f"   Characters: {len(fixed_text):,}")
        print(f"   Lines: {len(fixed_text.splitlines()):,}")
        
        # Save to file
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(fixed_text)
            print(f"\n💾 Saved to: {output_path}")
        
        return fixed_text
    
    def preview_output(self, text: str, num_lines: int = 30):
        """Preview first N lines of output"""
        lines = text.split('\n')[:num_lines]
        print("\n" + "="*60)
        print("📄 PREVIEW OF CLEANED TEXT:")
        print("="*60)
        for i, line in enumerate(lines, 1):
            print(f"{i:3d}: {line}")
        print("="*60)
    
    def process_docx(self, docx_path: str, output_path: Optional[str] = None) -> str:
        """
        Process DOCX file - removes timestamps while preserving headings and formatting
        """
        try:
            from docx import Document
        except ImportError:
            raise ImportError("❌ python-docx not installed! Install with: pip install python-docx")
        
        print(f"📄 Reading DOCX: {docx_path}")
        print("="*60)
        
        # Load the document
        doc = Document(docx_path)
        
        print(f"📊 Document stats:")
        print(f"   Paragraphs: {len(doc.paragraphs)}")
        
        # Count timestamps before removal
        total_timestamps = 0
        total_chars_before = 0
        total_chars_after = 0
        
        # Process each paragraph
        print(f"\n🧹 Removing timestamps from paragraphs...")
        for i, para in enumerate(doc.paragraphs):
            if (i + 1) % 1000 == 0:
                print(f"   Processing paragraph {i + 1}/{len(doc.paragraphs)}...")
            
            original_text = para.text
            total_chars_before += len(original_text)
            
            if not original_text.strip():
                continue
            
            # Count timestamps in this paragraph
            for pattern in self.patterns:
                matches = pattern.findall(original_text)
                total_timestamps += len(matches)
            
            # Remove timestamps from the paragraph text
            cleaned_text = original_text
            for pattern in self.patterns:
                cleaned_text = pattern.sub('', cleaned_text)
            
            # Clean up whitespace but preserve paragraph structure
            cleaned_text = re.sub(r' +', ' ', cleaned_text)
            cleaned_text = cleaned_text.strip()
            
            # Update paragraph text (preserves paragraph style - important for headings!)
            if cleaned_text != original_text or not cleaned_text:
                # Save paragraph style (CRITICAL for preserving heading styles!)
                para_style = para.style
                
                # Clear existing runs and add cleaned text
                para.clear()
                
                # Restore paragraph style (preserves Heading 1, Heading 2, etc.)
                para.style = para_style
                
                if cleaned_text:  # Only add if there's content left
                    para.add_run(cleaned_text)
            
            total_chars_after += len(cleaned_text)
        
        print(f"\n📊 Processing stats:")
        print(f"   Timestamps removed: {total_timestamps:,}")
        print(f"   Characters before: {total_chars_before:,}")
        print(f"   Characters after: {total_chars_after:,}")
        print(f"   Reduction: {total_chars_before - total_chars_after:,} characters")
        
        # Also process tables if they exist
        if doc.tables:
            print(f"\n📊 Processing {len(doc.tables)} table(s)...")
            for table_idx, table in enumerate(doc.tables):
                for row in table.rows:
                    for cell in row.cells:
                        for para in cell.paragraphs:
                            original_text = para.text
                            if not original_text.strip():
                                continue
                            
                            # Remove timestamps
                            cleaned_text = original_text
                            for pattern in self.patterns:
                                cleaned_text = pattern.sub('', cleaned_text)
                            
                            # Clean up whitespace
                            cleaned_text = re.sub(r' +', ' ', cleaned_text).strip()
                            
                            # Update cell paragraph
                            if cleaned_text != original_text:
                                para.clear()
                                if cleaned_text:
                                    para.add_run(cleaned_text)
        
        # Save to output file
        if output_path:
            # Ensure output path has .docx extension
            if not output_path.lower().endswith('.docx'):
                output_path += '.docx'
            
            doc.save(output_path)
            print(f"\n💾 Saved to: {output_path}")
            
            # Also get text version for return (for compatibility)
            full_text = '\n'.join([para.text for para in doc.paragraphs if para.text.strip()])
            return full_text
        else:
            # Return text representation
            return '\n'.join([para.text for para in doc.paragraphs if para.text.strip()])


# ============================================================================
# USAGE
# ============================================================================

def main():
    print("🚀 Advanced Transcript Preprocessor")
    print("="*60)
    
    # Check which libraries are available
    print("\n📦 Checking available libraries...")
    available = []
    
    # DOCX library
    try:
        from docx import Document
        available.append("python-docx ✅")
    except:
        available.append("python-docx ❌ (install: pip install python-docx)")
    
    # PDF libraries
    try:
        import PyPDF2
        available.append("PyPDF2 ✅")
    except:
        available.append("PyPDF2 ❌ (install: pip install PyPDF2)")
    
    try:
        import pdfplumber
        available.append("pdfplumber ✅")
    except:
        available.append("pdfplumber ❌ (install: pip install pdfplumber)")
    
    try:
        import fitz
        available.append("PyMuPDF ✅")
    except:
        available.append("PyMuPDF ❌ (install: pip install PyMuPDF)")
    
    for lib in available:
        print(f"   {lib}")
    
    print("\n" + "="*60)
    
    # Initialize processor
    processor = AdvancedTimestampRemover()
    
    # Process DOCX file (preserves headings and formatting)
    print("\n" + "="*60)
    print("📄 Processing DOCX file...")
    print("="*60)
    
    try:
        docx_path = r'data\Transcriptions.docx'
        output_path = r'data\cleaned_transcript.docx'
        
        if os.path.exists(docx_path):
            cleaned_text = processor.process_docx(
                docx_path=docx_path,
                output_path=output_path
            )
            print(f"\n✅ DOCX processing complete!")
            print(f"📝 Cleaned text length: {len(cleaned_text):,} characters")
            
            # Preview first few paragraphs
            processor.preview_output(cleaned_text, num_lines=30)
        else:
            print(f"❌ File not found: {docx_path}")
            print(f"\n💡 To process your DOCX file, update the path in main() function:")
            print(f"   processor.process_docx(")
            print(f"       docx_path='data/Transcriptions.docx',")
            print(f"       output_path='data/cleaned_transcript.docx'")
            print(f"   )")
    except ImportError as e:
        print(f"\n❌ {e}")
    except Exception as e:
        print(f"\n❌ Error processing DOCX: {e}")
        import traceback
        traceback.print_exc()
    
    # Test with sample text first
    print("\n" + "="*60)
    print("🧪 Testing with sample broken text...")
    print("="*60)
    sample = """Tarot
to
Numerology?

Why
did
you
move
from
tarot
to
numerology
|
Sheelaa
M
Bajaj
|
Gold
Class"""
    
    fixed = processor._fix_broken_lines(sample)
    print("\nBefore:")
    print(sample)
    print("\nAfter:")
    print(fixed)
    
    # Process PDF (if needed)
    print("\n" + "="*60)
    print("📄 To process PDF files, use:")
    print("="*60)
    print("""
    cleaned_text = processor.process_pdf_smart(
        pdf_path='data/Transcriptions.pdf',
        output_path='data/cleaned_transcript.txt'
    )
    
    # Preview the result
    processor.preview_output(cleaned_text, num_lines=50)
    """)


if __name__ == "__main__":
    main()