from __future__ import annotations

"""
run_all.py (Unified Document Pipeline Orchestrator)

สคริปต์หลักสำหรับการรันกระบวนการประมวลผลเอกสารแบบครบวงจร (Full Pipeline Execution):
1) Ingestion Stage: สกัดข้อมูลดิบ (Text, Table, Image) ออกจากไฟล์ PDF ต้นฉบับ
2) Cleaning Stage: ทำความสะอาดข้อมูล (Data Sanitization) และจัดระเบียบโครงสร้าง
3) Enrichment Stage: เพิ่มบริบทเชิงความหมาย (Semantic Tagging) โดยใช้ระบบ Hybrid AI

โมเดลนี้ถูกออกแบบมาเพื่อความง่ายในการใช้งานผ่าน Command Line Interface (CLI)
รองรับทั้งการรันแบบใช้ระบบกฎเกณฑ์พื้นฐาน (Rule-based) และการรันโดยใช้ AI ขั้นสูง (LLM-enabled)
"""

import argparse
from pathlib import Path

# [Service Layer] นำเข้าฟังก์ชันควบคุมจากแต่ละขั้นตอนของ Pipeline
from scripts.run_ingestion import run_ingestion_pipeline
from scripts.run_cleaning import run_cleaning
from scripts.run_semantic_enrich import run_semantic_enrich


def run_all(
    pdf_path: str | Path,
    doc_id: str | None = None,
    doc_type: str = "generic",
    output_root: str | Path = "ingested",
    use_llm: bool = False, # การสลับมาใช้ชื่อ Use_LLM เพื่อรองรับการทำงานแบบ Multi-model (เช่น Qwen, GPT)
) -> None:
    """
    ฟังก์ชันหลักในการควบคุมลำดับงาน (Workflow Orchestration):
    - จัดการ Unique Identifier (doc_id) ของเอกสาร
    - ควบคุมการไหลของข้อมูลระหว่างขั้นตอน 1 -> 2 -> 3
    - จัดการระบบความเข้ากันได้ (Compatibility Layer) ของระบบ AI
    """
    pdf_path = Path(pdf_path)
    # [Auto-naming Logic] หากไม่ระบุ ID ระบบจะใช้ชื่อไฟล์เป็นตัวตั้งต้นเพื่อความเป็นระเบียบ
    if doc_id is None:
        doc_id = pdf_path.stem

    # ---- ขั้นตอนที่ 1: การสกัดข้อมูล (Data Extraction) ----
    print("==== [1/3] Ingestion ====")
    run_ingestion_pipeline(
        pdf_path=pdf_path,
        doc_type=doc_type,
        doc_id=doc_id,
        output_root=output_root,
    )

    # ---- ขั้นตอนที่ 2: การขัดเกลาข้อมูล (Structural Sanitization) ----
    print("\n==== [2/3] Cleaning ====")
    run_cleaning(
        doc_id=doc_id,
        output_root=output_root,
    )

    # ---- ขั้นตอนที่ 3: การเพิ่มบริบทเชิงลึก (Semantic Enrichment) ----
    print("\n==== [3/3] Semantic Enrich ====")
    # [Infrastructure Compatibility] จัดการความต่างของ API Interface ระหว่างเวอร์ชัน
    # เพื่อรองรับการเปลี่ยนชื่อ Parameter จาก use_gemini -> use_llm โดยไม่ทำให้ระบบเดิมพัง
    try:
        run_semantic_enrich(
            doc_id=doc_id,
            output_root=output_root,
            use_llm=use_llm, 
        )
    except TypeError:
        # Fallback Strategy: รักษาความเข้ากันได้ย้อนหลัง (Backward Compatibility)
        run_semantic_enrich(
            doc_id=doc_id,
            output_root=output_root,
            use_gemini=use_llm,
        )

    # รายงานสถานะการทำงานเมื่อเสร็จสมบูรณ์ (Operational Report)
    print("\n✅ Done: full pipeline finished.")
    print(f"   - doc_id = {doc_id}")
    print(f"   - output_root = {output_root}")
    if use_llm:
        print(f"   - LLM Model: qwen/qwen-2.5-72b-instruct (via Custom API)")


def main() -> None:
    """
    CLI Entrypoint: จัดการคำสั่งและตัวเลือกการตั้งค่าผ่าน Terminal
    - รองรับการกำหนดประเภทเอกสาร (Invoice, Statement, etc.)
    - รองรับการสั่งเปิด/ปิดการใช้งานโมเดล AI ขั้นสูง
    """
    parser = argparse.ArgumentParser(description="Run full AI data ingestion pipeline (ingest + clean + enrich).")
    parser.add_argument("pdf_path", help="Path to PDF file")
    parser.add_argument(
        "--doc-id",
        default=None,
        help="Document ID (default: stem of file name)",
    )
    parser.add_argument(
        "--doc-type",
        default="generic",
        help="Doc type hint (e.g. bank_statement, invoice, receipt)",
    )
    parser.add_argument(
        "--output-root",
        default="ingested",
        help="Root folder for outputs (default: 'ingested')",
    )
    
    # [Modernized Parameter] ตัวเลือกเปิดใช้งาน AI สมองกล (Qwen 2.5)
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Enable LLM (Qwen-2.5-72B) for section/text role tagging (requires CUSTOM_API_KEY)",
    )
    
    # [Legacy Alias] คงตัวเลือกชื่อเดิมไว้เพื่อป้องกัน Breaking Changes ในระบบที่รันสคริปต์อยู่ก่อนแล้ว
    parser.add_argument(
        "--use-gemini",
        action="store_true",
        help="Alias for --use-llm",
    )
    
    args = parser.parse_args()

    # ลอจิกการตัดสินใจเลือกใช้ AI Engine (Consolidated Logic)
    should_use_llm = args.use_llm or args.use_gemini

    run_all(
        pdf_path=args.pdf_path,
        doc_id=args.doc_id,
        doc_type=args.doc_type,
        output_root=args.output_root,
        use_llm=should_use_llm,
    )


if __name__ == "__main__":
    main()