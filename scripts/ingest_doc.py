# backend/scripts/ingest_doc.py

from __future__ import annotations
import logging
import argparse
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, Any

# [Service Layer] นำเข้าโมดูลสำหรับโหลดข้อมูล, แบ่ง Chunk และจัดการ Vector Database
from backend.services.loader import load_document_bundle
from backend.services.chunking import (
    text_items_to_chunks,
    image_items_to_chunks,
)
from backend.services.vector_store import index_chunks, search_similar

# Configuration ของ Logger สำหรับการติดตามสถานะการทำ Ingestion
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# -------------------------------------------------------------------
# GLOBAL CONFIGURATION
# -------------------------------------------------------------------
# รายชื่อเอกสารเป้าหมาย (Whitelist): หากปล่อยเป็น [] ระบบจะใช้ Auto-discovery scan จากโฟลเดอร์ ingested/
DOCS: list[tuple[str, str]] = []

@dataclass
class Chunk:
    """
    Data Structure สำหรับหน่วยข้อมูลย่อย (Granular Data Unit) ที่จะถูกส่งไปยัง Vector Store
    - content: ข้อความที่จะถูกทำ Embedding เพื่อการค้นหา
    - metadata: ข้อมูลบริบทประกอบสำหรับใช้ในกระบวนการ Re-ranking หรือ Filtering
    """
    id: str
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # [Identity Metadata] ฟิลด์บังคับสำหรับการทำ Traceability และตรวจสอบย้อนกลับไปถึงหน้าต้นฉบับ
    doc_id: str = ""
    doc_type: str = "generic"
    source: str = "unknown"
    page: int = 1

# -------------------------------------------------------------------
# [HYBRID UPGRADE] Smart Table Chunking Logic
# -------------------------------------------------------------------
def smart_table_to_chunks(tables: list, doc_id: str, doc_type: str = "generic"):
    """
    ตรรกะการทำ Chunking สำหรับข้อมูลตารางแบบไฮบริด (Hybrid Table Chunking):
    1. Semantic Search Support: ใช้ Markdown หรือข้อความดิบเป็น Content หลักเพื่อให้ AI ค้นหาด้วยความหมายได้
    2. Visual Linkage: หากเป็นตารางที่ซับซ้อน (Complex) จะแนบ image_path ไปใน Metadata เพื่อให้ UI แสดงผลเป็นรูปภาพ
    3. Fallback Mechanism: กรณีไม่มี Markdown จะทำการสังเคราะห์ข้อความจากหัวตารางและแถวข้อมูลเบื้องต้น
    """
    chunks = []
    for i, tbl in enumerate(tables):
        # 1. การเตรียมเนื้อหาสำหรับการทำ Vector Search (Embedding Content)
        content = getattr(tbl, "markdown", "") or ""
        
        # [Fallback Strategy] สร้างระนาบข้อมูลข้อความจากคอลัมน์และแถว (จำกัดจำนวนแถวเพื่อประหยัด Token)
        if not content and tbl.columns:
            header_str = " | ".join(map(str, tbl.columns))
            rows_str = "\n".join([" | ".join(map(str, row)) for row in tbl.rows[:5]]) 
            content = f"{header_str}\n{rows_str}"

        if not content.strip():
            continue

        # 2. การดึงค่าพิกัดและคุณลักษณะเชิงภาพ (Attribute & Extra Resolve)
        image_path = getattr(tbl, "image_path", None)
        if not image_path and tbl.extra:
            image_path = tbl.extra.get("image_path")
            
        is_complex = getattr(tbl, "is_complex", False)
        if not is_complex and tbl.extra:
            is_complex = tbl.extra.get("is_complex", False)

        # 3. การประกอบ Metadata เพื่อใช้ในกระบวนการ Retrieval-Augmented Generation (RAG)
        meta = {
            "source": "table",
            "doc_id": doc_id,
            "page": tbl.page,
            "table_id": tbl.id,
            "image_path": image_path,
            "is_complex": bool(is_complex), 
            "name": tbl.name,
            "chunk_index": i
        }
        page_val = tbl.page if isinstance(tbl.page, int) else 1
        
        chunk = Chunk(
            id=f"{doc_id}_tbl_{i}",
            content=content, 
            metadata=meta,
            doc_id=doc_id,
            doc_type=doc_type,
            source="table",
            page=page_val
        )
        chunks.append(chunk)
    return chunks

