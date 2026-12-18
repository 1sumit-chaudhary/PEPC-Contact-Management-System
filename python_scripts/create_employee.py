import mysql.connector
from werkzeug.security import generate_password_hash
from getpass import getpass

connection = mysql.connector.connect(
    host="localhost",
    user="root",
    password="root",
    database="pepc_contact_db"
)

cursor = connection.cursor()

try:
    username = input("Enter employee username: ").strip()
    full_name = input("Enter employee full name: ").strip()
    password = getpass("Enter employee password: ")
    confirm_password = getpass("Confirm employee password: ")

    if not username or not full_name or not password:
        print("All fields are required.")

    elif password != confirm_password:
        print("Passwords do not match.")

    else:
        password_hash = generate_password_hash(password)

        cursor.execute("""
            INSERT INTO users (username, password_hash, full_name, role)
            VALUES (%s, %s, %s, 'employee')
        """, (username, password_hash, full_name))

        connection.commit()
        print("Employee account created successfully!")

except mysql.connector.IntegrityError:
    connection.rollback()
    print("This username already exists.")

finally:
    cursor.close()
    connection.close()