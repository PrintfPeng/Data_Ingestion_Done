# backend/scripts/visualize_result.py

import fitz  # PyMuPDF: สำหรับการเรนเดอร์เอกสารและการวาดกราฟิกบน PDF
import json
from pathlib import Path
import argparse
import sys

# -------------------------------------------------------------------
# VISUAL CONFIGURATION (Color Coding)
# -------------------------------------------------------------------
# กำหนดชุดสีมาตรฐานสำหรับการแยกแยะประเภทข้อมูลเชิงพื้นที่ (Spatial Categorization)
COLOR_TEXT  = (0, 1, 0)    # Green: บ่งบอกพิกัดบรรทัดข้อความ (Granular Text)
COLOR_TABLE = (1, 0, 0)    # Red: บ่งบอกขอบเขตตาราง (Table Structure)
COLOR_IMAGE = (0, 0, 1)    # Blue: บ่งบอกพื้นที่รูปภาพ (Visual Assets)

def draw_rects(page, items, color, width=1.5, label_prefix=""):
    """
    Core Drawing Engine:
    - ทำหน้าที่ Map พิกัดจาก JSON Schema เข้าสู่ Coordinate System ของหน้า PDF
    - วาดกรอบสี่เหลี่ยม (Bounding Box) ตามตำแหน่งที่สกัดได้
    - แปะป้ายรหัสไอดี (ID Labeling) เพื่อการตรวจสอบย้อนกลับ (Traceability)
    """
    for item in items:
        # ตรวจสอบความสอดคล้องของหน้า (Page Consistency)
        if item.get("page") != page.number + 1:
            continue
        
        bbox = item.get("bbox")
        if bbox:
            # bbox format: [x0, y0, x1, y1] อ้างอิงตามมาตรฐานพิกัด PDF (Point unit)
            rect = fitz.Rect(bbox)
            page.draw_rect(rect, color=color, width=width)
            
            # การทำ Annotation เบื้องต้นเพื่อระบุตัวตนของ Block
            if "id" in item:
                page.insert_text(
                    (rect.x0, rect.y0 - 2), 
                    f"{label_prefix}{item['id']}", 
                    color=color, 
                    fontsize=6
                )

def visualize_output(pdf_path: str, output_root: str = "ingested"):
    """
    Main Orchestrator สำหรับกระบวนการ Visual Debugging:
    1. Resolve Paths: ระบุตำแหน่งเอกสารต้นฉบับและผลลัพธ์จากการ Ingest
    2. Data Integration: โหลดพิกัดเชิงพื้นที่ (Spatial Data) จากชุดไฟล์ JSON (Cleaned & Normalized)
    3. Rasterization: เรนเดอร์หน้า PDF ให้กลายเป็นภาพ PNG พร้อมการวาด Overlays
    """
    pdf_path = Path(pdf_path)
    doc_id = pdf_path.stem
    ingested_dir = Path(output_root) / doc_id
    
    # [Pre-flight Check] ยืนยันความมีอยู่ของข้อมูลที่ผ่านกระบวนการ Pipeline มาแล้ว
    if not ingested_dir.exists():
        print(f"❌ ไม่พบโฟลเดอร์ผลลัพธ์ที่: {ingested_dir}")
        print("   (กรุณารันกระบวนการสกัดข้อมูลหลักก่อนเริ่มการ Visualize)")
        return

    # [Data Loading] โหลดพิกัดแยกตามประเภทโมดูล
    try:
        texts  = json.loads((ingested_dir / "text_clean.json").read_text(encoding="utf-8"))
        tables = json.loads((ingested_dir / "table_normalized.json").read_text(encoding="utf-8"))
        images = json.loads((ingested_dir / "image.json").read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        print(f"❌ พบปัญหาข้อมูล Artifacts ไม่สมบูรณ์: {e}")
        return

    # เปิด Physical PDF เพื่อใช้เป็น Base Layer ในการวาด
    doc = fitz.open(pdf_path)
    
    # เตรียม Directory สำหรับจัดเก็บผลลัพธ์การตรวจสอบ (Debug Artifacts)
    debug_dir = ingested_dir / "debug_visuals"
    debug_dir.mkdir(exist_ok=True)

    print(f"🎨 กำลังสังเคราะห์ภาพการตรวจสอบ (Overlays) ลงใน: {debug_dir} ...")

    for page_index in range(len(doc)):
        page = doc[page_index]
        
        # --- เลเยอร์ที่ 1: ข้อความ (Granular Metadata Layer) ---
        draw_rects(page, texts, COLOR_TEXT, width=0.5)
        
        # --- เลเยอร์ที่ 2: ตาราง (Structural Integrity Layer) ---
        # วาดทับเลเยอร์ข้อความเพื่อตรวจสอบ Overlay Overlap (เช่น ตารางคลุมข้อความได้ครบไหม)
        draw_rects(page, tables, COLOR_TABLE, width=2, label_prefix="TBL:")
        
        # --- เลเยอร์ที่ 3: Assets รูปภาพ (Visual Data Layer) ---
        draw_rects(page, images, COLOR_IMAGE, width=2, label_prefix="IMG:")

        # แปลงหน้า PDF เป็นรูปภาพ (Rasterization) ที่ความคมชัด 150 DPI
        pix = page.get_pixmap(dpi=150)
        output_img = debug_dir / f"page_{page_index + 1:03d}.png"
        pix.save(output_img)
    
    print(f"✅ สังเคราะห์ภาพสำเร็จ! ผลลัพธ์ถูกจัดเก็บไว้ที่: {debug_dir}")

if __name__ == "__main__":
    """
    Entrypoint สำหรับการทำ Manual Visual Audit:
    รับค่า Argument เป็น Path ของไฟล์ PDF ต้นฉบับเพื่อเริ่มกระบวนการวาดพิกัดตรวจสอบ
    """
    parser = argparse.ArgumentParser(description="Visualize Ingestion results for QA/Audit purposes.")
    parser.add_argument("pdf_path", help="Path ไปยังไฟล์ PDF ต้นฉบับ")
    args = parser.parse_args()
    
    visualize_output(args.pdf_path)