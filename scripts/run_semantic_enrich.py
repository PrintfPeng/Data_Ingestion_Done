from __future__ import annotations

"""
run_semantic_enrich.py (Semantic Intelligence Runner)

สคริปต์สำหรับการเพิ่มบริบทเชิงความหมาย (Enrichment Phase) หลังขั้นตอน Cleaning:
1) Data Loading: โหลดข้อมูลที่ผ่านการขัดเกลาแล้ว (Cleaned Artifacts) เข้าสู่ระบบ
2) Section Intelligence: ระบุส่วนประกอบของเอกสาร (Tagging) เพื่อสร้างโครงสร้างเชิงความหมาย
3) Schema Alignment: ปรับหัวตารางให้เป็นมาตรฐานสากล (Normalization) เพื่อการสืบค้นที่แม่นยำ
4) Mapping Synthesis: สกัดและเตรียมโครงสร้างข้อมูล (Payload) สำหรับระบบงานปลายทาง
5) Final Persistence: จัดเก็บไฟล์ในรูปแบบ Enriched JSON เพื่อใช้ในระบบ RAG หรือ Analytics
"""

import argparse
import json
from pathlib import Path

# [Infrastructure] นำเข้า Schema หลักและฟังก์ชันสำหรับงาน Semantic Intelligence
from ingestion.schema import DocumentMetadata, TextBlock, TableBlock, IngestedDocument
from ingestion.semantic_enricher import (
    tag_sections,
    normalize_tables,
    prepare_mapping_payload,
)


