# backend/scripts/run_ocr_sample.py
import sys
import os

# [Environment Setup] เพิ่ม Current Working Directory เข้าสู่ Python Path 
# เพื่อให้ Runtime สามารถตรวจพบโมดูลภายในโปรเจกต์ (เช่น 'ingestion')
sys.path.append(os.getcwd())

# Diagnostic Marker: สำหรับยืนยันว่า Interpreter กำลังประมวลผลไฟล์ที่ถูกต้อง
print("🚀 0. Script is loading...")  

try:
    # [Dependency Validation] ตรวจสอบความพร้อมของ OCR Extractor Module
    from ingestion.ocr_extractor import ocr_extract_document
    print("✅ Import successful")
except ImportError as e:
    print(f"❌ Import failed: {e}")
    sys.exit(1)

def main():
    """
    Main Execution Logic:
    1. Validation: ตรวจสอบความมีอยู่ของไฟล์ PDF เป้าหมาย
    2. Processing: ส่งเอกสารเข้าสู่กระบวนการ OCR Pipeline (Pre-processing -> API Call)
    3. Inspection: แสดงผลลัพธ์ข้อมูลข้อความที่สกัดได้รายหน้า (Verbose Output)
    """
    print("🚀 1. Start main function")
    
    # [Configurable Parameter] กำหนด Path ของไฟล์ PDF ที่ต้องการทดสอบ 
    # (แนะนำให้ใช้ Raw String 'r' เพื่อป้องกันปัญหา Escape Character ใน Windows)
    pdf_path = r"C:\Users\ASUS\Downloads\test1.pdf"
    
    # [Pre-flight Check] ตรวจสอบการเข้าถึงไฟล์ก่อนเริ่มกระบวนการที่มีค่าใช้จ่าย (API Quota)
    if not os.path.exists(pdf_path):
        print(colored(f"❌ File not found at: {pdf_path}", "red"))
        return

    print(f"📂 2. Reading file: {pdf_path}")
    print("⏳   Please wait, sending to OCR API (Latency may vary depending on file size)...")
    
    try:
        # ดำเนินการสกัดข้อความ (OCR Execution)
        result = ocr_extract_document(pdf_path)
        
        # [Output Verification] วิเคราะห์ความสมบูรณ์ของผลลัพธ์ที่ได้รับ
        if not result.texts:
            print("⚠️ 3. OCR Finished but NO text found (Possible blank pages or API error).")
        else:
            print(f"✅ 3. OCR Finished. Found content on {len(result.texts)} pages.")
        
        # [Data Inspection] วนลูปแสดงตัวอย่างเนื้อหาที่สกัดได้จริง (Preview Mode)
        for page_info in result.texts:
            print("\n" + "=" * 50)
            print(f"📄 Page {page_info['page']}")
            print("=" * 50)
            # แสดงเฉพาะส่วนต้นของเนื้อหา (First 500 chars) เพื่อตรวจสอบคุณภาพการอ่าน
            print(page_info['content'][:500]) 
            print("\n... (content truncated for display) ...")
            
    except Exception as e:
        # [Robust Error Handling] รายงานความผิดพลาดพร้อม Stack Trace เพื่อการทำ Root Cause Analysis
        print(f"❌ Error during processing: {e}")
        import traceback
        traceback.print_exc()

# Boilerplate สำหรับการรันสคริปต์โดยตรงผ่าน Command Line
if __name__ == "__main__":
    main()