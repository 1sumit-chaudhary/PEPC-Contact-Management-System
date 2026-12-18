import os
import mysql.connector
import pandas as pd
from io import BytesIO
from flask import Flask, render_template, request, redirect, url_for, send_file, session
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static")
)

app.secret_key = "pepc_crm_development_key_2026_change_later"

# MySQL connection
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="root",
        database="pepc_contact_db"
    )
# Login Protection
def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper

# Admin Protection
def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        if session.get("role") != "admin":
            return "Access Denied: Admin permission required.", 403

        return function(*args, **kwargs)

    return wrapper

# Login Route
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT user_id, username, password_hash,
                   full_name, role, is_active
            FROM users
            WHERE username = %s
            LIMIT 1
        """, (username,))

        user = cursor.fetchone()

        if user and user["is_active"] == 1 and check_password_hash(
            user["password_hash"], password
        ):
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]

            return redirect(url_for("home"))

        return render_template(
            "login.html",
            error="Invalid username or password."
        )

    finally:
        cursor.close()
        connection.close()


# Logout Route
@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))

# Dashboard counts
def get_dashboard_counts():
    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("SELECT COUNT(*) FROM companies")
    total_companies = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM contacts")
    total_contacts = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM companies
        WHERE membership_year IS NOT NULL
        AND membership_year != ''
    """)
    membership_records = cursor.fetchone()[0]

    cursor.close()
    connection.close()

    return total_companies, total_contacts, membership_records


# Dashboard page
@app.route("/")
@login_required
def home():
    try:
        total_companies, total_contacts, membership_records = get_dashboard_counts()
        error = None

    except mysql.connector.Error as e:
        total_companies = 0
        total_contacts = 0
        membership_records = 0
        error = str(e)

    return render_template(
        "dashboard.html",
        total_companies=total_companies,
        total_contacts=total_contacts,
        membership_records=membership_records,
        error=error
    )



# Add Company page


@app.route("/add-company", methods=["GET", "POST"])
@login_required
def add_company():

    if request.method == "POST":

        company_name = request.form.get("company_name", "").strip()
        membership_year = request.form.get("membership_year", "").strip()
        category = request.form.get("category", "").strip()
        turnover = request.form.get("turnover", "").strip()
        address = request.form.get("address", "").strip()
        city = request.form.get("city", "").strip()
        state = request.form.get("state", "").strip()

        if not company_name:
            return render_template(
                "add_company.html",
                error="Company name is required."
            )

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            query = """
                INSERT INTO companies
                (company_name, membership_year, category,
                 turnover, address, city, state, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """

            values = (
                company_name,
                membership_year or None,
                category or None,
                turnover or None,
                address or None,
                city or None,
                state or None,
                session["user_id"]
            )

            cursor.execute(query, values)
            connection.commit()

            return render_template(
                "add_company.html",
                success="Company added successfully!"
            )

        except mysql.connector.Error as e:
            connection.rollback()

            if e.errno == 1062:
                error_message = "This company already exists!"
            else:
                error_message = "Database error: " + str(e)

            return render_template(
                "add_company.html",
                error=error_message
            )

        finally:
            cursor.close()
            connection.close()

    return render_template("add_company.html")





# Companies List page with Search and Pagination
@app.route("/companies")
@login_required
def companies():

    search = request.args.get("search", "").strip()

    page = request.args.get("page", 1, type=int)
    page = max(page, 1)

    per_page = 25
    offset = (page - 1) * per_page

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Search conditions
        where_clause = ""
        search_value = f"%{search}%"

        if search:
            where_clause = """
                WHERE company_name LIKE %s
                   OR category LIKE %s
                   OR city LIKE %s
                   OR state LIKE %s
                   OR membership_year LIKE %s
            """

        # Count matching companies
        count_query = f"""
            SELECT COUNT(*) AS total
            FROM companies
            {where_clause}
        """

        if search:
            cursor.execute(
                count_query,
                (search_value,) * 5
            )
        else:
            cursor.execute(count_query)

        total_records = cursor.fetchone()["total"]

        # Calculate total pages
        total_pages = (total_records + per_page - 1) // per_page

        # Fetch companies for current page
        query = f"""
            SELECT company_id, company_name, category,
                   city, state, membership_year
            FROM companies
            {where_clause}
            ORDER BY company_name
            LIMIT %s OFFSET %s
        """

        if search:
            cursor.execute(
                query,
                (search_value,) * 5 + (per_page, offset)
            )
        else:
            cursor.execute(query, (per_page, offset))

        company_list = cursor.fetchall()

    finally:
        cursor.close()
        connection.close()

    return render_template(
        "companies.html",
        companies=company_list,
        search=search,
        page=page,
        total_pages=total_pages,
        total_records=total_records
    )