def run_semantic_enrich(
    doc_id: str,
    output_root: str | Path = "ingested",
    use_llm: bool = False,
) -> None:
    """
    ฟังก์ชันหลักในการขับเคลื่อนระบบความหมาย (Intelligence Workflow Orchestrator):
    - ตรวจสอบลำดับความถูกต้องของ Pipeline (ต้องผ่านขั้นตอน Cleaning มาก่อน)
    - ควบคุมการสลับโหมดระหว่าง Rule-based และ LLM-based (Hybrid Strategy)
    - สร้างสะพานข้อมูล (Mapping) เพื่อให้ระบบอื่นสามารถนำข้อมูลไปใช้งานได้ทันที
    """
    output_root = Path(output_root)
    doc_dir = output_root / doc_id

    # นิยามตำแหน่งไฟล์นำเข้า (Cleaned Inputs)
    meta_path = doc_dir / "metadata.json"
    text_clean_path = doc_dir / "text_clean.json"
    table_clean_path = doc_dir / "table_clean.json"

    # [Dependency Validation] ยืนยันว่าเอกสารผ่านขั้นตอนเบื้องต้นครบถ้วนเพื่อรักษา Data Quality
    if not meta_path.exists():
        raise FileNotFoundError(f"metadata.json not found for doc_id={doc_id}")
    if not text_clean_path.exists():
        raise FileNotFoundError(f"text_clean.json not found for doc_id={doc_id}. Please run cleaning first.")

    # ทำการ Deserialization ข้อมูลที่ผ่านการ Cleaning แล้วเข้าสู่หน่วยความจำ
    metadata_dict = json.loads(meta_path.read_text(encoding="utf-8"))
    text_list = json.loads(text_clean_path.read_text(encoding="utf-8"))
    meta = DocumentMetadata(**metadata_dict)
    texts = [TextBlock(**t) for t in text_list]

    if table_clean_path.exists():
        table_list = json.loads(table_clean_path.read_text(encoding="utf-8"))
        tables = [TableBlock(**tb) for tb in table_list]
    else:
        tables = []

    # ประกอบ Object สำหรับการทำ Enrichment
    doc = IngestedDocument(
        metadata=meta,
        texts=texts,
        tables=tables,
        images=[],
    )

    # ---- เริ่มขั้นตอนการเพิ่มความฉลาดให้ข้อมูล (Enrichment Phase) ----

    # 1) การแบ่งส่วนเอกสารเชิงความหมาย (Section Tagging)
    # ใช้ AI ในการจำแนกประเภทข้อความ (เช่น รู้ว่านี่คือหัวข้อเงินเดือน หรือข้อกำหนดสัญญา)
    print(f"[run_semantic_enrich] Tagging sections (use_llm ={use_llm }) ...")
    doc = tag_sections(doc, use_llm =use_llm )

    # 2) การปรับจูนมาตรฐานตาราง (Table Normalization)
    # เปลี่ยนชื่อคอลัมน์จากภาษาพูดให้เป็นชุดข้อมูลมาตรฐาน (Canonical Headers)
    print("[run_semantic_enrich] Normalizing tables ...")
    doc.tables = normalize_tables(doc.tables)

    # 3) การเตรียมข้อมูลสำหรับเชื่อมต่อระบบ (Mapping Payload Preparation)
    # สกัดรายการธุรกรรม (Transactions) หรือ Key-Value สำคัญออกมาเป็นชุดข้อมูลพร้อมใช้
    print("[run_semantic_enrich] Preparing mapping payload ...")
    mapping = prepare_mapping_payload(doc)

    # นิยามตำแหน่งไฟล์ผลลัพธ์ขั้นสุดท้าย (Enriched Outputs)
    text_enriched_path = doc_dir / "text_enriched.json"
    table_normalized_path = doc_dir / "table_normalized.json"
    mapping_path = doc_dir / "mapping.json"

    # จัดเก็บผลลัพธ์ที่เพิ่ม Metadata เรียบร้อยแล้ว
    with text_enriched_path.open("w", encoding="utf-8") as f:
        json.dump(
            [t.to_dict() for t in doc.texts],
            f,
            ensure_ascii=False,
            indent=2,
        )

    with table_normalized_path.open("w", encoding="utf-8") as f:
        json.dump(
            [tb.to_dict() for tb in doc.tables],
            f,
            ensure_ascii=False,
            indent=2,
        )

    # บันทึกไฟล์ Mapping สำหรับใช้ในการนำข้อมูลเข้าสู่ Database หรือระบบอื่นๆ
    with mapping_path.open("w", encoding="utf-8") as f:
        json.dump(
            mapping,
            f,
            ensure_ascii=False,
            indent=2,
        )

    # สรุปผลการจัดเก็บไฟล์ (Final Audit Trail)
    print(f"[run_semantic_enrich] Saved text_enriched to:   {text_enriched_path}")
    print(f"[run_semantic_enrich] Saved table_normalized to: {table_normalized_path}")
    print(f"[run_semantic_enrich] Saved mapping to:          {mapping_path}")


def main() -> None:
    """
    CLI Entrypoint สำหรับกระบวนการ Enrichment:
    - ควบคุมพารามิเตอร์การเรียกใช้งาน AI (เช่น การเปิด/ปิด Gemini/LLM)
    - จัดการระบบไฟล์ Root สำหรับการรันแบบอัตโนมัติ (Automation Ready)
    """
    parser = argparse.ArgumentParser(description="Run semantic enrichment pipeline (section + normalize + mapping).")
    parser.add_argument(
        "--doc-id",
        required=True,
        help="Unique ID ของเอกสารเป้าหมาย",
    )
    parser.add_argument(
        "--output-root",
        default="ingested",
        help="ตำแหน่ง Root folder ของข้อมูล Artifacts (default: 'ingested')",
    )
    parser.add_argument(
        "--use-gemini",
        action="store_true",
        help="สั่งเปิดใช้งานโมเดลภาษาขนาดใหญ่ (LLM) ในกระบวนการวิเคราะห์ความหมาย",
    )
    args = parser.parse_args()

    run_semantic_enrich(
        doc_id=args.doc_id,
        output_root=args.output_root,
        use_llm =args.use_gemini, # สื่อสารความตั้งใจในการใช้ AI ขับเคลื่อนระบบ
    )


if __name__ == "__main__":
    main()