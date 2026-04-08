
import psycopg2
import os

DB_CONFIG = {
    "host": "103.14.123.44",
    "port": 5432,
    "database": "mydb",
    "user": "sql_developer",
    "password": "Dev@123",
}

def list_clients():
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute("SELECT client_id, client_name FROM boostentryai.clients ORDER BY client_id;")
        clients = cur.fetchall()
        print("Clients Found:")
        for r in clients:
            print(f"ID: {r[0]}, Name: {r[1]}")
            
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    list_clients()