# Edit Company
@app.route("/edit-company/<int:company_id>", methods=["GET", "POST"])
@login_required
def edit_company(company_id):

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Fetch company and check ownership
        cursor.execute(
            "SELECT * FROM companies WHERE company_id = %s",
            (company_id,)
        )
        company = cursor.fetchone()

        if not company:
            return "Company not found", 404

        # Employees can edit only companies they created
        if (
            session.get("role") != "admin"
            and company["created_by"] != session.get("user_id")
        ):
            return "Access Denied: You can edit only companies created by you.", 403

        if request.method == "POST":

            company_name = request.form.get("company_name", "").strip()
            membership_year = request.form.get("membership_year", "").strip()
            category = request.form.get("category", "").strip()
            turnover = request.form.get("turnover", "").strip()
            address = request.form.get("address", "").strip()
            city = request.form.get("city", "").strip()
            state = request.form.get("state", "").strip()

            if not company_name:
                return render_template(
                    "edit_company.html",
                    company=company,
                    error="Company name is required."
                )

            query = """
                UPDATE companies
                SET company_name = %s,
                    membership_year = %s,
                    category = %s,
                    turnover = %s,
                    address = %s,
                    city = %s,
                    state = %s
                WHERE company_id = %s
            """

            values = (
                company_name,
                membership_year or None,
                category or None,
                turnover or None,
                address or None,
                city or None,
                state or None,
                company_id
            )

            cursor.execute(query, values)
            connection.commit()

            return redirect(url_for("companies"))

        return render_template(
            "edit_company.html",
            company=company
        )

    finally:
        cursor.close()
        connection.close()


# Delete Company
@app.route("/delete-company/<int:company_id>", methods=["POST"])
@admin_required
def delete_company(company_id):

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        # Check whether the company has any contacts
        cursor.execute("""
            SELECT COUNT(*)
            FROM contacts
            WHERE company_id = %s
        """, (company_id,))

        total_contacts = cursor.fetchone()[0]

        if total_contacts > 0:
            return redirect(url_for(
                "companies",
                message="Cannot delete this company because it has contact persons."
            ))

        # Delete company only if no contacts exist
        cursor.execute("""
            DELETE FROM companies
            WHERE company_id = %s
        """, (company_id,))

        connection.commit()

        return redirect(url_for(
            "companies",
            message="Company deleted successfully!"
        ))

    except mysql.connector.Error as e:
        connection.rollback()
        return "Unable to delete company: " + str(e), 500

    finally:
        cursor.close()
        connection.close()



