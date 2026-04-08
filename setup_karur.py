
import psycopg2
import os

DB_CONFIG = {
    "host": "103.14.123.44",
    "port": 5432,
    "database": "mydb",
    "user": "sql_developer",
    "password": "Dev@123",
}

def setup_karur():
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        
        # Check if client 4 exists
        cur.execute("SELECT client_id FROM boostentryai.clients WHERE client_id = 4;")
        if not cur.fetchone():
            cur.execute("INSERT INTO boostentryai.clients (client_id, client_name) VALUES (4, 'Karur');")
            print("Client Karur (ID 4) inserted.")
            
        # Check if format 4 exists
        cur.execute("SELECT doc_format_id FROM boostentryai.doc_formats WHERE doc_format_id = 4;")
        if not cur.fetchone():
            cur.execute("INSERT INTO boostentryai.doc_formats (doc_format_id, client_id, doc_type, doc_format_name) VALUES (4, 4, 'Invoice', 'Karur Invoice Format');")
            print("Format Karur Invoice (ID 4) inserted.")
            
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    setup_karur()
