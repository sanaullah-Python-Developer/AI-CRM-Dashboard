
import sqlite3
import hashlib
import secrets
import hmac
import streamlit as st
import pandas as pd

from database import connect_db


# ==========================================
# PASSWORD SECURITY
# ==========================================

PBKDF2_ITERATIONS = 200000


def hash_password(password):

    if not isinstance(password, str):
        raise ValueError("Password must be text.")

    salt = secrets.token_hex(16)

    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS
    ).hex()

    return f"pbkdf2${salt}${hashed}"


def verify_password(password, stored_password):

    if not isinstance(password, str):
        return False

    if not isinstance(stored_password, str):
        return False

    # PBKDF2 password verification
    if stored_password.startswith("pbkdf2$"):

        try:

            parts = stored_password.split("$")

            if len(parts) != 3:
                return False

            _, salt, old_hash = parts

            if not salt or not old_hash:
                return False

            new_hash = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                salt.encode("utf-8"),
                PBKDF2_ITERATIONS
            ).hex()

            return hmac.compare_digest(
                new_hash,
                old_hash
            )

        except Exception:

            return False

    # Legacy SHA256 verification
    old_hash = hashlib.sha256(
        password.encode("utf-8")
    ).hexdigest()

    return hmac.compare_digest(
        old_hash,
        stored_password
    )


# ==========================================
# SESSION CLEANUP
# ==========================================

def clear_user_session():

    protected_keys = {
        "logged_in",
        "user_id",
        "username",
        "full_name",
        "role",
        "employee_id",
        "prepared_invoice_pdf",
        "prepared_invoice_number"
    }

    for key in list(st.session_state.keys()):

        key_lower = str(key).lower()

        if (
            key in protected_keys
            or key_lower.startswith("ai_")
            or key_lower.startswith("chat_")
            or "chat_history" in key_lower
            or key_lower.startswith("prepared_invoice_")
        ):

            try:
                del st.session_state[key]

            except KeyError:
                pass


# ==========================================
# CREATE USERS TABLE
# ==========================================

def create_users_table():

    conn = connect_db()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                username TEXT UNIQUE NOT NULL,

                password TEXT NOT NULL,

                full_name TEXT,

                role TEXT NOT NULL DEFAULT 'Employee',

                employee_id INTEGER UNIQUE,

                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (employee_id)
                REFERENCES employees(id)
                ON DELETE SET NULL

            )
        """)

        cursor.execute("PRAGMA table_info(users)")

        columns = [
            column[1]
            for column in cursor.fetchall()
        ]

        # Older database migration
        if "employee_id" not in columns:

            cursor.execute("""
                ALTER TABLE users
                ADD COLUMN employee_id INTEGER
                REFERENCES employees(id)
                ON DELETE SET NULL
            """)

        # One login account per employee
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_users_employee_id_unique
            ON users(employee_id)
            WHERE employee_id IS NOT NULL
        """)

        # Check existing Admin
        cursor.execute("""
            SELECT id
            FROM users
            WHERE role = 'Admin'
            LIMIT 1
        """)

        admin = cursor.fetchone()

        # Create default Admin only if none exists
        if admin is None:

            cursor.execute("""
                INSERT INTO users
                (username, password, full_name, role)
                VALUES (?, ?, ?, ?)
            """, (
                "admin",
                hash_password("Admin@123"),
                "System Administrator",
                "Admin"
            ))

        conn.commit()

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ==========================================
# SESSION VALIDATION
# ==========================================

