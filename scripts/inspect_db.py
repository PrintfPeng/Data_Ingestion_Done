# backend/scripts/inspect_db.py

import sys
import os
import chromadb
import json
from termcolor import colored

# [Environment Setup] กำหนด Path เพื่อให้สามารถนำเข้า Module จากโฟลเดอร์ backend ได้อย่างถูกต้อง
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# -------------------------------------------------------------------
# DATABASE CONFIGURATION
# -------------------------------------------------------------------
# DB_PATH: ตำแหน่งที่จัดเก็บข้อมูล Persistent ของ ChromaDB
DB_PATH = "./chroma_db"
# TARGET_COLLECTION: ชื่อ Collection เป้าหมายที่ต้องการตรวจสอบ (Default fallback ในโค้ด)
TARGET_COLLECTION = "my_collection" 

def inspect_chroma():
    """
    Main Inspector Logic:
    1. ตรวจสอบการเชื่อมต่อและความมีอยู่ของ Database
    2. ทำการค้นหา (Discover) Collections ทั้งหมดในระบบ
    3. ดึงตัวอย่างข้อมูล (Peeking) เพื่อวิเคราะห์ความสมบูรณ์ของ Content และ Metadata
    4. ตรวจสอบข้อมูลเฉพาะเจาะจง (Tables & Smart Intents)
    """
    print(colored(f"\n🔍 Inspecting ChromaDB at: {DB_PATH}", "cyan", attrs=["bold"]))
    
    # [Pre-flight Check] ตรวจสอบว่ามีโฟลเดอร์ Database อยู่จริงหรือไม่
    if not os.path.exists(DB_PATH):
        print(colored("❌ Database path not found!", "red"))
        return

    # 1. การเชื่อมต่อฐานข้อมูล (Database Connection)
    try:
        # ใช้ PersistentClient เพื่ออ่านข้อมูลจากดิสก์โดยตรง
        client = chromadb.PersistentClient(path=DB_PATH)
    except Exception as e:
        print(colored(f"❌ Failed to connect to ChromaDB: {e}", "red"))
        return
    
    # สำรวจรายการคอลเลกชัน (Collection Discovery)
    collections = client.list_collections()
    collection_names = [c.name for c in collections]
    print(f"📂 Found Collections: {collection_names}")
    
    if not collection_names:
        print(colored("❌ No collections found in database.", "red"))
        return

    # [Dynamic Selection Logic] หากไม่พบ TARGET_COLLECTION จะเลือกคอลเลกชันแรกที่พบอัตโนมัติ (Auto-switching)
    if TARGET_COLLECTION in collection_names:
        active_collection_name = TARGET_COLLECTION
    else:
        active_collection_name = collection_names[0]
        print(colored(f"⚠️ Collection '{TARGET_COLLECTION}' not found. Switching to '{active_collection_name}'", "yellow"))

    try:
        collection = client.get_collection(active_collection_name)
    except Exception as e:
        print(colored(f"❌ Error loading collection: {e}", "red"))
        return

    count = collection.count()
    print(colored(f"📊 Total Documents in '{active_collection_name}': {count}", "green"))
    
    if count == 0:
        print("⚠️ Database is empty.")
        return

    # -------------------------------------------------------------------
    # 2. การสุ่มตรวจสอบข้อมูลตัวอย่าง (General Data Peeking)
    # -------------------------------------------------------------------
    print(colored("\n[1] 👀 Sample Records (Random 3 items):", "yellow"))
    # ใช้ Peek เพื่อดึงข้อมูลเบื้องต้นโดยไม่ต้องระบุ Query
    peek = collection.peek(limit=3)
    
    ids = peek['ids']
    metadatas = peek['metadatas']
    documents = peek['documents']
    
    for i, (doc_id, meta, doc) in enumerate(zip(ids, metadatas, documents)):
        print(f"\n--- Item #{i+1} ---")
        print(colored(f"ID: {doc_id}", "blue"))
        # ตรวจสอบความสมบูรณ์ของ Metadata Tags (Source & Page Reference)
        src = meta.get('source', 'unknown')
        page = meta.get('page', '?')
        print(f"Type: {src} | Page: {page}")
        print(f"Metadata: {json.dumps(meta, ensure_ascii=False)}")
        # แสดงเนื้อหาข้อความโดยย่อเพื่อตรวจสอบคุณภาพการทำ Chunking
        print(f"Content (Brief): {doc[:100]}..." if len(doc) > 100 else f"Content: {doc}")

    # -------------------------------------------------------------------
    # 3. การตรวจสอบความถูกต้องของข้อมูลตาราง (Table Structural Audit)
    # -------------------------------------------------------------------
    print(colored("\n[2] 📊 Checking Table Data (source='table'):", "yellow"))
    # กรองเฉพาะข้อมูลที่มีต้นทางเป็นตาราง (Relational Data Check)
    table_results = collection.get(
        where={"source": "table"},
        limit=2
    )
    
    if len(table_results['ids']) > 0:
        for i, (doc_id, meta, doc) in enumerate(zip(table_results['ids'], table_results['metadatas'], table_results['documents'])):
            print(f"\n--- Table #{i+1} ---")
            print(colored(f"ID: {doc_id}", "magenta"))
            print(f"Table Name: {meta.get('category', 'Generic')}")
            # แสดงผลลัพธ์ในรูปแบบ Markdown เพื่อตรวจสอบว่า AI สามารถอ่านโครงสร้างตารางได้หรือไม่
            print(f"Content (Markdown/Text representation):")
            print(colored(doc[:300] + "...", "white")) 
    else:
        print("❌ No tables found in database.")

    # -------------------------------------------------------------------
    # 4. การตรวจสอบ Metadata เชิงลึก (Semantic Intent Audit)
    # -------------------------------------------------------------------
    print(colored("\n[3] 🧠 Checking Smart Metadata (Intent):", "yellow"))
    # ตรวจสอบว่ากระบวนการ Semantic Enrichment ทำงานได้ถูกต้องหรือไม่ (เช่น การฝัง Intent Tags)
    intent_results = collection.get(
        where={"source": "text"}, 
        limit=1
    )
    
    if len(intent_results['ids']) > 0:
        meta = intent_results['metadatas'][0]
        if 'intent' in meta:
            print(f"✅ Found Intent Metadata: {meta['intent']}")
        else:
            # รายงานข้อผิดพลาดกรณี Metadata ไม่เป็นไปตาม Schema ที่กำหนด
            print(f"⚠️ Intent metadata key missing. Found keys: {list(meta.keys())}")
    else:
        print("⚠️ No text chunks found.")

if __name__ == "__main__":
    inspect_chroma()