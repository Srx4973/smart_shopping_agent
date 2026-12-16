"""
【数据库与证据链模块】
基于 SQLite 实现的数据快照管理。
作用：每次检索到商品数据时，在此生成带时间戳的只读快照，并分配唯一的 Evidence_ID，确保报告结论可百分百溯源。
"""
import json
import os
import sqlite3
import uuid
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_PATH = os.path.join(BASE_DIR, "smart_shopping.db")

def init_db():
    """初始化数据库表"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # 商品快照表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS product_snapshot (
            evidence_id TEXT PRIMARY KEY,
            platform TEXT,
            title TEXT,
            spec_signature TEXT,
            original_price REAL,
            real_price REAL,
            timestamp TEXT,
            raw_json TEXT
        )
    ''')
    conn.commit()
    conn.close()

def save_product_snapshot(product: dict, real_price: float, spec_signature: str) -> str:
    """保存快照并返回证据 ID"""
    evidence_id = f"PRICE_{str(uuid.uuid4())[:8]}"
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO product_snapshot 
        (evidence_id, platform, title, spec_signature, original_price, real_price, timestamp, raw_json) 
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        evidence_id,
        product["platform"],
        product["title"],
        spec_signature,
        product["original_price"],
        real_price,
        datetime.now().isoformat(),
        json.dumps(product, ensure_ascii=False)
    ))
    conn.commit()
    conn.close()
    return evidence_id

# 初始化
init_db()