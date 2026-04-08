
import psycopg2
import os

DB_CONFIG = {
    "host": "103.14.123.44",
    "port": 5432,
    "database": "mydb",
    "user": "sql_developer",
    "password": "Dev@123",
}

def list_all_tables():
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute("SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema NOT IN ('information_schema', 'pg_catalog') ORDER BY table_schema, table_name;")
        tables = cur.fetchall()
        print("All Tables:")
        for r in tables:
            print(f"{r[0]}.{r[1]}")
            
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    list_all_tables()
