import psycopg2
DB_CONFIG = {"dbname": "mydb", "user": "sql_developer", "password": "Dev@123", "host": "103.14.123.44", "port": 5432}
try:
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute("ALTER TABLE boostentryai.pod_upload DROP COLUMN IF EXISTS branch;")
    conn.commit()
    print("Column branch dropped successfully.")
    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'pod_upload';")
    print("Columns:", [r[0] for r in cur.fetchall()])
    cur.close(); conn.close()
except Exception as e: print("Error:", e)
