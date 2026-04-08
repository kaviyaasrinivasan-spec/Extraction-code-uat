import psycopg2
import uuid

DB_CONFIG = {
    "dbname": "mydb",
    "user": "sql_developer",
    "password": "Dev@123",
    "host": "103.14.123.44",
    "port": 5432,
}

try:
    conn = psycopg2.connect(**DB_CONFIG)
    cursor = conn.cursor()
    
    test_path1 = f"/root/test_seal_{uuid.uuid4().hex[:4]}.pdf"
    test_path2 = f"/root/test_lr_{uuid.uuid4().hex[:4]}.pdf"
    
    query = """
        INSERT INTO boostentryai.pod_upload 
        (di_no, seal_invoice, lr_copy, weighment_slip, client_erp_entry, branch, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, NOW())
        RETURNING id, seal_invoice
    """
    
    cursor.execute(query, (
        "TEST_DI_NO_123",
        test_path1,
        test_path2,
        None,
        "true",
        "TestBranch"
    ))
    row = cursor.fetchone()
    conn.commit()
    print("Test Insert Success! Returned ID:", row[0], "Returned Seal:", row[1])
    
    # Check directly from DB
    cursor.execute("SELECT id, di_no, seal_invoice, lr_copy FROM boostentryai.pod_upload WHERE id = %s", (row[0],))
    print("Database Read:", cursor.fetchone())
    
    cursor.close()
    conn.close()
except Exception as e:
    print("Error:", e)
