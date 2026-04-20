# scripts/run_ingestion.py
from __future__ import annotations

import json
import argparse
from pathlib import Path
import sys
import re
from typing import Optional, List

# [Infrastucture] ใช้ DoclingParser เป็น Engine หลักสำหรับการทำ Hybrid Ingestion 
# (รองรับ Text และการสกัดตารางซับซ้อนในรูปแบบรูปภาพ)
from ingestion.docling_parser import DoclingParser

from ingestion.document_classifier import classify_document
from ingestion.image_extractor import extract_images
from ingestion.schema import IngestedDocument, TextBlock
from ingestion.validator import validate_all
from ingestion.ocr_extractor import ocr_extract_document
# [Essential] เรียกใช้งานโมดูลสร้างรายงานเพื่อสรุปผลลัพธ์ในรูปแบบ Markdown
from ingestion.markdown_generator import generate_markdown


class IngestionConfig:
    """
    Configuration Helper: จัดการการส่งผ่านพารามิเตอร์การตั้งค่าไปยัง DoclingParser
    เพื่อให้ระบบสามารถจัดเก็บ Artifacts (เช่น รูปตาราง) ลงใน Directory ที่ถูกต้อง
    """
    def __init__(self, output_dir: str):
        self.output_dir = output_dir


def _attach_ocr_text(doc: IngestedDocument, pdf_path: Path, use_ocr: bool = True) -> None:
    """
    [Enrichment Step] ดำเนินการสกัดข้อความเพิ่มเติมด้วย OCR (Supplemental OCR):
    - ทำหน้าที่เป็นชั้นข้อมูลเสริมจาก Digital Text ที่สกัดได้ปกติ
    - จัดเก็บผลลัพธ์ลงใน TextBlock พร้อมระบุ Source เป็น 'gemini_ocr' เพื่อความโปร่งใสของที่มาข้อมูล
    """
    if not use_ocr:
        return

    try:
        # ดำเนินการสกัดข้อความเชิงภาพ (Image-based Text Extraction)
        ocr_result = ocr_extract_document(str(pdf_path))
    except Exception as e:
        print(f"[OCR] Skip extra OCR because error: {e!r}")
        return

    # Normalization: จัดการความหลากหลายของรูปแบบข้อมูลที่คืนมาจาก OCR Engine
    texts = getattr(ocr_result, "texts", None)
    
    if not texts and isinstance(ocr_result, list):
        texts = ocr_result

    if not texts:
        return

    print(f"[OCR] Attaching {len(texts)} extra OCR pages ...")

    current_index = len(doc.texts)
    doc_id = doc.metadata.doc_id

    for item in texts:
        # รองรับการประมวลผลทั้งในรูปแบบ Dictionary (JSON) และ Class Instance (Object)
        if isinstance(item, dict):
            content = (item.get("content") or "").strip()
            page = int(item.get("page") or 1)
        else:
            content = (getattr(item, "content", "") or "").strip()
            page = int(getattr(item, "page", 1))

        if not content:
            continue

        current_index += 1
        block_id = f"ocr_{current_index:04d}"

        # ต่อยอดข้อมูลเข้าสู่ IngestedDocument Object
        tb = TextBlock(
            id=block_id,
            doc_id=doc_id,
            page=page,
            content=content,
            extra={"source": "gemini_ocr"}, 
        )
        doc.texts.append(tb)


