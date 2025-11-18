#module imports
import re
import sys
import json
import argparse
from pathlib import Path
from typing import List, Optional, Any, Dict, Tuple
from datetime import datetime

import pdfplumber
from pydantic import BaseModel, Field, validator


# Configuration variables
INPUT_PDF_PATH = "sample_document.pdf"
OUTPUT_JSON_PATH = "output.json"
ENABLE_OCR = False #optional for scanned PDFs so dont judge
JSON_INDENT = 2

TABLE_SETTINGS = {
    "vertical_strategy": "lines_strict",
    "horizontal_strategy": "lines_strict",
    "snap_tolerance": 3,
    "join_tolerance": 3,
    "intersection_tolerance": 3,
}


# Data Models
class TableModel(BaseModel):
    table_name: str = Field(default="Table")
    columns: List[str] = Field(default_factory=list)
    rows: List[List[Any]] = Field(default_factory=list)

    @validator('columns')
    def validate_columns(cls, v):
        return [str(col).strip() if col else f"Column_{i}" for i, col in enumerate(v)]


class PageModel(BaseModel):
    page_number: int = Field(..., ge=1)
    text: str = Field(default="")
    title: Optional[str] = Field(default=None)
    tables: List[TableModel] = Field(default_factory=list)


class DocumentModel(BaseModel):
    document_title: str = Field(default="Untitled Document")
    author: Optional[str] = Field(default=None)
    date: str = Field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    pages: List[PageModel] = Field(default_factory=list)

    @validator('date')
    def validate_date(cls, v):
        try:
            datetime.strptime(v, "%Y-%m-%d")
            return v
        except ValueError:
            return datetime.now().strftime("%Y-%m-%d")