# -------------------------------------------------------------------
# DISCOVERY HELPERS: ระบบจัดการไฟล์นำเข้า
# -------------------------------------------------------------------
def discover_docs_from_ingested(root: str = "ingested") -> list[tuple[str, str]]:
    """สแกนหาเอกสารที่ผ่านการ Parser มาแล้วใน Directory เป้าหมาย (Automatic Asset Discovery)"""
    base = Path(root)
    if not base.exists():
        print(f"[WARN] โฟลเดอร์ '{root}' ยังไม่มี (ให้รัน ingestion ก่อน)")
        return []

    docs: list[tuple[str, str]] = []
    for child in base.iterdir():
        if child.is_dir():
            doc_id = child.name
            docs.append((doc_id, str(child)))
    return docs


def get_docs_to_ingest() -> list[tuple[str, str]]:
    """ตัดสินใจเลือกแหล่งข้อมูลระหว่าง Whitelist (Manual) หรือ Discovery (Auto)"""
    if DOCS:
        print("[INFO] ใช้รายการ DOCS ที่กำหนดไว้ในสคริปต์")
        return DOCS

    print("[INFO] ไม่ได้กำหนด DOCS เอง -> scan จากโฟลเดอร์ 'ingested/'")
    docs = discover_docs_from_ingested("ingested")
    if not docs:
        print("[ERROR] ไม่พบเอกสารใน 'ingested/' เลย")
    return docs


# -------------------------------------------------------------------
# INTEGRITY HELPERS: การตรวจสอบความสมบูรณ์ของ Artifacts
# -------------------------------------------------------------------
def check_ingested_folder(base_dir: str, doc_id: str) -> bool:
    """
    ตรวจสอบความพร้อมของไฟล์ (Pre-ingestion Integrity Check):
    - ต้องมี metadata.json ครบถ้วน
    - ต้องมีไฟล์ JSON ผลลัพธ์อย่างน้อยหนึ่งชุด (Enriched, Cleaned หรือ Raw)
    - ต้องมี Image Map สำหรับรูปภาพประกอบ
    """
    base_path = Path(base_dir)

    meta_path = base_path / "metadata.json"
    if not meta_path.exists():
        print(f"[WARN] skip doc_id={doc_id}: ไม่มี metadata.json ใน {base_dir}")
        return False

    # ตรวจสอบหาชุดข้อมูล Text ตามลำดับความสมบูรณ์ (Enriched > Clean > Raw)
    text_candidates = [
        base_path / "text_enriched.json",
        base_path / "text_clean.json",
        base_path / "text.json",
    ]
    if not any(p.exists() for p in text_candidates):
        print(f"[WARN] skip doc_id={doc_id}: ไม่พบไฟล์ text json")
        return False

    # ตรวจสอบหาชุดข้อมูลตาราง
    table_candidates = [
        base_path / "table_normalized.json",
        base_path / "table_clean.json",
        base_path / "table.json",
    ]
    if not any(p.exists() for p in table_candidates):
        print(f"[WARN] skip doc_id={doc_id}: ไม่พบไฟล์ table json")
        return False
    
    if not (base_path / "image.json").exists():
         print(f"[WARN] skip doc_id={doc_id}: ไม่มี image.json")
         return False

    return True


