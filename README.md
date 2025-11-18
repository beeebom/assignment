# PDF to JSON Converter

Hey! This is a Python tool I built to extract text and tables from PDF files and convert them into clean, structured JSON. It's designed to handle real-world PDFs with all multi-column layouts, complex tables.


## Getting Started

To use it, just run:

```bash
python pdf_to_json.py
```

This will process the default sample PDF. If you want to process your own files:

```bash
python pdf_to_json.py your_document.pdf output.json
```
## Testing with the Sample PDF

The project includes a comprehensive test document (`sample_document.pdf`) with three pages containing different layouts:

- **Page 1**: An invoice with a product table (numeric data, calculations)
- **Page 2**: A research report with multi-column text layout and a statistics table
- **Page 3**: Financial reports and employee data with intentional missing values

This sample PDF contains various edge cases—empty cells, multi-column text, different table formats, and mixed data types. You can use it to test the extraction script:

```bash
python pdf_to_json.py sample_document.pdf output.json
```

## How It Works (The Methodology)

### Text Extraction

The script doesn't just grab text from top to bottom. It first analyzes the page layout:

1. **Column Detection**: It looks at word positions to find large horizontal gaps. If it detects columns (like in newspapers or academic papers), it extracts each column separately so the reading order makes sense.

2. **Text Cleaning**: After extraction, it cleans up the text by removing page numbers, fixing hyphenated words that got split across lines, and normalizing whitespace.

3. **Title Detection**: It tries to identify the page title by looking at the first line—if it's short, doesn't end with a period, and looks like a heading, it gets tagged as the title.

### Table Extraction

Tables are tricky because PDFs don't actually store them as tables—they're just positioned text. So I implemented a three-strategy approach:

1. **Line-Based Detection** (tries first): Works great for tables with visible borders
2. **Text-Based Detection** (fallback): For tables without borders, it looks at text alignment
3. **Default Extraction** (last resort): Uses pdfplumber's default settings

If one method fails, it automatically tries the next. This way, it catches tables that other tools might miss.

### Data Processing

Once we have the raw table data, the script:

- Filters out completely empty rows
- Normalizes column counts (some tables have irregular rows)
- Converts numeric strings to actual numbers ("1,250.50" becomes 1250.5)
- Handles missing cells gracefully by marking them as `null`
- Generates column names for headers that are empty

### Error Handling

Everything is wrapped in try-catch blocks. If something goes wrong with one table or page, the script logs a warning and keeps going. The idea is to extract as much as possible rather than failing completely.

## The Result Format

The output is a structured JSON file that looks like this:

```json
{
  "document_title": "Comprehensive Test Document",
  "author": "Test Suite",
  "date": "2025-11-18",
  "pages": [
    {
      "page_number": 1,
      "text": "Invoice INV-2024-001\nVendor: ABC Corporation...",
      "title": "Invoice INV-2024-001",
      "tables": [
        {
          "table_name": "Table_1_1",
          "columns": ["Item", "Description", "Qty", "Unit Price", "Total"],
          "rows": [
            ["PRD-001", "Wireless Mouse", 15, 29.99, 449.85],
            ["PRD-002", "USB-C Cable (3m)", 50, 12.5, 625.0]
          ]
        }
      ]
    }
  ]
}
```

### What You Get

- **Document metadata**: Title, author, and extraction date
- **Page-by-page breakdown**: Each page keeps its text and tables organized
- **Clean text**: All the text from the page with proper line breaks
- **Page titles**: Automatically detected headings
- **Structured tables**: Column headers and rows as arrays
- **Smart data types**: Numbers are actual numbers, not strings

here's what it handles well:

- **Multi-column layouts**: Academic papers, newsletters, brochures
- **Missing data**: Empty cells don't break the extraction
- **Irregular tables**: Tables where some rows have more columns than others
- **Large numbers**: "1,250,000" is correctly parsed as 1250000
- **Mixed content**: Pages with both text and multiple tables
- **Scanned PDFs**: Optional OCR support for image-based PDFs

## Requirements

You'll need these Python packages:

```bash
pip install pdfplumber pydantic
```


And make sure Tesseract OCR is installed on your system if you want to use the OCR feature.

## Performance

The script is pretty fast—most PDFs process in under a second per page. The column detection adds maybe 10-20 milliseconds, and the multi-strategy table extraction only tries additional methods if the first one fails.

I optimized it to avoid reading the same content multiple times, so even large documents process efficiently.

## Limitations & Known Issues

To be honest, no PDF extraction tool is perfect:

- Very complex layouts (like magazines with text wrapping around images) might not extract in perfect order
- Tables with merged cells can sometimes come out a bit wonky
- Rotated text isn't currently handled
- The column detection assumes a simple 2-column layout

But for typical business documents—invoices, reports, forms—it works really well.

