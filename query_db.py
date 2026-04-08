import psycopg2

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
    cursor.execute("SELECT id, di_no, seal_invoice, lr_copy, weighment_slip, client_erp_entry, created_at FROM boostentryai.pod_upload ORDER BY id DESC LIMIT 15;")
    for row in cursor.fetchall():
        print(row)
    cursor.close()
    conn.close()
except Exception as e:
    print("Error:", e)