def validate_current_session():

    if not st.session_state.get("logged_in", False):
        return False

    user_id = st.session_state.get("user_id")

    if not user_id:
        return False

    conn = connect_db()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            SELECT
                id,
                username,
                full_name,
                role,
                employee_id
            FROM users
            WHERE id = ?
        """, (user_id,))

        user = cursor.fetchone()

        if not user:
            return False

        db_id = user[0]
        db_username = user[1]
        db_full_name = user[2]
        db_role = user[3]
        db_employee_id = user[4]

        # Session identity must match database
        if (
            st.session_state.get("username") != db_username
            or st.session_state.get("role") != db_role
            or st.session_state.get("employee_id") != db_employee_id
        ):

            return False

        if db_role not in ["Admin", "Employee"]:
            return False

        # Validate employee account
        if db_role == "Employee":

            if db_employee_id is None:
                return False

            cursor.execute("PRAGMA table_info(employees)")

            employee_columns = [
                column[1]
                for column in cursor.fetchall()
            ]

            if "status" in employee_columns:

                cursor.execute("""
                    SELECT status
                    FROM employees
                    WHERE id = ?
                """, (db_employee_id,))

                employee = cursor.fetchone()

                if (
                    not employee
                    or str(employee[0]).lower() != "active"
                ):

                    return False

            else:

                cursor.execute("""
                    SELECT id
                    FROM employees
                    WHERE id = ?
                """, (db_employee_id,))

                if not cursor.fetchone():
                    return False

        # Refresh trusted session details
        st.session_state["user_id"] = db_id
        st.session_state["full_name"] = db_full_name

        return True

    finally:

        conn.close()


# ==========================================
# ROLE CHECKS
# ==========================================

def require_role(allowed_roles):

    if isinstance(allowed_roles, str):
        allowed_roles = [allowed_roles]

    if not isinstance(allowed_roles, (list, tuple, set)):
        st.error("Invalid access configuration.")
        st.stop()

    if not validate_current_session():

        clear_user_session()

        st.error(
            "Your session is invalid or expired. Please login again."
        )

        st.stop()

    current_role = st.session_state.get("role")

    if current_role not in allowed_roles:

        st.error(
            "You are not authorized to access this section."
        )

        st.stop()


def require_admin():

    require_role(["Admin"])


def require_employee():

    require_role(["Employee"])


# ==========================================
# LOGIN USER
# ==========================================

def login_user(username, password):

    if not isinstance(username, str):
        return False

    if not isinstance(password, str):
        return False

    username = username.strip()

    if not username or not password:
        return False

    conn = connect_db()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            SELECT
                id,
                username,
                password,
                full_name,
                role,
                employee_id
            FROM users
            WHERE username = ?
        """, (username,))

        user = cursor.fetchone()

        if not user:
            return False

        user_id = user[0]
        db_username = user[1]
        stored_password = user[2]
        full_name = user[3]
        role = user[4]
        employee_id = user[5]

        if not verify_password(password, stored_password):
            return False

        if role not in ["Admin", "Employee"]:
            return False

        # Employee validation
        if role == "Employee":

            if employee_id is None:
                return False

            cursor.execute("PRAGMA table_info(employees)")

            employee_columns = [
                column[1]
                for column in cursor.fetchall()
            ]

            if "status" in employee_columns:

                cursor.execute("""
                    SELECT status
                    FROM employees
                    WHERE id = ?
                """, (employee_id,))

                employee = cursor.fetchone()

                if (
                    not employee
                    or str(employee[0]).lower() != "active"
                ):

                    return False

            else:

                cursor.execute("""
                    SELECT id
                    FROM employees
                    WHERE id = ?
                """, (employee_id,))

                if not cursor.fetchone():
                    return False

        # Upgrade legacy SHA256 password
        if not stored_password.startswith("pbkdf2$"):

            cursor.execute("""
                UPDATE users
                SET password = ?
                WHERE id = ?
            """, (
                hash_password(password),
                user_id
            ))

            conn.commit()

        # Start a clean user session
        clear_user_session()

        st.session_state["logged_in"] = True
        st.session_state["user_id"] = user_id
        st.session_state["username"] = db_username
        st.session_state["full_name"] = full_name
        st.session_state["role"] = role
        st.session_state["employee_id"] = employee_id

        return True

    finally:

        conn.close()


# ==========================================
# LOGOUT USER
# ==========================================

def logout_user():

    clear_user_session()

    st.rerun()


# ==========================================
# GET UNLINKED EMPLOYEES
# ==========================================

