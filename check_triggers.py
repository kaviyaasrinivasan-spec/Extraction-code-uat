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
    
    # 1. Check for triggers on pod_upload and doc_processing_log
    query = """
        SELECT event_object_table, trigger_name, action_statement, action_timing
        FROM information_schema.triggers
        WHERE event_object_table IN ('pod_upload', 'doc_processing_log');
    """
    cursor.execute(query)
    print("Triggers Found:")
    for row in cursor.fetchall():
        print(f"Table: {row[0]}, Name: {row[1]}, Timing: {row[3]}\nAction: {row[2]}\n")

    # 2. Check for functions related to pod_upload
    cursor.execute("SELECT routine_name FROM information_schema.routines WHERE routine_definition LIKE '%pod_upload%' AND routine_schema = 'public';")
    print("Functions related to pod_upload in 'public':")
    for row in cursor.fetchall():
        print(f" - {row[0]}")
        
    cursor.execute("SELECT routine_name FROM information_schema.routines WHERE routine_definition LIKE '%pod_upload%' AND routine_schema = 'boostentryai';")
    print("Functions related to pod_upload in 'boostentryai':")
    for row in cursor.fetchall():
        print(f" - {row[0]}")

    cursor.close()
    conn.close()
except Exception as e:
    print("Error:", e)
