from timestamp_remover import AdvancedTimestampRemover

def main():
    # Initialize remover
    remover = AdvancedTimestampRemover()
    
    # Process your PDF
    cleaned_text = remover.process_pdf_smart(
        pdf_path='data/Transcriptions.pdf',
        output_path='data/cleaned_transcript.txt'
    )
    
    print(f"✅ Preprocessing complete!")
    print(f"📝 Cleaned text length: {len(cleaned_text):,} characters")

if __name__ == "__main__":
    main()