def get_unlinked_employees():

    require_admin()

    conn = connect_db()
    cursor = conn.cursor()

    try:

        cursor.execute("PRAGMA table_info(employees)")

        columns = [
            column[1]
            for column in cursor.fetchall()
        ]

        if "status" in columns:

            cursor.execute("""
                SELECT
                    e.id,
                    e.name
                FROM employees e
                LEFT JOIN users u
                    ON e.id = u.employee_id
                WHERE u.id IS NULL
                AND LOWER(e.status) = 'active'
                ORDER BY e.name COLLATE NOCASE ASC
            """)

        else:

            cursor.execute("""
                SELECT
                    e.id,
                    e.name
                FROM employees e
                LEFT JOIN users u
                    ON e.id = u.employee_id
                WHERE u.id IS NULL
                ORDER BY e.name COLLATE NOCASE ASC
            """)

        return cursor.fetchall()

    finally:

        conn.close()


# ==========================================
# CREATE EMPLOYEE LOGIN ACCOUNT
# ==========================================

def create_employee(employee_id, username, password):

    require_admin()

    if not isinstance(username, str):
        return False, "Invalid username."

    if not isinstance(password, str):
        return False, "Invalid password."

    username = username.strip()

    if not username or not password:

        return False, "Username and password are required."

    if len(username) < 3:

        return False, "Username must contain at least 3 characters."

    if len(password) < 8:

        return False, "Password must contain at least 8 characters."

    conn = connect_db()
    cursor = conn.cursor()

    try:

        # Check employee record
        cursor.execute("""
            SELECT id, name
            FROM employees
            WHERE id = ?
        """, (employee_id,))

        employee = cursor.fetchone()

        if not employee:

            return False, "Employee record not found."

        employee_name = employee[1]

        # Check employee status
        cursor.execute("PRAGMA table_info(employees)")

        columns = [
            column[1]
            for column in cursor.fetchall()
        ]

        if "status" in columns:

            cursor.execute("""
                SELECT status
                FROM employees
                WHERE id = ?
            """, (employee_id,))

            status = cursor.fetchone()

            if (
                not status
                or str(status[0]).lower() != "active"
            ):

                return False, (
                    "Inactive employee cannot have a login account."
                )

        # Check username
        cursor.execute("""
            SELECT id
            FROM users
            WHERE username = ?
        """, (username,))

        if cursor.fetchone():

            return False, "Username already exists."

        # Check existing employee login
        cursor.execute("""
            SELECT id
            FROM users
            WHERE employee_id = ?
        """, (employee_id,))

        if cursor.fetchone():

            return False, (
                "This employee already has a login account."
            )

        cursor.execute("""
            INSERT INTO users
            (
                username,
                password,
                full_name,
                role,
                employee_id
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            username,
            hash_password(password),
            employee_name,
            "Employee",
            employee_id
        ))

        conn.commit()

        return True, (
            "Employee login account created successfully."
        )

    except sqlite3.IntegrityError:

        conn.rollback()

        return False, (
            "Username or employee account already exists."
        )

    except Exception as error:

        conn.rollback()

        return False, str(error)

    finally:

        conn.close()


# ==========================================
# GET ALL USERS
# ==========================================

def get_all_users():

    require_admin()

    conn = connect_db()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            SELECT
                u.id,
                u.username,
                u.full_name,
                u.role,
                u.employee_id,
                e.name AS employee_name,
                u.created_at

            FROM users u

            LEFT JOIN employees e
                ON u.employee_id = e.id

            ORDER BY
                COALESCE(u.full_name, u.username) COLLATE NOCASE ASC,
                u.username COLLATE NOCASE ASC,
                u.id ASC
        """)

        rows = cursor.fetchall()

        return [
            {
                "ID": row[0],
                "Username": row[1],
                "Full Name": row[2],
                "Role": row[3],
                "Employee ID": row[4],
                "Linked Employee": row[5],
                "Created At": row[6]
            }
            for row in rows
        ]

    finally:

        conn.close()


# ==========================================
# DELETE EMPLOYEE LOGIN ACCOUNT
# ==========================================