# Contacts List page
@app.route("/contacts")
@login_required
def contacts():

    search = request.args.get("search", "").strip()

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT
    		contacts.contact_id,
    		contacts.contact_name,
    		contacts.created_by,
    		contacts.designation,
    		contacts.department,
    		contacts.email,
  		contacts.mobile,
    		companies.company_name

            FROM contacts

            INNER JOIN companies
            ON contacts.company_id = companies.company_id
        """

        if search:
            search_value = f"%{search}%"

            query += """
                WHERE contacts.contact_name LIKE %s
                   OR contacts.designation LIKE %s
                   OR contacts.department LIKE %s
                   OR contacts.email LIKE %s
                   OR contacts.mobile LIKE %s
                   OR companies.company_name LIKE %s
            """

            cursor.execute(
                query + " ORDER BY contacts.contact_name",
                (
                    search_value,
                    search_value,
                    search_value,
                    search_value,
                    search_value,
                    search_value
                )
            )

        else:
            cursor.execute(
                query + " ORDER BY contacts.contact_name"
            )

        contact_list = cursor.fetchall()

    finally:
        cursor.close()
        connection.close()

    return render_template(
        "contacts.html",
        contacts=contact_list,
        search=search
    )



@app.route("/add-contact", methods=["GET", "POST"])
@login_required
def add_contact():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT company_id, company_name
            FROM companies
            ORDER BY company_name
        """)

        company_list = cursor.fetchall()

        if request.method == "POST":

            company_id = request.form.get("company_id")
            contact_name = request.form.get("contact_name", "").strip()
            designation = request.form.get("designation", "").strip()
            department = request.form.get("department", "").strip()
            email = request.form.get("email", "").strip()
            mobile = request.form.get("mobile", "").strip()
            alternate_mobile = request.form.get("alternate_mobile", "").strip()

            if not company_id or not contact_name:
                return render_template(
                    "add_contact.html",
                    companies=company_list,
                    selected_company_id=int(company_id) if company_id else None,
                    error="Company and contact name are required."
                )

            query = """
                INSERT INTO contacts
                (company_id, contact_name, designation, department,
                 email, mobile, alternate_mobile, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """

            values = (
                company_id,
                contact_name,
                designation or None,
                department or None,
                email or None,
                mobile or None,
                alternate_mobile or None,
                session["user_id"]
            )

            cursor.execute(query, values)
            connection.commit()

            return render_template(
                "add_contact.html",
                companies=company_list,
                selected_company_id=int(company_id),
                success="Contact added successfully!"
            )

        selected_company_id = request.args.get("company_id", type=int)

        return render_template(
            "add_contact.html",
            companies=company_list,
            selected_company_id=selected_company_id
        )

    except mysql.connector.Error as e:
        connection.rollback()

        return render_template(
            "add_contact.html",
            companies=company_list,
            error=str(e)
        )

    finally:
        cursor.close()
        connection.close()



# Edit Contact
@app.route("/edit-contact/<int:contact_id>", methods=["GET", "POST"])
@login_required
def edit_contact(contact_id):

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Fetch contact and check ownership
        cursor.execute("""
            SELECT *
            FROM contacts
            WHERE contact_id = %s
        """, (contact_id,))

        contact = cursor.fetchone()

        if not contact:
            return "Contact not found", 404

        # Employees can edit only contacts they created
        if (
            session.get("role") != "admin"
            and contact["created_by"] != session.get("user_id")
        ):
            return "Access Denied: You can edit only contacts created by you.", 403

        # Fetch companies for dropdown
        cursor.execute("""
            SELECT company_id, company_name
            FROM companies
            ORDER BY company_name
        """)

        company_list = cursor.fetchall()

        if request.method == "POST":

            company_id = request.form.get("company_id")
            contact_name = request.form.get("contact_name", "").strip()
            designation = request.form.get("designation", "").strip()
            department = request.form.get("department", "").strip()
            email = request.form.get("email", "").strip()
            mobile = request.form.get("mobile", "").strip()
            alternate_mobile = request.form.get("alternate_mobile", "").strip()

            if not company_id or not contact_name:
                return render_template(
                    "edit_contact.html",
                    contact=contact,
                    companies=company_list,
                    error="Company and contact name are required."
                )

            # Verify selected company exists
            cursor.execute("""
                SELECT company_id
                FROM companies
                WHERE company_id = %s
            """, (company_id,))

            selected_company = cursor.fetchone()

            if not selected_company:
                return render_template(
                    "edit_contact.html",
                    contact=contact,
                    companies=company_list,
                    error="Please select a valid company."
                )

            query = """
                UPDATE contacts
                SET company_id = %s,
                    contact_name = %s,
                    designation = %s,
                    department = %s,
                    email = %s,
                    mobile = %s,
                    alternate_mobile = %s
                WHERE contact_id = %s
            """

            values = (
                company_id,
                contact_name,
                designation or None,
                department or None,
                email or None,
                mobile or None,
                alternate_mobile or None,
                contact_id
            )

            cursor.execute(query, values)
            connection.commit()

            return redirect(url_for("contacts"))

        return render_template(
            "edit_contact.html",
            contact=contact,
            companies=company_list
        )

    finally:
        cursor.close()
        connection.close()


