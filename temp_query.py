import psycopg2
conn = psycopg2.connect(dbname='mydb', user='sql_developer', password='Dev@123', host='103.14.123.44', port=5432)
cur = conn.cursor()
cur.execute("SELECT * FROM data_transformation WHERE to_value = 'EWB' OR from_value = 'EWB'")
print(cur.fetchall())
cur.execute("SELECT * FROM data_transformation WHERE field_name = 'Branch' OR field_name = 'Destination'")
print(cur.fetchall())