def delete_employee(user_id):

    require_admin()

    conn = connect_db()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            DELETE FROM users
            WHERE id = ?
            AND role = 'Employee'
        """, (user_id,))

        conn.commit()

        return cursor.rowcount > 0

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ==========================================
# EMPLOYEE ACCOUNT MANAGEMENT
# ==========================================

def employee_account_management():

    require_admin()

    st.title("Employee Account Management")

    st.caption(
        "Create and manage login accounts for existing employees."
    )

    st.divider()

    # CREATE EMPLOYEE LOGIN

    st.subheader("Create Employee Login")

    employees = get_unlinked_employees()

    if employees:

        employee_options = {
            f"{employee[1]} (ID: {employee[0]})": employee[0]
            for employee in employees
        }

        if "employee_account_form_version" not in st.session_state:
            st.session_state["employee_account_form_version"] = 0

        form_version = st.session_state[
            "employee_account_form_version"
        ]

        with st.form(
            f"employee_account_form_{form_version}"
        ):

            selected_employee = st.selectbox(
                "Select Employee",
                list(employee_options.keys()),
                key=f"account_employee_{form_version}"
            )

            username = st.text_input(
                "Login Username",
                key=f"account_username_{form_version}"
            )

            password = st.text_input(
                "Password",
                type="password",
                key=f"account_password_{form_version}"
            )

            confirm_password = st.text_input(
                "Confirm Password",
                type="password",
                key=f"account_confirm_password_{form_version}"
            )

            submit = st.form_submit_button(
                "Create Employee Account",
                use_container_width=True
            )

            if submit:

                if password != confirm_password:

                    st.error("Passwords do not match.")

                else:

                    employee_id = employee_options[
                        selected_employee
                    ]

                    success, message = create_employee(
                        employee_id,
                        username,
                        password
                    )

                    if success:

                        st.session_state[
                            "employee_account_form_version"
                        ] += 1

                        st.success(message)
                        st.rerun()

                    else:

                        st.error(message)

    else:

        st.info(
            "No unlinked active employees found. "
            "First add an employee in Employee & Sales Team."
        )

    st.divider()

    # EXISTING USER ACCOUNTS

    st.subheader("Existing User Accounts")

    users = get_all_users()

    if users:

        df = pd.DataFrame(users)

        df["_sort_name"] = (
            df["Full Name"]
            .fillna(df["Username"])
            .astype(str)
            .str.casefold()
        )

        df = df.sort_values(
            by=["_sort_name", "Username", "ID"],
            ascending=[True, True, True]
        ).drop(columns=["_sort_name"])

        df = df.reset_index(drop=True)

        df.insert(
            0,
            "S.No",
            range(1, len(df) + 1)
        )

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        employee_users = [
            user
            for user in users
            if user["Role"] == "Employee"
        ]

        if employee_users:

            st.divider()

            st.subheader("Delete Employee Login")

            employee_users = sorted(
                employee_users,
                key=lambda user: (
                    str(
                        user["Full Name"] or
                        user["Username"]
                    ).casefold(),
                    str(user["Username"]).casefold()
                )
            )

            user_options = {
                (
                    f'{user["Username"]} - '
                    f'{user["Linked Employee"] or "Unlinked"}'
                ): user["ID"]
                for user in employee_users
            }

            selected_user = st.selectbox(
                "Select Employee Account",
                list(user_options.keys())
            )

            confirm_delete = st.checkbox(
                "I confirm that I want to delete this login account."
            )

            if st.button(
                "Delete Login Account",
                disabled=not confirm_delete
            ):

                deleted = delete_employee(
                    user_options[selected_user]
                )

                if deleted:

                    st.success(
                        "Employee login account deleted. "
                        "Employee business record remains safe."
                    )

                    st.rerun()

                else:

                    st.error(
                        "Account could not be deleted."
                    )

    else:

        st.info("No user accounts found.")


# ==========================================
# LOGIN PAGE
# ==========================================

def login_page():

    st.title("AI CRM Login")

    st.caption(
        "Secure access to your CRM Dashboard."
    )

    with st.form("login_form"):

        username = st.text_input(
            "Username"
        )

        password = st.text_input(
            "Password",
            type="password"
        )

        submit = st.form_submit_button(
            "Login",
            use_container_width=True
        )

        if submit:

            if not username or not password:

                st.warning(
                    "Please enter username and password."
                )

            else:

                if login_user(username, password):

                    st.success("Login successful!")
                    st.rerun()

                else:

                    st.error(
                        "Invalid login or employee account "
                        "is not active or linked."
                    )
