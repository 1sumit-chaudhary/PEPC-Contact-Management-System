import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
from getpass import getpass

connection = mysql.connector.connect(
    host="localhost",
    user="root",
    password="root",
    database="pepc_contact_db"
)

cursor = connection.cursor()

try:
    username = input("Enter your admin username: ").strip()

    new_password = getpass("Enter your new password: ")
    confirm_password = getpass("Confirm your new password: ")

    if new_password != confirm_password:
        print("Passwords do not match!")

    elif not new_password:
        print("Password cannot be empty!")

    else:
        password_hash = generate_password_hash(new_password)

        cursor.execute("""
            UPDATE users
            SET password_hash = %s
            WHERE username = %s AND role = 'admin'
        """, (password_hash, username))

        connection.commit()

        if cursor.rowcount > 0:
            if check_password_hash(password_hash, new_password):
                print("Password reset and verification successful!")
            else:
                print("Password verification failed!")
        else:
            print("Admin username not found.")

finally:
    cursor.close()
    connection.close()