# Delete Contact
@app.route("/delete-contact/<int:contact_id>", methods=["POST"])
@admin_required
def delete_contact(contact_id):

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        query = """
            DELETE FROM contacts
            WHERE contact_id = %s
        """

        cursor.execute(query, (contact_id,))
        connection.commit()

        return redirect(url_for("contacts"))

    except mysql.connector.Error as e:
        connection.rollback()
        return "Unable to delete contact: " + str(e), 500

    finally:
        cursor.close()
        connection.close()

@app.route("/company-details/<int:company_id>")
@login_required
def company_details(company_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Get company information
        cursor.execute(
            "SELECT * FROM companies WHERE company_id = %s",
            (company_id,)
        )
        company = cursor.fetchone()

        if not company:
            return "Company not found", 404

        # Get contacts belonging to this company
        cursor.execute("""
            SELECT contact_id, contact_name, designation,
                   department, email, mobile
            FROM contacts
            WHERE company_id = %s
            ORDER BY contact_name
        """, (company_id,))

        contact_list = cursor.fetchall()

        return render_template(
            "company_details.html",
            company=company,
            contacts=contact_list
        )

    finally:
        cursor.close()
        connection.close()

# Import Excel page

# Import Excel page and process uploaded workbook

@app.route("/import-excel", methods=["GET", "POST"])
@login_required
def import_excel_page():

    if request.method == "GET":
        return render_template("import_excel.html")

    uploaded_file = request.files.get("excel_file")

    if not uploaded_file or uploaded_file.filename == "":
        return render_template(
            "import_excel.html",
            error="Please select an Excel file."
        )

    if not uploaded_file.filename.lower().endswith(".xlsx"):
        return render_template(
            "import_excel.html",
            error="Only .xlsx files are supported."
        )

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        workbook = pd.ExcelFile(uploaded_file)

        required_sheets = ["Companies", "Contact Persons"]

        if not all(sheet in workbook.sheet_names for sheet in required_sheets):
            raise ValueError(
                "Excel file must contain Companies and Contact Persons sheets."
            )

        companies_df = pd.read_excel(workbook, sheet_name="Companies")
        contacts_df = pd.read_excel(workbook, sheet_name="Contact Persons")

        if "company_name" not in companies_df.columns:
            raise ValueError("Companies sheet must contain company_name.")

        if not {"company_name", "contact_name"}.issubset(contacts_df.columns):
            raise ValueError(
                "Contact Persons sheet must contain company_name and contact_name."
            )

        companies_added = 0
        companies_existing = 0
        contacts_added = 0
        contacts_skipped = 0
        rejected_details = []

        def clean_value(value):
            if pd.isna(value) or str(value).strip() == "":
                return None
            return str(value).strip()

        # Load existing companies
        cursor.execute("""
            SELECT company_id, company_name
            FROM companies
        """)

        company_map = {
            row["company_name"].strip().casefold(): row["company_id"]
            for row in cursor.fetchall()
        }

        # Import companies
        for excel_row, row in enumerate(
            companies_df.iterrows(), start=2
        ):
            row = row[1]

            company_name = clean_value(row.get("company_name"))

            if not company_name:
                rejected_details.append({
                    "sheet": "Companies",
                    "row": excel_row,
                    "company": "",
                    "reason": "Company name is missing."
                })
                continue

            company_key = company_name.casefold()

            if company_key in company_map:
                companies_existing += 1
                continue

            cursor.execute("""
                INSERT INTO companies
                (company_name, membership_year, category,
                 turnover, address, city, state, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                company_name,
                clean_value(row.get("membership_year")),
                clean_value(row.get("category")),
                clean_value(row.get("turnover")),
                clean_value(row.get("address")),
                clean_value(row.get("city")),
                clean_value(row.get("state")),
                session["user_id"]
            ))

            company_map[company_key] = cursor.lastrowid
            companies_added += 1

        # Import contact persons
        for excel_row, row in enumerate(
            contacts_df.iterrows(), start=2
        ):
            row = row[1]

            company_name = clean_value(row.get("company_name"))
            contact_name = clean_value(row.get("contact_name"))

            if not company_name:
                rejected_details.append({
                    "sheet": "Contact Persons",
                    "row": excel_row,
                    "company": "",
                    "reason": "Company name is missing."
                })
                continue

            if not contact_name:
                rejected_details.append({
                    "sheet": "Contact Persons",
                    "row": excel_row,
                    "company": company_name,
                    "reason": "Contact name is missing."
                })
                continue

            company_id = company_map.get(company_name.casefold())

            if company_id is None:
                rejected_details.append({
                    "sheet": "Contact Persons",
                    "row": excel_row,
                    "company": company_name,
                    "reason": "Company does not exist in the Companies sheet or database."
                })
                continue

            email = clean_value(row.get("email"))
            mobile = clean_value(row.get("mobile"))

            # Check for an existing contact
            cursor.execute("""
                SELECT contact_id
                FROM contacts
                WHERE company_id = %s
                  AND LOWER(TRIM(contact_name)) = LOWER(%s)
                  AND (
                      (%s IS NOT NULL AND LOWER(TRIM(COALESCE(email, ''))) = LOWER(%s))
                      OR
                      (%s IS NOT NULL AND TRIM(COALESCE(mobile, '')) = %s)
                      OR
                      (%s IS NULL AND %s IS NULL)
                  )
                LIMIT 1
            """, (
                company_id,
                contact_name,
                email, email,
                mobile, mobile,
                email, mobile
            ))

            if cursor.fetchone():
                contacts_skipped += 1
                continue

            cursor.execute("""
                INSERT INTO contacts
                (company_id, contact_name, designation, department,
                 email, mobile, alternate_mobile, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                company_id,
                contact_name,
                clean_value(row.get("designation")),
                clean_value(row.get("department")),
                email,
                mobile,
                clean_value(row.get("alternate_mobile")),
                session["user_id"]
            ))

            contacts_added += 1

        connection.commit()

        result = {
            "companies_added": companies_added,
            "companies_existing": companies_existing,
            "contacts_added": contacts_added,
            "contacts_skipped": contacts_skipped,
            "rejected_rows": len(rejected_details),
            "rejected_details": rejected_details
        }

        return render_template(
            "import_excel.html",
            result=result
        )

    except Exception as e:
        connection.rollback()

        return render_template(
            "import_excel.html",
            error=str(e)
        )

    finally:
        cursor.close()
        connection.close()



# Export Companies and Contacts to Excel
@app.route("/export-excel")
@admin_required
def export_excel():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Fetch all companies
        cursor.execute("""
            SELECT
                company_id,
                company_name,
                membership_year,
                category,
                turnover,
                address,
                city,
                state
            FROM companies
            ORDER BY company_name
        """)

        company_data = cursor.fetchall()

        # Fetch all contact persons with company names
        cursor.execute("""
            SELECT
                companies.company_name,
                contacts.contact_name,
                contacts.designation,
                contacts.department,
                contacts.email,
                contacts.mobile,
                contacts.alternate_mobile
            FROM contacts
            INNER JOIN companies
            ON contacts.company_id = companies.company_id
            ORDER BY companies.company_name, contacts.contact_name
        """)

        contact_data = cursor.fetchall()

        # Convert database records into Excel sheets
        companies_df = pd.DataFrame(company_data)
        contacts_df = pd.DataFrame(contact_data)

        # Create Excel file in memory
        output = BytesIO()

        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            companies_df.to_excel(
                writer, sheet_name="Companies", index=False
            )

            contacts_df.to_excel(
                writer, sheet_name="Contact Persons", index=False
            )

        output.seek(0)

        return send_file(
            output,
            as_attachment=True,
            download_name="PEPC_CRM_Export.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    app.run(debug=True)
