
import mysql.connector

try:
    connection = mysql.connector.connect(
        host="localhost",
        user="root",
        password="root",
        database="pepc_contact_db"
    )

    if connection.is_connected():
        print("Successfully connected to PEPC CRM database!")

    connection.close()

except mysql.connector.Error as error:
    print("Connection failed:", error)
