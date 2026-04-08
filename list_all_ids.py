
import psycopg2
import os

DB_CONFIG = {
    "host": "103.14.123.44",
    "port": 5432,
    "database": "mydb",
    "user": "sql_developer",
    "password": "Dev@123",
}

def list_all_clients():
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute("SELECT client_id, client_name FROM clients;")
        clients = cur.fetchall()
        print("All Clients:")
        for r in clients:
            print(f"ID: {r[0]}, Name: {r[1]}")
            
        cur.execute("SELECT doc_format_id, client_id, doc_type, doc_format_name FROM doc_formats;")
        formats = cur.fetchall()
        print("\nAll Formats:")
        for r in formats:
            print(f"Format ID: {r[0]}, Client ID: {r[1]}, Type: {r[2]}, Name: {r[3]}")
            
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    list_all_clients()