def run_ingestion_pipeline(
    pdf_path: str | Path,
    doc_type: str = "generic",
    doc_id: Optional[str] = None,
    output_root: str | Path = "ingested",
    use_ocr: bool = True,
) -> None:
    """
    Main Orchestration Pipeline (Hybrid Version):
    1. Resource Initialization: จัดเตรียมโครงสร้าง Directory และ Configuration
    2. Hybrid Parsing: ใช้ Docling ในการสกัดเนื้อหาหลักและตาราง (Layout-aware Extraction)
    3. Multi-source Enrichment: เสริมข้อความด้วย OCR และสกัดรูปภาพประกอบ (Visual Analysis)
    4. Metadata Classification: ระบุหมวดหมู่เอกสารและตรวจจับรูปแบบ Q&A โดยอัตโนมัติ
    5. Integrity Audit: ตรวจสอบความสมบูรณ์ของข้อมูลก่อนจัดเก็บ
    6. Persistence: บันทึกผลลัพธ์ในรูปแบบ JSON Artifacts และสังเคราะห์ Markdown Report
    """
    pdf_path = Path(pdf_path).resolve()
    output_root = Path(output_root).resolve()

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    # --- ขั้นตอนที่ 1: การเตรียมทรัพยากร (Initialization) ---
    if not doc_id:
        doc_id = pdf_path.stem.replace(" ", "_")
    
    doc_dir = output_root / doc_id
    doc_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"=== [INGEST] Start Pipeline for: {doc_id} ===")
    print(f"    PDF: {pdf_path}")
    print(f"    Output: {doc_dir}")

    config = IngestionConfig(output_dir=str(doc_dir))

    # --- ขั้นตอนที่ 2: การ Parsing ข้อมูล (Core Extraction) ---
    print(f"[INGEST] Parsing PDF with Docling: {pdf_path}")
    
    try:
        parser = DoclingParser(config=config)
        doc = parser.parse(str(pdf_path))
    except Exception as e:
        print(f"[ERROR] Docling parsing failed: {e}")
        return
    
    # [Data Integrity] ทำการซิงโครไนซ์ ID และ Metadata ข้ามทุกโมดูลข้อมูล (Cross-block Synchronization)
    doc.metadata.doc_id = doc_id 
    doc.metadata.doc_type = doc_type
    
    for t in doc.texts: 
        t.doc_id = doc_id
    for tb in doc.tables: 
        tb.doc_id = doc_id

    # --- ขั้นตอนที่ 3: การเสริมข้อมูลเชิงอักขระ (OCR Enrichment) ---
    _attach_ocr_text(doc, pdf_path, use_ocr=use_ocr)

    # --- ขั้นตอนที่ 4: การวิเคราะห์หมวดหมู่ (Classification) ---
    if doc_type == "generic" or not doc.metadata.doc_type:
        try:
            detected_type = classify_document(doc, use_llm=False)
            print(f"[INGEST] Detected doc_type: {detected_type}")
            doc.metadata.doc_type = detected_type
        except Exception as e:
            print(f"[WARN] Classification failed: {e}")

    # --- ขั้นตอนที่ 5: การสกัดข้อมูลภาพ (Asset Extraction) ---
    print("[INGEST] Extracting general images ...")
    try:
        general_images = extract_images(
            file_path=str(pdf_path), 
            doc_id=doc_id,
            output_root=str(output_root),
        )
        if general_images:
            print(f"   + Found {len(general_images)} general images")
            doc.images.extend(general_images)
    except Exception as e:
        print(f"[WARN] Image extraction failed: {e}")

    # --- ขั้นตอนที่ 6: การตรวจจับแพทเทิร์นเชิงความหมาย (Pattern Discovery) ---
    all_text_content = "\n".join([t.content or "" for t in doc.texts])
    # ตรวจหาโครงสร้างแบบถาม-ตอบ เพื่อปรับหมวดหมู่เอกสารให้แม่นยำขึ้น
    _qna_check_re = re.compile(
        r"(?:ถาม|q|question)\s*[:\-].+?(?:ตอบ|a|answer)\s*[:\-]", 
        re.IGNORECASE | re.DOTALL
    )
    if _qna_check_re.search(all_text_content):
        print(f"👉 [INGEST] Auto-Detect: Found Q&A pattern. Force doc_type='qna'")
        doc.metadata.doc_type = "qna"

    # --- ขั้นตอนที่ 7: การตรวจสอบคุณภาพ (Validation) ---
    print("[INGEST] Validating document ...")
    issues = validate_all(doc)
    if issues:
        print(f"[WARN] Validation found {len(issues)} issues")

    # --- ขั้นตอนที่ 8: การจัดเก็บข้อมูลลง Disk (Persistence) ---
    metadata_path = doc_dir / "metadata.json"
    text_path = doc_dir / "text.json"
    table_path = doc_dir / "table.json"
    image_path = doc_dir / "image.json"
    validation_path = doc_dir / "validation.json"
    md_path = doc_dir / f"{doc_id}.md"

    # บันทึกข้อมูลในรูปแบบ Structured JSON สำหรับการประมวลผลด้วยเครื่อง
    with metadata_path.open("w", encoding="utf-8") as f:
        json.dump(doc.metadata.to_dict(), f, ensure_ascii=False, indent=2)

    with text_path.open("w", encoding="utf-8") as f:
        json.dump([t.to_dict() for t in doc.texts], f, ensure_ascii=False, indent=2)

    with table_path.open("w", encoding="utf-8") as f:
        json.dump([tb.to_dict() for tb in doc.tables], f, ensure_ascii=False, indent=2)

    with image_path.open("w", encoding="utf-8") as f:
        json.dump([im.to_dict() for im in doc.images], f, ensure_ascii=False, indent=2)

    with validation_path.open("w", encoding="utf-8") as f:
        json.dump(issues, f, ensure_ascii=False, indent=2)

    # --- ขั้นตอนที่ 9: การสร้างรายงานสำหรับมนุษย์ (Markdown Synthesis) ---
    try:
        print(f"[INGEST] Generating Markdown for {doc_id}...")
        md_content = generate_markdown(doc)
        
        with md_path.open("w", encoding="utf-8") as f:
            f.write(md_content)
            
        print(f"   ✅ Markdown saved to: {md_path}")
    except Exception as e:
        print(f"[WARN] Failed to generate markdown: {e}")

    # รายงานสถานะการจัดเก็บไฟล์สำเร็จ (Completion Summary)
    print("[INGEST] Saved successfully:")
    print(f"  - {metadata_path}")
    print(f"  - {text_path}")
    print(f"  - {table_path} (Tables: {len(doc.tables)})")
    print(f"  - {image_path}")
    print(f"  - {validation_path}")
    print(f"  - {md_path}") 


def main() -> None:
    """
    Command Line Entrypoint: จัดการพารามิเตอร์การรันจากภายนอก
    - รองรับการกำหนด Doc ID และ Doc Type สำหรับงานเฉพาะทาง
    - รองรับการเปิด/ปิดโมดูลเสริม เช่น OCR
    """
    parser = argparse.ArgumentParser(description="Run ingestion pipeline for a PDF.")
    parser.add_argument("pdf_path", help="Path to PDF file")
    parser.add_argument("--doc-id", default=None, help="Document ID (default: from file_name)")
    parser.add_argument(
        "--doc-type",
        default="generic",
        help="Document type (e.g., bank_statement, invoice, receipt)",
    )
    parser.add_argument(
        "--output-root",
        default="ingested",
        help="Root folder to save ingested outputs (default: 'ingested')",
    )
    parser.add_argument(
        "--no-ocr",
        action="store_true",
        help="Disable extra OCR (Docling has built-in OCR)",
    )
    args = parser.parse_args()

    run_ingestion_pipeline(
        pdf_path=args.pdf_path,
        doc_type=args.doc_type,
        doc_id=args.doc_id,
        output_root=args.output_root,
        use_ocr=not args.no_ocr,
    )


if __name__ == "__main__":
    main()