# Text Processing Functions
def clean_text(text: str) -> str:
    """Clean and normalize extracted text."""
    if not text:
        return ""
    text = re.sub(r'\n\s*Page\s+\d+\s*(?:of\s+\d+)?\s*\n', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'\n\s*\d+\s*\n', '\n', text)
    text = re.sub(r'(\w+)-\s*\n\s*(\w+)', r'\1\2', text)
    text = re.sub(r' +', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return '\n'.join(line.rstrip() for line in text.split('\n')).strip()


def extract_title(text: str) -> Optional[str]:
    """Extract page title from text (first non-empty line if suitable)."""
    if not text:
        return None
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    if lines and 5 <= len(lines[0]) <= 150 and not lines[0].endswith('.'):
        return lines[0]
    return None


def coerce_number(value: Any) -> Any:
    """Convert string to int/float if possible."""
    if value is None or value == '' or isinstance(value, (int, float)):
        return value
    try:
        return int(str(value).strip().replace(',', ''))
    except ValueError:
        try:
            return float(str(value).strip().replace(',', ''))
        except ValueError:
            return value


# Column Detection
def detect_columns(page) -> List[Tuple[float, float]]:
    """Detect multi-column layout and return column boundaries."""
    try:
        words = page.extract_words(x_tolerance=3, y_tolerance=3)
        if not words or len(words) < 10:
            return [(0, page.width)]
        
        x_positions = sorted([word['x0'] for word in words])
        gaps = [(x_positions[i-1], x_positions[i], x_positions[i] - x_positions[i-1]) 
                for i in range(1, len(x_positions)) if x_positions[i] - x_positions[i-1] > 50]
        
        if gaps:
            largest_gap = max(gaps, key=lambda x: x[2])
            gap_center = (largest_gap[0] + largest_gap[1]) / 2
            if abs(gap_center - page.width / 2) < page.width * 0.3:
                return [(0, gap_center), (gap_center, page.width)]
        
        return [(0, page.width)]
    except Exception:
        return [(0, page.width)]


def extract_text_from_columns(page) -> str:
    """Extract text respecting column layout."""
    try:
        columns = detect_columns(page)
        if len(columns) == 1:
            return page.extract_text() or ""
        
        column_texts = []
        for x0, x1 in columns:
            col_text = page.crop((x0, 0, x1, page.height)).extract_text() or ""
            if col_text.strip():
                column_texts.append(col_text.strip())
        return "\n\n".join(column_texts)
    except Exception:
        return page.extract_text() or ""


# Table Processing
def normalize_table(table_data: List[List[Any]]) -> Dict[str, Any]:
    """Normalize table data with consistent columns and clean cells."""
    if not table_data:
        return {"columns": [], "rows": []}
    filtered = [row for row in table_data 
                if row and any(cell is not None and str(cell).strip() for cell in row)]
    if not filtered:
        return {"columns": [], "rows": []}
    
    max_cols = max(len(row) for row in filtered)
    normalized = [list(row) + [None] * (max_cols - len(row)) for row in filtered]
    
    headers = [re.sub(r'\s+', ' ', str(cell).strip()) if cell and str(cell).strip() 
               else f"Column_{i+1}" for i, cell in enumerate(normalized[0])]
    
    # Process rows
    rows = []
    for row in normalized[1:]:
        if not all(cell is None or str(cell).strip() == '' for cell in row):
            processed = [coerce_number(str(cell).strip()) if cell and str(cell).strip() 
                        else None for cell in row]
            rows.append(processed)
    
    return {"columns": headers, "rows": rows}


def extract_tables(page) -> List[List[List[Any]]]:
    """Extract tables with fallback strategies."""
    strategies = [
        (TABLE_SETTINGS, "strict"),
        ({"vertical_strategy": "text", "horizontal_strategy": "text", "intersection_tolerance": 5}, "text"),
        ({}, "default")
    ]
    
    for settings, name in strategies:
        try:
            tables = page.extract_tables(settings) if settings else page.extract_tables()
            if tables:
                return [t for t in tables if t and len(t) > 0]
        except Exception:
            continue
    return []


# OCR Support i added it optional for scanned PDFs so dont judge
def extract_with_ocr(pdf_path: str, page_num: int) -> str:
    """Extract text using OCR (fallback for scanned PDFs)."""
    try:
        from pdf2image import convert_from_path
        import pytesseract
        
        images = convert_from_path(pdf_path, first_page=page_num + 1, last_page=page_num + 1, dpi=300)
        return pytesseract.image_to_string(images[0], lang='eng') if images else ""
    except ImportError:
        print("Warning: OCR dependencies not available. Install: pip install pytesseract pdf2image")
        return ""
    except Exception as e:
        print(f"Warning: OCR failed for page {page_num + 1}: {e}")
        return ""


# Main Extraction
def extract_pdf(pdf_path: str, use_ocr: bool = False) -> DocumentModel:
    """Extract text and tables from PDF."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")
    
    pages_data = []
    
    with pdfplumber.open(str(pdf_path)) as pdf:
        metadata = pdf.metadata or {}
        document_title = metadata.get('Title') or pdf_path.stem.replace('_', ' ').title()
        author = metadata.get('Author')
        
        for page_num, page in enumerate(pdf.pages):
            print(f"Processing page {page_num + 1}/{len(pdf.pages)}...")
            
            # Extract text with column 
            text = extract_text_from_columns(page)
            if not text.strip() and use_ocr:
                print(f"  Attempting OCR...")
                text = extract_with_ocr(str(pdf_path), page_num)
            
            cleaned_text = clean_text(text)
            page_title = extract_title(cleaned_text)
            
            # Extract tables
            tables_data = []
            for idx, raw_table in enumerate(extract_tables(page)):
                try:
                    normalized = normalize_table(raw_table)
                    if normalized['columns'] and normalized['rows']:
                        tables_data.append(TableModel(
                            table_name=f"Table_{page_num + 1}_{idx + 1}",
                            columns=normalized['columns'],
                            rows=normalized['rows']
                        ))
                except Exception as e:
                    print(f"  Warning: Failed to process table {idx + 1}: {e}")
            
            pages_data.append(PageModel(
                page_number=page_num + 1,
                text=cleaned_text,
                title=page_title,
                tables=tables_data
            ))
    
    return DocumentModel(
        document_title=document_title,
        author=author,
        date=datetime.now().strftime("%Y-%m-%d"),
        pages=pages_data
    )


def write_json(data: dict, output_path: str, indent: int = 2) -> None:
    """Write data to JSON file."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=indent, ensure_ascii=False)
    
    print(f"\nJSON output written to: {output_path} ({output_path.stat().st_size:,} bytes)")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Extract structured data from PDF and generate JSON',
        epilog='Examples:\n'
               '  python pdf_to_json.py\n'
               '  python pdf_to_json.py input.pdf output.json\n'
               '  python pdf_to_json.py input.pdf output.json --ocr --indent 4',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('input_pdf', nargs='?', default=INPUT_PDF_PATH, 
                       help=f'Input PDF file (default: {INPUT_PDF_PATH})')
    parser.add_argument('output_json', nargs='?', default=OUTPUT_JSON_PATH,
                       help=f'Output JSON file (default: {OUTPUT_JSON_PATH})')
    parser.add_argument('--ocr', action='store_true', default=ENABLE_OCR,
                       help='Enable OCR for scanned PDFs')
    parser.add_argument('--indent', type=int, default=JSON_INDENT,
                       help=f'JSON indentation (default: {JSON_INDENT})')
    return parser.parse_args()


def main() -> int:
    """Main entry point."""
    args = parse_args()
    
    try:
        print("=" * 70)
        print("PDF to JSON Converter")
        print("=" * 70)
        print(f"Input: {args.input_pdf}")
        print(f"Output: {args.output_json}")
        print(f"OCR: {'Enabled' if args.ocr else 'Disabled'}")
        print("=" * 70 + "\n")
        
        document = extract_pdf(args.input_pdf, use_ocr=args.ocr)
        write_json(document.model_dump(), args.output_json, indent=args.indent)
        
        total_tables = sum(len(page.tables) for page in document.pages)
        total_chars = sum(len(page.text) for page in document.pages)
        
        print("\n" + "=" * 70)
        print("Extraction Summary:")
        print("=" * 70)
        print(f"Title: {document.document_title}")
        print(f"Author: {document.author or 'N/A'}")
        print(f"Pages: {len(document.pages)}")
        print(f"Tables: {total_tables}")
        print(f"Text: {total_chars:,} characters")
        print("=" * 70)
        print("\n✓ Extraction completed successfully!")
        
        return 0
    except FileNotFoundError as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
