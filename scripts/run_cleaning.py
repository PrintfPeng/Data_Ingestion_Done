from __future__ import annotations

"""
run_cleaning.py (Document Data Sanitization Runner)

สคริปต์สำหรับการทำ Data Cleaning หลังเสร็จสิ้นกระบวนการ Ingestion:
- ดำเนินการโหลดข้อมูลดิบ (Artifacts) จาก Directory ผลลัพธ์ของแต่ละ doc_id
- เรียกใช้ Cleaner Engine เพื่อขัดเกลา TextBlock (ลบขยะ/Whitespace) และ TableBlock (จัดระเบียบแถว/คอลัมน์)
- จัดเก็บข้อมูลที่ผ่านการประมวลผลแล้ว (Cleaned Data) แยกไฟล์เพื่อรักษา Code Integrity ของข้อมูลต้นฉบับ
- มีการบันทึกสถานะและจำนวนข้อมูลหลังการทำ Cleaning เพื่อใช้ในกระบวนการ Audit
"""

import argparse
import json
from pathlib import Path

# [Infrastructure] นำเข้า Schema มาตรฐานและฟังก์ชันขัดเกลาข้อมูลระดับ Core
from ingestion.schema import DocumentMetadata, TextBlock, TableBlock, IngestedDocument
from ingestion.cleaner import clean_text_blocks, clean_table_blocks


def run_cleaning(
    doc_id: str,
    output_root: str | Path = "ingested",
) -> None:
    """
    ฟังก์ชันควบคุมกระบวนการ Sanitization (Workflow Controller):
    1. Resolve Paths: ระบุตำแหน่งไฟล์ Metadata, Text และ Table
    2. Data Loading & Deserialization: แปลงไฟล์ JSON กลับเป็น Schema Objects
    3. Transformation: ดำเนินการขัดเกลาข้อมูลผ่านโมดูล Cleaner
    4. Serialization: บันทึกผลลัพธ์เป็นไฟล์ Cleaned JSON เพื่อใช้ในขั้นตอน Enrichment ต่อไป
    """
    output_root = Path(output_root)
    doc_dir = output_root / doc_id

    # นิยามตำแหน่งไฟล์นำเข้า (Input Artifacts)
    meta_path = doc_dir / "metadata.json"
    text_path = doc_dir / "text.json"
    table_path = doc_dir / "table.json"

    # [Integrity Check] ตรวจสอบความพร้อมของไฟล์พื้นฐานก่อนประมวลผล
    if not meta_path.exists():
        raise FileNotFoundError(f"metadata.json not found for doc_id={doc_id}")
    if not text_path.exists():
        raise FileNotFoundError(f"text.json not found for doc_id={doc_id}")

    # ทำการโหลดข้อมูลจาก Physical Disk เข้าสู่ Memory
    metadata_dict = json.loads(meta_path.read_text(encoding="utf-8"))
    text_list = json.loads(text_path.read_text(encoding="utf-8"))

    # แปลงข้อมูลดิบให้อยู่ในรูป Object ตาม Schema เพื่อความปลอดภัยในการจัดการ (Type Safety)
    meta = DocumentMetadata(**metadata_dict)
    texts = [TextBlock(**t) for t in text_list]

    # ตรวจสอบความมีอยู่ของข้อมูลตาราง (Optional Components)
    if table_path.exists():
        table_list = json.loads(table_path.read_text(encoding="utf-8"))
        tables = [TableBlock(**tb) for tb in table_list]
    else:
        tables = []

    # ประกอบร่างเป็น IngestedDocument สำหรับส่งเข้าสู่กระบวนการ Transformation
    doc = IngestedDocument(
        metadata=meta,
        texts=texts,
        tables=tables,
        images=[],
    )

    # ---- เริ่มขั้นตอนการขัดเกลาข้อมูล (Sanitization Phase) ----
    
    print(f"[run_cleaning] Cleaning texts for doc_id={doc_id} ...")
    cleaned_texts = clean_text_blocks(doc.texts)

    print(f"[run_cleaning] Cleaning tables for doc_id={doc_id} ...")
    cleaned_tables = clean_table_blocks(doc.tables) if doc.tables else []

    # นิยามตำแหน่งไฟล์ผลลัพธ์ (Cleaned Artifacts)
    text_clean_path = doc_dir / "text_clean.json"
    table_clean_path = doc_dir / "table_clean.json"

    # บันทึกข้อมูลข้อความที่ผ่านการทำความสะอาดแล้ว
    with text_clean_path.open("w", encoding="utf-8") as f:
        json.dump(
            [t.to_dict() for t in cleaned_texts],
            f,
            ensure_ascii=False,
            indent=2,
        )

    # บันทึกข้อมูลตารางที่ผ่านการปรับจูนโครงสร้างแล้ว
    with table_clean_path.open("w", encoding="utf-8") as f:
        json.dump(
            [tb.to_dict() for tb in cleaned_tables],
            f,
            ensure_ascii=False,
            indent=2,
        )

    # รายงานสรุปผลการทำงานเชิงปริมาณ (Operational Summary)
    print(f"[run_cleaning] Saved cleaned texts to:  {text_clean_path}")
    print(f"[run_cleaning] Saved cleaned tables to: {table_clean_path}")
    print(
        f"[run_cleaning] Done. Cleaned Texts={len(cleaned_texts)}, "
        f"Cleaned Tables={len(cleaned_tables)}"
    )


def main() -> None:
    """
    CLI Entrypoint: จัดการคำสั่งผ่าน Terminal สำหรับการทำ Data Cleaning
    รองรับการระบุ doc_id และตำแหน่ง Root Folder
    """
    parser = argparse.ArgumentParser(description="Run data cleaning for ingested document.")
    parser.add_argument(
        "--doc-id",
        required=True,
        help="Document ID เป้าหมายที่ต้องการขัดเกลาข้อมูล",
    )
    parser.add_argument(
        "--output-root",
        default="ingested",
        help="Root folder ของผลลัพธ์จากการ Ingestion (default: 'ingested')",
    )
    args = parser.parse_args()

    run_cleaning(doc_id=args.doc_id, output_root=args.output_root)


if __name__ == "__main__":
    main()