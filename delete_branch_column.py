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
    
    # 1. Drop the branch column from pod_upload
    cursor.execute("ALTER TABLE boostentryai.pod_upload DROP COLUMN IF EXISTS branch;")
    conn.commit()
    print("✅ Deleted 'branch' column from boostentryai.pod_upload table.")
    
    # 2. Check the table structure now
    cursor.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = 'boostentryai' AND table_name = 'pod_upload';")
    print("\nUpdated Table Schema:")
    for col in cursor.fetchall():
        print(f" - {col[0]} ({col[1]})")

    cursor.close()
    conn.close()
except Exception as e:
    print("Error:", e)