# -------------------------------------------------------------------
# MAIN ORCHESTRATOR: กระบวนการนำข้อมูลเข้าฐานข้อมูล
# -------------------------------------------------------------------
def main():
    """
    หัวใจของกระบวนการ Ingestion Pipeline:
    1. ค้นหาเอกสารเป้าหมายและตรวจสอบความสมบูรณ์
    2. โหลดข้อมูลสกัด (DocumentBundle) เข้าสู่หน่วยความจำ
    3. แปลงองค์ประกอบต่างๆ (Text, Table, Image) เป็น Chunks
    4. ทำการจัดทำดัชนี (Indexing) ลงใน Vector Store (ChromaDB)
    5. ทำการทดสอบการค้นหา (Post-ingestion Search Test) เพื่อยืนยันความถูกต้อง
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Reset DB before indexing")
    args = parser.parse_args()

    docs_to_ingest = get_docs_to_ingest()
    if not docs_to_ingest:
        print("=== Ingestion: ไม่มีเอกสารให้ ingest ===")
        return

    all_chunks = []
    ingested_doc_ids: list[str] = []

    print("=== Ingestion: start ===")
    for doc_id, base_dir in docs_to_ingest:
        print(f"\n[DOC] {doc_id} from {base_dir}")

        # 1) ดำเนินการตรวจสอบความพร้อมก่อนประมวลผล (Pre-check)
        if not check_ingested_folder(base_dir, doc_id):
            continue

        # 2) การโหลด DocumentBundle (Full Graph of Objects)
        try:
            bundle = load_document_bundle(base_dir, doc_id)
        except Exception as e:
            print(f"[ERROR] skip doc_id={doc_id}: error loading bundle -> {e}")
            continue
             
        current_doc_type = "generic"
        if bundle.metadata and hasattr(bundle.metadata, "doc_type"):
            current_doc_type = bundle.metadata.doc_type
             
        # 3) แปลงเป็น chunks แยกตามประเภทข้อมูล (Heterogeneous Chunking)
        # A. ข้อความบรรยาย (Text Chunks)
        text_chunks = text_items_to_chunks(bundle)
        
        # B. ข้อมูลตาราง (Smart Table Chunks) - รองรับการแสดงผลทั้ง Text และ Image
        table_chunks = smart_table_to_chunks(bundle.tables, doc_id, doc_type=current_doc_type)
        
        # C. รูปภาพประกอบ (Image Chunks) - สกัดจาก AI Captions
        image_chunks = image_items_to_chunks(bundle)

        doc_chunks = text_chunks + table_chunks + image_chunks

        print(f"  text chunks : {len(text_chunks)}")
        print(f"  table chunks: {len(table_chunks)}")
        print(f"  image chunks: {len(image_chunks)}")
        print(f"  total chunks: {len(doc_chunks)}")

        if doc_chunks:
            all_chunks.extend(doc_chunks)
            ingested_doc_ids.append(doc_id)
        else:
            print(f"[WARN] doc_id={doc_id} ไม่มี chunks เลย -> ข้าม")

    if not all_chunks:
        print("\n[SUMMARY] ไม่มี chunks เลย -> จบการทำงาน")
        return

    print(f"\n[SUMMARY] total chunks from all docs: {len(all_chunks)}")

    # 4) กระบวนการจัดทำดัชนีเวกเตอร์ (Vector Indexing) เข้าสู่ ChromaDB
    if args.reset:
        print("⚠️ Resetting Vector DB (Simulated)...")
        # Logic สำหรับการล้างฐานข้อมูลก่อนทำดัชนีใหม่
        
    index_chunks(all_chunks)
    print("\nIndexed all chunks into Chroma.")

    # 5) การตรวจสอบคุณภาพหลังการนำเข้า (Verification Search)
    if not ingested_doc_ids:
        return

    test_queries = []
    # สร้าง Test Case พื้นฐานสำหรับการทดสอบความแม่นยำของระบบค้นหา
    if "doc_001" in ingested_doc_ids:
        test_queries.append(("ยอดคงเหลือรวมสิ้นงวด", ["doc_001"]))
    else:
        test_queries.append(("ทดสอบค้นหา", [ingested_doc_ids[0]]))

    for query, doc_ids in test_queries:
        print("\n" + "=" * 60)
        print(f"Test search with query: {query!r} (doc_ids={doc_ids})")
        docs = search_similar(query=query, k=3, doc_ids=doc_ids)
        if not docs:
            print("  -> No results")
            continue
        for i, doc in enumerate(docs, start=1):
            print(f"\nResult #{i}")
            print("  content :", doc.page_content[:100] + "...")
            print("  metadata:", doc.metadata)

    print("\n=== Ingestion: done ===")


if __name__ == "__main__":
    main()