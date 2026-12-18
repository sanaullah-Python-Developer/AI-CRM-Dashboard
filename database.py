
import sqlite3
import os
import streamlit as st
from datetime import datetime, date
import calendar
import math


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "crm.db")


def current_datetime():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def table_exists(cursor, table_name):
    cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,)
    )
    return cursor.fetchone() is not None


def get_columns(cursor, table_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    return [column[1] for column in cursor.fetchall()]


def add_column_if_missing(cursor, table_name, column_name, definition):
    if column_name not in get_columns(cursor, table_name):
        cursor.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"
        )


def safe_rollback(conn):
    try:
        if conn.in_transaction:
            conn.rollback()
    except sqlite3.Error:
        pass


def fail(conn, message, result=False):
    safe_rollback(conn)
    return result, message


def valid_number(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError, OverflowError):
        return False


# ==========================================
# USER ACCESS HELPERS
# ==========================================

def get_current_role():
    return st.session_state.get("role")


def get_current_employee_id():
    return st.session_state.get("employee_id")


def is_admin():
    return get_current_role() == "Admin"


def is_employee():
    return get_current_role() == "Employee"


def valid_employee(cursor, employee_id=None):
    if employee_id is None:
        employee_id = get_current_employee_id()

    if employee_id is None:
        return False

    cursor.execute("""
        SELECT id
        FROM employees
        WHERE id = ? AND status = 'Active'
    """, (employee_id,))

    return cursor.fetchone() is not None


def get_employee_customer_ids(cursor):
    employee_id = get_current_employee_id()

    if not valid_employee(cursor, employee_id):
        return []

    cursor.execute("""
        SELECT customer_id
        FROM customer_assignments
        WHERE employee_id = ?
    """, (employee_id,))

    return [row[0] for row in cursor.fetchall()]


def admin_only():
    return is_admin()


def can_access_crm():
    return is_admin() or is_employee()


# ==========================================
# CREATE DATABASE TABLES
# ==========================================

def create_tables():
    conn = connect_db()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT,
                phone TEXT,
                company TEXT
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT,
                source TEXT,
                status TEXT DEFAULT 'New'
            )
        """)

        add_column_if_missing(cursor, "leads", "employee_id", "INTEGER")
        add_column_if_missing(
            cursor, "leads", "forwarded_to_admin",
            "INTEGER NOT NULL DEFAULT 0"
        )
        add_column_if_missing(cursor, "leads", "forwarded_at", "TEXT")
        add_column_if_missing(cursor, "leads", "created_by_role", "TEXT")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_name TEXT NOT NULL,
                sku TEXT UNIQUE,
                category TEXT,
                unit_price REAL NOT NULL,
                stock_quantity INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE,
                phone TEXT,
                role TEXT NOT NULL,
                department TEXT,
                status TEXT DEFAULT 'Active',
                hire_date TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                order_date TEXT DEFAULT CURRENT_TIMESTAMP,
                total_amount REAL DEFAULT 0,
                payment_status TEXT DEFAULT 'Pending',
                order_status TEXT DEFAULT 'Processing',
                employee_id INTEGER,
                FOREIGN KEY (customer_id) REFERENCES customers(id),
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER,
                product_name TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                subtotal REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_number TEXT UNIQUE NOT NULL,
                order_id INTEGER UNIQUE NOT NULL,
                invoice_date TEXT DEFAULT CURRENT_TIMESTAMP,
                total_amount REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customer_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER UNIQUE NOT NULL,
                employee_id INTEGER NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE,
                FOREIGN KEY (employee_id) REFERENCES employees(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stock_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                product_name TEXT NOT NULL,
                movement_type TEXT NOT NULL,
                quantity_change INTEGER NOT NULL,
                previous_stock INTEGER NOT NULL,
                new_stock INTEGER NOT NULL,
                note TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        add_column_if_missing(cursor, "orders", "purchase_at", "TEXT")
        add_column_if_missing(cursor, "orders", "payment_completed_at", "TEXT")
        add_column_if_missing(cursor, "orders", "last_updated_at", "TEXT")
        add_column_if_missing(cursor, "orders", "payment_method", "TEXT")
        add_column_if_missing(cursor, "orders", "is_installment", "INTEGER DEFAULT 0")

        cursor.execute("""
            UPDATE orders
            SET purchase_at = order_date
            WHERE purchase_at IS NULL
        """)

        cursor.execute("""
            UPDATE orders
            SET last_updated_at = order_date
            WHERE last_updated_at IS NULL
        """)

        cursor.execute("""
            UPDATE orders
            SET payment_completed_at = order_date
            WHERE payment_status = 'Paid'
            AND payment_completed_at IS NULL
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS installment_plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER UNIQUE NOT NULL,
                customer_id INTEGER NOT NULL,
                total_amount REAL NOT NULL,
                advance_amount REAL NOT NULL,
                financed_amount REAL NOT NULL,
                duration_months INTEGER NOT NULL,
                monthly_amount REAL NOT NULL,
                start_date TEXT NOT NULL,
                status TEXT DEFAULT 'Active',
                created_at TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (customer_id) REFERENCES customers(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS installments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plan_id INTEGER NOT NULL,
                installment_number INTEGER NOT NULL,
                due_date TEXT NOT NULL,
                amount_due REAL NOT NULL,
                amount_paid REAL DEFAULT 0,
                status TEXT DEFAULT 'Pending',
                created_at TEXT NOT NULL,
                paid_at TEXT,
                FOREIGN KEY (plan_id) REFERENCES installment_plans(id) ON DELETE CASCADE,
                UNIQUE(plan_id, installment_number)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                plan_id INTEGER,
                installment_id INTEGER,
                payment_type TEXT NOT NULL,
                amount REAL NOT NULL,
                payment_method TEXT,
                reference_number TEXT,
                notes TEXT,
                payment_datetime TEXT NOT NULL,
                received_by TEXT,
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (plan_id) REFERENCES installment_plans(id),
                FOREIGN KEY (installment_id) REFERENCES installments(id)
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_orders_purchase_at
            ON orders(purchase_at)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_orders_payment_status
            ON orders(payment_status)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_orders_employee
            ON orders(employee_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_installments_due_date
            ON installments(due_date)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_payments_order_id
            ON payments(order_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_leads_employee_id
            ON leads(employee_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_leads_status
            ON leads(status)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_leads_employee_status
            ON leads(employee_id, status)
        """)

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# STOCK MOVEMENT HELPER
# ==========================================

def record_stock_movement(
    cursor,
    product_id,
    product_name,
    movement_type,
    quantity_change,
    previous_stock,
    new_stock,
    note=""
):
    cursor.execute("""
        INSERT INTO stock_movements (
            product_id,
            product_name,
            movement_type,
            quantity_change,
            previous_stock,
            new_stock,
            note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        product_id,
        product_name,
        movement_type,
        quantity_change,
        previous_stock,
        new_stock,
        note
    ))


# ==========================================
# CUSTOMER MANAGEMENT
# ==========================================

def add_customer(name, email, phone, company):
    if not can_access_crm():
        return False

    conn = connect_db()

    try:
        cursor = conn.cursor()
        employee_id = None

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return False

        cursor.execute("""
            INSERT INTO customers (name, email, phone, company)
            VALUES (?, ?, ?, ?)
        """, (name, email, phone, company))

        customer_id = cursor.lastrowid

        if employee_id is not None:
            cursor.execute("""
                INSERT INTO customer_assignments (customer_id, employee_id)
                VALUES (?, ?)
            """, (customer_id, employee_id))

        conn.commit()
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_customers():
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        if is_employee():
            employee_id = get_current_employee_id()
            cursor = conn.cursor()

            if not valid_employee(cursor, employee_id):
                return []

            return conn.execute("""
                SELECT customers.*
                FROM customers
                INNER JOIN customer_assignments
                    ON customers.id = customer_assignments.customer_id
                WHERE customer_assignments.employee_id = ?
                ORDER BY customers.id DESC
            """, (employee_id,)).fetchall()

        return conn.execute("""
            SELECT *
            FROM customers
            ORDER BY id DESC
        """).fetchall()

    finally:
        conn.close()


# ==========================================
# CRM DASHBOARD DATA
# ==========================================

def get_crm_data():
    if not can_access_crm():
        return {"customers": [], "leads": []}

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return {"customers": [], "leads": []}

            cursor.execute("""
                SELECT
                    customers.id,
                    customers.name,
                    customers.email,
                    customers.phone,
                    customers.company
                FROM customers
                JOIN customer_assignments
                    ON customers.id = customer_assignments.customer_id
                WHERE customer_assignments.employee_id = ?
                ORDER BY customers.id DESC
            """, (employee_id,))

            customers = cursor.fetchall()

            cursor.execute("""
                SELECT id, name, email, source, status
                FROM leads
                WHERE employee_id = ?
                ORDER BY id DESC
            """, (employee_id,))

            leads = cursor.fetchall()

        else:
            cursor.execute("""
                SELECT id, name, email, phone, company
                FROM customers
                ORDER BY id DESC
            """)
            customers = cursor.fetchall()

            cursor.execute("""
                SELECT id, name, email, source, status
                FROM leads
                ORDER BY id DESC
            """)
            leads = cursor.fetchall()

        return {"customers": customers, "leads": leads}

    finally:
        conn.close()


# ==========================================
# PRODUCT MANAGEMENT
# ==========================================

def add_product(product_name, sku, category, unit_price, stock_quantity):
    if not admin_only():
        return False

    try:
        if not valid_number(unit_price):
            return False

        unit_price = float(unit_price)
        stock_quantity = int(stock_quantity)

        if unit_price < 0 or stock_quantity < 0:
            return False

    except (TypeError, ValueError, OverflowError):
        return False

    conn = connect_db()

    try:
        conn.execute("""
            INSERT INTO products (
                product_name, sku, category, unit_price, stock_quantity
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            product_name, sku or None, category, unit_price, stock_quantity
        ))

        conn.commit()
        return True

    except sqlite3.IntegrityError:
        conn.rollback()
        return False

    finally:
        conn.close()


def get_products():
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        if is_employee() and not valid_employee(conn.cursor()):
            return []

        return conn.execute("""
            SELECT *
            FROM products
            ORDER BY id DESC
        """).fetchall()

    finally:
        conn.close()


def update_product(
    product_id,
    product_name,
    sku,
    category,
    unit_price,
    stock_quantity
):
    if not admin_only():
        return False

    try:
        if not valid_number(unit_price):
            return False

        unit_price = float(unit_price)
        stock_quantity = int(stock_quantity)

        if unit_price < 0 or stock_quantity < 0:
            return False

    except (TypeError, ValueError, OverflowError):
        return False

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT product_name, stock_quantity
            FROM products
            WHERE id = ?
        """, (product_id,))

        old_product = cursor.fetchone()

        if not old_product:
            conn.rollback()
            return False

        old_name, old_stock = old_product

        cursor.execute("""
            UPDATE products
            SET product_name = ?,
                sku = ?,
                category = ?,
                unit_price = ?,
                stock_quantity = ?
            WHERE id = ?
        """, (
            product_name, sku or None, category,
            unit_price, stock_quantity, product_id
        ))

        if stock_quantity != old_stock:
            record_stock_movement(
                cursor,
                product_id,
                product_name,
                "Adjustment",
                stock_quantity - old_stock,
                old_stock,
                stock_quantity,
                "Stock quantity changed through product update"
            )

        conn.commit()
        return cursor.rowcount > 0

    except sqlite3.IntegrityError:
        conn.rollback()
        return False

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# ORDER MANAGEMENT
# ==========================================

def create_order(
    customer_id,
    items,
    payment_status="Pending",
    employee_id=None
):
    if not can_access_crm():
        return False, "Access denied.", None

    if not items:
        return False, "Please add at least one product.", None

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                conn.rollback()
                return False, "Employee account is not linked correctly.", None

            payment_status = "Pending"

        elif is_admin():
            if payment_status not in ["Paid", "Pending"]:
                conn.rollback()
                return False, "Admin can initially select Paid or Pending only.", None

        else:
            conn.rollback()
            return False, "Access denied.", None

        cursor.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,)
        )

        if not cursor.fetchone():
            conn.rollback()
            return False, "Customer not found.", None

        if is_employee():
            cursor.execute("""
                SELECT 1
                FROM customer_assignments
                WHERE customer_id = ? AND employee_id = ?
            """, (customer_id, employee_id))

            if not cursor.fetchone():
                conn.rollback()
                return False, "You can create orders only for your assigned customers.", None

        if employee_id is not None:
            if not valid_employee(cursor, employee_id):
                conn.rollback()
                return False, "Employee not found or inactive.", None

        combined_items = {}

        for item in items:
            try:
                product_id = int(item["product_id"])
                quantity = item["quantity"]
            except (KeyError, TypeError, ValueError):
                conn.rollback()
                return False, "Invalid order item.", None

            if (
                not isinstance(quantity, int)
                or isinstance(quantity, bool)
                or quantity <= 0
            ):
                conn.rollback()
                return False, "Quantity must be a positive integer.", None

            combined_items[product_id] = (
                combined_items.get(product_id, 0) + quantity
            )

        order_items_data = []
        total_amount = 0.0

        for product_id, quantity in combined_items.items():
            cursor.execute("""
                SELECT product_name, unit_price, stock_quantity
                FROM products
                WHERE id = ?
            """, (product_id,))

            product = cursor.fetchone()

            if not product:
                conn.rollback()
                return False, f"Product ID {product_id} not found.", None

            name, price, stock = product

            if quantity > stock:
                conn.rollback()
                return False, (
                    f"Insufficient stock for {name}. "
                    f"Available stock: {stock}"
                ), None

            if not valid_number(price):
                conn.rollback()
                return False, f"Invalid price for {name}.", None

            price = round(float(price), 2)
            subtotal = round(price * quantity, 2)
            total_amount = round(total_amount + subtotal, 2)

            order_items_data.append({
                "product_id": product_id,
                "product_name": name,
                "quantity": quantity,
                "unit_price": price,
                "subtotal": subtotal
            })

        now = current_datetime()
        completed_at = now if payment_status == "Paid" else None

        cursor.execute("""
            INSERT INTO orders (
                customer_id,
                order_date,
                purchase_at,
                total_amount,
                payment_status,
                payment_completed_at,
                last_updated_at,
                order_status,
                employee_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Processing', ?)
        """, (
            customer_id, now, now, total_amount,
            payment_status, completed_at, now, employee_id
        ))

        order_id = cursor.lastrowid

        for item in order_items_data:
            cursor.execute("""
                INSERT INTO order_items (
                    order_id, product_id, product_name,
                    quantity, unit_price, subtotal
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                order_id,
                item["product_id"],
                item["product_name"],
                item["quantity"],
                item["unit_price"],
                item["subtotal"]
            ))

            previous_stock = cursor.execute("""
                SELECT stock_quantity
                FROM products
                WHERE id = ?
            """, (item["product_id"],)).fetchone()[0]

            new_stock = previous_stock - item["quantity"]

            cursor.execute("""
                UPDATE products
                SET stock_quantity = ?
                WHERE id = ?
            """, (new_stock, item["product_id"]))

            record_stock_movement(
                cursor,
                item["product_id"],
                item["product_name"],
                "Sale",
                -item["quantity"],
                previous_stock,
                new_stock,
                f"Automatic stock deduction for Order #{order_id}"
            )

        if payment_status == "Paid":
            cursor.execute("""
                INSERT INTO payments (
                    order_id, payment_type, amount,
                    payment_method, payment_datetime, notes, received_by
                )
                VALUES (?, 'Full Payment', ?, 'Not Specified', ?, ?, ?)
            """, (
                order_id,
                total_amount,
                now,
                "Order initially marked as Paid",
                st.session_state.get("username", "Admin")
            ))

        conn.commit()
        return True, "Order created successfully!", order_id

    except Exception as e:
        conn.rollback()
        return False, str(e), None

    finally:
        conn.close()


def get_orders():
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        base_query = """
            SELECT
                orders.id,
                customers.name,
                COALESCE(orders.purchase_at, orders.order_date),
                orders.total_amount,
                orders.payment_status,
                orders.order_status,
                employees.name
            FROM orders
            JOIN customers ON orders.customer_id = customers.id
            LEFT JOIN employees ON orders.employee_id = employees.id
        """

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(conn.cursor(), employee_id):
                return []

            return conn.execute(
                base_query + """
                    WHERE orders.employee_id = ?
                    ORDER BY orders.id DESC
                """,
                (employee_id,)
            ).fetchall()

        return conn.execute(
            base_query + " ORDER BY orders.id DESC"
        ).fetchall()

    finally:
        conn.close()


def get_order_items(order_id):
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(conn.cursor(), employee_id):
                return []

            owned_order = conn.execute("""
                SELECT 1
                FROM orders
                WHERE id = ? AND employee_id = ?
            """, (order_id, employee_id)).fetchone()

            if not owned_order:
                return []

        return conn.execute("""
            SELECT product_name, quantity, unit_price, subtotal
            FROM order_items
            WHERE order_id = ?
            ORDER BY product_name COLLATE NOCASE ASC
        """, (order_id,)).fetchall()

    finally:
        conn.close()


def update_order_status(order_id, new_status):
    if not admin_only():
        return False, "Only Admin can update order status."

    if new_status not in ["Processing", "Completed", "Cancelled"]:
        return False, "Invalid order status."

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT order_status
            FROM orders
            WHERE id = ?
        """, (order_id,))

        result = cursor.fetchone()

        if not result:
            conn.rollback()
            return False, "Order not found."

        old_status = result[0]

        if old_status == "Cancelled":
            conn.rollback()
            return False, "Cancelled orders cannot be reactivated."

        if old_status == "Completed":
            conn.rollback()
            return False, "Completed orders cannot be changed to another status."

        if new_status == "Cancelled":
            cursor.execute("""
                SELECT COUNT(*)
                FROM payments
                WHERE order_id = ?
            """, (order_id,))

            if cursor.fetchone()[0] > 0:
                conn.rollback()
                return False, "Orders with payment history cannot be cancelled."

            cursor.execute("""
                SELECT COUNT(*)
                FROM installment_plans
                WHERE order_id = ?
            """, (order_id,))

            if cursor.fetchone()[0] > 0:
                conn.rollback()
                return False, "Orders with installment plans cannot be cancelled."

            cursor.execute("""
                SELECT product_id, product_name, quantity
                FROM order_items
                WHERE order_id = ?
            """, (order_id,))

            for product_id, product_name, quantity in cursor.fetchall():
                if product_id is None:
                    conn.rollback()
                    return False, "Cannot restore stock for an old order item."

                product = cursor.execute("""
                    SELECT stock_quantity
                    FROM products
                    WHERE id = ?
                """, (product_id,)).fetchone()

                if not product:
                    conn.rollback()
                    return False, f"Product not found for order #{order_id}."

                previous_stock = product[0]
                new_stock = previous_stock + quantity

                cursor.execute("""
                    UPDATE products
                    SET stock_quantity = ?
                    WHERE id = ?
                """, (new_stock, product_id))

                record_stock_movement(
                    cursor,
                    product_id,
                    product_name,
                    "Sale Return",
                    quantity,
                    previous_stock,
                    new_stock,
                    f"Stock restored for cancelled Order #{order_id}"
                )

        cursor.execute("""
            UPDATE orders
            SET order_status = ?,
                last_updated_at = ?
            WHERE id = ?
        """, (new_status, current_datetime(), order_id))

        conn.commit()
        return True, "Order status updated successfully!"

    except Exception as e:
        conn.rollback()
        return False, str(e)

    finally:
        conn.close()


# ==========================================
# ADMIN PAYMENT STATUS UPDATE
# ==========================================

def update_payment_status(order_id, payment_status):
    if not admin_only():
        return False

    if payment_status not in ["Paid", "Pending", "Partial"]:
        return False

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT total_amount, order_status
            FROM orders
            WHERE id = ?
        """, (order_id,))

        order = cursor.fetchone()

        if not order:
            conn.rollback()
            return False

        total_amount, order_status = order

        if order_status == "Cancelled":
            conn.rollback()
            return False

        cursor.execute("""
            SELECT COUNT(*)
            FROM installment_plans
            WHERE order_id = ?
        """, (order_id,))

        if cursor.fetchone()[0] > 0:
            conn.rollback()
            return False

        cursor.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM payments
            WHERE order_id = ?
        """, (order_id,))

        already_paid = round(float(cursor.fetchone()[0]), 2)
        total_amount = round(float(total_amount), 2)
        remaining = round(total_amount - already_paid, 2)

        if already_paid > total_amount:
            conn.rollback()
            return False

        if payment_status == "Paid":
            if remaining > 0:
                now = current_datetime()

                cursor.execute("""
                    INSERT INTO payments (
                        order_id, payment_type, amount,
                        payment_method, payment_datetime, notes, received_by
                    )
                    VALUES (?, 'Full Payment', ?, 'Not Specified', ?, ?, ?)
                """, (
                    order_id,
                    remaining,
                    now,
                    "Remaining balance received through payment status update",
                    st.session_state.get("username", "Admin")
                ))

        elif payment_status == "Pending":
            if already_paid > 0:
                conn.rollback()
                return False

        elif payment_status == "Partial":
            if already_paid <= 0 or already_paid >= total_amount:
                conn.rollback()
                return False

        now = current_datetime()

        cursor.execute("""
            UPDATE orders
            SET payment_status = ?,
                payment_completed_at = ?,
                last_updated_at = ?
            WHERE id = ?
        """, (
            payment_status,
            now if payment_status == "Paid" else None,
            now,
            order_id
        ))

        conn.commit()
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# EMPLOYEE ORDER PAYMENT RECEIVING
# ==========================================

def record_order_payment(
    order_id,
    amount,
    payment_method="Cash",
    reference_number="",
    notes=""
):
    if not can_access_crm():
        return False, "Access denied."

    try:
        if not valid_number(amount):
            return False, "Invalid payment amount."

        amount = round(float(amount), 2)

        if amount <= 0:
            return False, "Payment amount must be greater than zero."

    except (TypeError, ValueError, OverflowError):
        return False, "Invalid payment amount."

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT
                total_amount,
                order_status,
                is_installment,
                employee_id
            FROM orders
            WHERE id = ?
        """, (order_id,))

        order = cursor.fetchone()

        if not order:
            conn.rollback()
            return False, "Order not found."

        total_amount, order_status, is_installment, assigned_employee = order

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                conn.rollback()
                return False, "Employee account is invalid or inactive."

            if assigned_employee != employee_id:
                conn.rollback()
                return False, "You can receive payment only for your own orders."

        elif not is_admin():
            conn.rollback()
            return False, "Access denied."

        if order_status == "Cancelled":
            conn.rollback()
            return False, "Cannot receive payment for a cancelled order."

        cursor.execute("""
            SELECT COUNT(*)
            FROM installment_plans
            WHERE order_id = ?
        """, (order_id,))

        has_installment_plan = cursor.fetchone()[0] > 0

        if is_installment or has_installment_plan:
            conn.rollback()
            return False, "Installment payments can only be received by Admin."

        total_amount = round(float(total_amount), 2)

        cursor.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM payments
            WHERE order_id = ?
        """, (order_id,))

        already_paid = round(float(cursor.fetchone()[0]), 2)
        remaining = round(total_amount - already_paid, 2)

        if remaining <= 0:
            conn.rollback()
            return False, "This order is already fully paid."

        if amount > remaining:
            conn.rollback()
            return False, (
                f"Payment exceeds remaining balance. "
                f"Remaining amount: {remaining:.2f}"
            )

        now = current_datetime()
        new_total_paid = round(already_paid + amount, 2)

        if new_total_paid >= total_amount:
            new_payment_status = "Paid"
            payment_type = "Full Payment"
            completed_at = now
        else:
            new_payment_status = "Partial"
            payment_type = "Partial Payment"
            completed_at = None

        cursor.execute("""
            INSERT INTO payments (
                order_id,
                plan_id,
                installment_id,
                payment_type,
                amount,
                payment_method,
                reference_number,
                notes,
                payment_datetime,
                received_by
            )
            VALUES (?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?)
        """, (
            order_id,
            payment_type,
            amount,
            payment_method,
            reference_number,
            notes,
            now,
            st.session_state.get("username", "Unknown")
        ))

        cursor.execute("""
            UPDATE orders
            SET payment_status = ?,
                payment_completed_at = ?,
                payment_method = ?,
                last_updated_at = ?
            WHERE id = ?
        """, (
            new_payment_status,
            completed_at,
            payment_method,
            now,
            order_id
        ))

        conn.commit()

        remaining_after_payment = round(
            max(0, total_amount - new_total_paid), 2
        )

        return True, (
            f"Payment recorded successfully. "
            f"Payment status: {new_payment_status}. "
            f"Remaining balance: {remaining_after_payment:.2f}"
        )

    except Exception as e:
        conn.rollback()
        return False, str(e)

    finally:
        conn.close()


# ==========================================
# INSTALLMENT DATE HELPERS
# ==========================================

def add_months_to_date(start_date, months):
    if isinstance(start_date, str):
        start_date = date.fromisoformat(start_date)

    month_index = start_date.month - 1 + months
    year = start_date.year + month_index // 12
    month = month_index % 12 + 1

    day = min(
        start_date.day,
        calendar.monthrange(year, month)[1]
    )

    return date(year, month, day).isoformat()


def refresh_installment_statuses(cursor, plan_id=None):
    today = date.today().isoformat()

    if plan_id is None:
        cursor.execute("""
            UPDATE installments
            SET status = 'Overdue'
            WHERE status IN ('Pending', 'Partial')
            AND due_date < ?
            AND amount_paid < amount_due
        """, (today,))

        cursor.execute("""
            UPDATE installments
            SET status = 'Pending'
            WHERE status = 'Overdue'
            AND due_date >= ?
            AND amount_paid = 0
        """, (today,))

    else:
        cursor.execute("""
            UPDATE installments
            SET status = 'Overdue'
            WHERE plan_id = ?
            AND status IN ('Pending', 'Partial')
            AND due_date < ?
            AND amount_paid < amount_due
        """, (plan_id, today))

        cursor.execute("""
            UPDATE installments
            SET status = 'Pending'
            WHERE plan_id = ?
            AND status = 'Overdue'
            AND due_date >= ?
            AND amount_paid = 0
        """, (plan_id, today))


# ==========================================
# INSTALLMENT PLAN CREATION
# ==========================================

def create_installment_plan(
    order_id,
    advance_amount,
    duration_months,
    start_date=None
):
    if not admin_only():
        return False, "Only Admin can create installment plans.", None

    if (
        not isinstance(duration_months, int)
        or isinstance(duration_months, bool)
        or duration_months <= 0
    ):
        return False, "Installment duration must be a positive number of months.", None

    try:
        if not valid_number(advance_amount):
            return False, "Invalid advance payment amount.", None

        advance_amount = round(float(advance_amount), 2)
    except (TypeError, ValueError, OverflowError):
        return False, "Invalid advance payment amount.", None

    if advance_amount <= 0:
        return False, "Advance payment is required.", None

    if start_date is None:
        start_date = date.today().isoformat()

    try:
        start_date = date.fromisoformat(str(start_date)).isoformat()
    except (ValueError, TypeError):
        return False, "Invalid installment start date.", None

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT customer_id, total_amount, payment_status,
                   order_status, is_installment
            FROM orders
            WHERE id = ?
        """, (order_id,))

        order = cursor.fetchone()

        if not order:
            conn.rollback()
            return False, "Order not found.", None

        customer_id, total_amount, payment_status, order_status, is_installment = order

        if order_status == "Cancelled":
            conn.rollback()
            return False, "Cannot create an installment plan for a cancelled order.", None

        if payment_status == "Paid":
            conn.rollback()
            return False, "A fully paid order cannot be converted into installments.", None

        if is_installment:
            conn.rollback()
            return False, "This order is already marked as an installment order.", None

        cursor.execute("""
            SELECT id
            FROM installment_plans
            WHERE order_id = ?
        """, (order_id,))

        if cursor.fetchone():
            conn.rollback()
            return False, "An installment plan already exists for this order.", None

        cursor.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM payments
            WHERE order_id = ?
        """, (order_id,))

        previous_payments = round(float(cursor.fetchone()[0]), 2)

        if previous_payments > 0:
            conn.rollback()
            return False, "This order already has payment records.", None

        total_amount = round(float(total_amount), 2)

        if advance_amount >= total_amount:
            conn.rollback()
            return False, "Advance payment must be less than the total order amount.", None

        financed_amount = round(total_amount - advance_amount, 2)
        monthly_amount = round(financed_amount / duration_months, 2)
        now = current_datetime()

        cursor.execute("""
            INSERT INTO installment_plans (
                order_id, customer_id, total_amount, advance_amount,
                financed_amount, duration_months, monthly_amount,
                start_date, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?)
        """, (
            order_id,
            customer_id,
            total_amount,
            advance_amount,
            financed_amount,
            duration_months,
            monthly_amount,
            start_date,
            now
        ))

        plan_id = cursor.lastrowid
        scheduled_total = 0.0

        for number in range(1, duration_months + 1):
            due_date = add_months_to_date(start_date, number)

            if number == duration_months:
                installment_amount = round(
                    financed_amount - scheduled_total, 2
                )
            else:
                installment_amount = monthly_amount

            scheduled_total = round(
                scheduled_total + installment_amount, 2
            )

            cursor.execute("""
                INSERT INTO installments (
                    plan_id, installment_number, due_date,
                    amount_due, amount_paid, status, created_at
                )
                VALUES (?, ?, ?, ?, 0, 'Pending', ?)
            """, (
                plan_id, number, due_date,
                installment_amount, now
            ))

        cursor.execute("""
            INSERT INTO payments (
                order_id, plan_id, installment_id, payment_type,
                amount, payment_method, payment_datetime, notes, received_by
            )
            VALUES (?, ?, NULL, 'Advance', ?, 'Not Specified', ?, ?, ?)
        """, (
            order_id,
            plan_id,
            advance_amount,
            now,
            "Advance payment received when installment plan was created",
            st.session_state.get("username", "Admin")
        ))

        cursor.execute("""
            UPDATE orders
            SET payment_status = 'Partial',
                payment_completed_at = NULL,
                last_updated_at = ?,
                is_installment = 1
            WHERE id = ?
        """, (now, order_id))

        conn.commit()
        return True, "Monthly installment plan created successfully.", plan_id

    except Exception as e:
        conn.rollback()
        return False, str(e), None

    finally:
        conn.close()


# ==========================================
# INSTALLMENT PLAN RETRIEVAL
# ==========================================

def get_installment_plans():
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        cursor = conn.cursor()
        refresh_installment_statuses(cursor)

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                conn.commit()
                return []

            cursor.execute("""
                SELECT
                    installment_plans.id,
                    installment_plans.order_id,
                    customers.name,
                    installment_plans.total_amount,
                    installment_plans.advance_amount,
                    installment_plans.financed_amount,
                    installment_plans.duration_months,
                    installment_plans.monthly_amount,
                    installment_plans.start_date,
                    installment_plans.status,
                    installment_plans.created_at
                FROM installment_plans
                JOIN orders ON installment_plans.order_id = orders.id
                JOIN customers ON installment_plans.customer_id = customers.id
                WHERE orders.employee_id = ?
                ORDER BY customers.name COLLATE NOCASE ASC,
                         installment_plans.id ASC
            """, (employee_id,))

        else:
            cursor.execute("""
                SELECT
                    installment_plans.id,
                    installment_plans.order_id,
                    customers.name,
                    installment_plans.total_amount,
                    installment_plans.advance_amount,
                    installment_plans.financed_amount,
                    installment_plans.duration_months,
                    installment_plans.monthly_amount,
                    installment_plans.start_date,
                    installment_plans.status,
                    installment_plans.created_at
                FROM installment_plans
                JOIN customers ON installment_plans.customer_id = customers.id
                ORDER BY customers.name COLLATE NOCASE ASC,
                         installment_plans.id ASC
            """)

        results = cursor.fetchall()
        conn.commit()
        return results

    finally:
        conn.close()


def get_installment_plan_details(plan_id):
    if not can_access_crm():
        return None

    conn = connect_db()

    try:
        cursor = conn.cursor()

        query = """
            SELECT
                installment_plans.id,
                installment_plans.order_id,
                installment_plans.customer_id,
                customers.name,
                installment_plans.total_amount,
                installment_plans.advance_amount,
                installment_plans.financed_amount,
                installment_plans.duration_months,
                installment_plans.monthly_amount,
                installment_plans.start_date,
                installment_plans.status,
                installment_plans.created_at,
                installment_plans.completed_at
            FROM installment_plans
            JOIN customers ON installment_plans.customer_id = customers.id
        """

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return None

            cursor.execute(query + """
                JOIN orders ON installment_plans.order_id = orders.id
                WHERE installment_plans.id = ?
                AND orders.employee_id = ?
            """, (plan_id, employee_id))

        else:
            cursor.execute(
                query + " WHERE installment_plans.id = ?",
                (plan_id,)
            )

        result = cursor.fetchone()

        if result is not None:
            refresh_installment_statuses(cursor, plan_id)
            conn.commit()

        return result

    finally:
        conn.close()


def get_installments(plan_id):
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return []

            cursor.execute("""
                SELECT installments.*
                FROM installments
                JOIN installment_plans
                    ON installments.plan_id = installment_plans.id
                JOIN orders
                    ON installment_plans.order_id = orders.id
                WHERE installments.plan_id = ?
                AND orders.employee_id = ?
                ORDER BY installments.installment_number ASC
            """, (plan_id, employee_id))

        else:
            cursor.execute("""
                SELECT *
                FROM installments
                WHERE plan_id = ?
                ORDER BY installment_number ASC
            """, (plan_id,))

        accessible = cursor.fetchall()

        if is_employee() and not accessible:
            conn.commit()
            return []

        refresh_installment_statuses(cursor, plan_id)
        conn.commit()

        if is_employee():
            cursor.execute("""
                SELECT installments.*
                FROM installments
                JOIN installment_plans
                    ON installments.plan_id = installment_plans.id
                JOIN orders
                    ON installment_plans.order_id = orders.id
                WHERE installments.plan_id = ?
                AND orders.employee_id = ?
                ORDER BY installments.installment_number ASC
            """, (plan_id, get_current_employee_id()))
        else:
            cursor.execute("""
                SELECT *
                FROM installments
                WHERE plan_id = ?
                ORDER BY installment_number ASC
            """, (plan_id,))

        return cursor.fetchall()

    finally:
        conn.close()


# ==========================================
# RECORD INSTALLMENT PAYMENT - ADMIN ONLY
# ==========================================

def record_installment_payment(
    plan_id,
    installment_id,
    amount,
    payment_method="Cash",
    reference_number="",
    notes=""
):
    if not admin_only():
        return False, "Only Admin can receive installment payments."

    try:
        if not valid_number(amount):
            return False, "Invalid payment amount."

        amount = round(float(amount), 2)
    except (TypeError, ValueError, OverflowError):
        return False, "Invalid payment amount."

    if amount <= 0:
        return False, "Payment amount must be greater than zero."

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT
                installment_plans.order_id,
                installment_plans.status,
                orders.order_status
            FROM installment_plans
            JOIN orders ON installment_plans.order_id = orders.id
            WHERE installment_plans.id = ?
        """, (plan_id,))

        plan = cursor.fetchone()

        if not plan:
            conn.rollback()
            return False, "Installment plan not found."

        order_id, plan_status, order_status = plan

        if plan_status == "Completed":
            conn.rollback()
            return False, "This installment plan is already completed."

        if order_status == "Cancelled":
            conn.rollback()
            return False, "Cannot receive payment for a cancelled order."

        cursor.execute("""
            SELECT amount_due, amount_paid, status
            FROM installments
            WHERE id = ? AND plan_id = ?
        """, (installment_id, plan_id))

        installment = cursor.fetchone()

        if not installment:
            conn.rollback()
            return False, "Installment not found in this plan."

        amount_due, amount_paid, installment_status = installment
        remaining = round(float(amount_due) - float(amount_paid), 2)

        if remaining <= 0:
            conn.rollback()
            return False, "This installment is already fully paid."

        if amount > remaining:
            conn.rollback()
            return False, (
                f"Payment exceeds this installment's remaining amount "
                f"({remaining:.2f})."
            )

        now = current_datetime()

        cursor.execute("""
            INSERT INTO payments (
                order_id, plan_id, installment_id, payment_type,
                amount, payment_method, reference_number, notes,
                payment_datetime, received_by
            )
            VALUES (?, ?, ?, 'Installment', ?, ?, ?, ?, ?, ?)
        """, (
            order_id,
            plan_id,
            installment_id,
            amount,
            payment_method,
            reference_number,
            notes,
            now,
            st.session_state.get("username", "Admin")
        ))

        new_paid = round(float(amount_paid) + amount, 2)

        if new_paid >= float(amount_due):
            new_status = "Paid"
            paid_at = now
        else:
            new_status = "Partial"
            paid_at = None

        cursor.execute("""
            UPDATE installments
            SET amount_paid = ?,
                status = ?,
                paid_at = ?
            WHERE id = ?
        """, (new_paid, new_status, paid_at, installment_id))

        cursor.execute("""
            SELECT
                installment_plans.total_amount,
                COALESCE(SUM(payments.amount), 0)
            FROM installment_plans
            LEFT JOIN payments
                ON installment_plans.id = payments.plan_id
            WHERE installment_plans.id = ?
            GROUP BY installment_plans.id
        """, (plan_id,))

        total_amount, total_paid = cursor.fetchone()

        total_amount = round(float(total_amount), 2)
        total_paid = round(float(total_paid), 2)
        remaining_balance = round(max(0, total_amount - total_paid), 2)

        cursor.execute("""
            SELECT COUNT(*)
            FROM installments
            WHERE plan_id = ?
            AND amount_paid < amount_due
        """, (plan_id,))

        unpaid_installments = cursor.fetchone()[0]

        if remaining_balance == 0 and unpaid_installments == 0:
            cursor.execute("""
                UPDATE installment_plans
                SET status = 'Completed',
                    completed_at = ?
                WHERE id = ?
            """, (now, plan_id))

            cursor.execute("""
                UPDATE orders
                SET payment_status = 'Paid',
                    payment_completed_at = ?,
                    last_updated_at = ?
                WHERE id = ?
            """, (now, now, order_id))

        else:
            cursor.execute("""
                UPDATE installment_plans
                SET status = 'Active'
                WHERE id = ?
            """, (plan_id,))

            cursor.execute("""
                UPDATE orders
                SET payment_status = 'Partial',
                    payment_completed_at = NULL,
                    last_updated_at = ?
                WHERE id = ?
            """, (now, order_id))

        conn.commit()

        return True, (
            f"Payment recorded successfully. "
            f"Remaining balance: {remaining_balance:.2f}"
        )

    except Exception as e:
        conn.rollback()
        return False, str(e)

    finally:
        conn.close()


# ==========================================
# PAYMENT HISTORY
# ==========================================

def get_payment_history(order_id):
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return []

            cursor.execute("""
                SELECT 1
                FROM orders
                WHERE id = ? AND employee_id = ?
            """, (order_id, employee_id))

            if not cursor.fetchone():
                return []

        cursor.execute("""
            SELECT
                payments.id,
                payments.payment_type,
                payments.amount,
                payments.payment_method,
                payments.reference_number,
                payments.notes,
                payments.payment_datetime,
                payments.received_by,
                installments.installment_number
            FROM payments
            LEFT JOIN installments
                ON payments.installment_id = installments.id
            WHERE payments.order_id = ?
            ORDER BY payments.payment_datetime ASC, payments.id ASC
        """, (order_id,))

        return cursor.fetchall()

    finally:
        conn.close()


def get_plan_payment_history(plan_id):
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return []

            cursor.execute("""
                SELECT 1
                FROM installment_plans
                JOIN orders ON installment_plans.order_id = orders.id
                WHERE installment_plans.id = ?
                AND orders.employee_id = ?
            """, (plan_id, employee_id))

            if not cursor.fetchone():
                return []

        cursor.execute("""
            SELECT
                payments.id,
                payments.payment_type,
                payments.amount,
                payments.payment_method,
                payments.reference_number,
                payments.notes,
                payments.payment_datetime,
                payments.received_by,
                installments.installment_number
            FROM payments
            LEFT JOIN installments
                ON payments.installment_id = installments.id
            WHERE payments.plan_id = ?
            ORDER BY payments.payment_datetime ASC, payments.id ASC
        """, (plan_id,))

        return cursor.fetchall()

    finally:
        conn.close()


def get_installment_balance(plan_id):
    if not can_access_crm():
        return None

    conn = connect_db()

    try:
        cursor = conn.cursor()

        query = """
            SELECT
                installment_plans.total_amount,
                COALESCE(SUM(payments.amount), 0)
            FROM installment_plans
            LEFT JOIN payments
                ON installment_plans.id = payments.plan_id
        """

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return None

            cursor.execute(query + """
                JOIN orders ON installment_plans.order_id = orders.id
                WHERE installment_plans.id = ?
                AND orders.employee_id = ?
                GROUP BY installment_plans.id
            """, (plan_id, employee_id))

        else:
            cursor.execute(query + """
                WHERE installment_plans.id = ?
                GROUP BY installment_plans.id
            """, (plan_id,))

        result = cursor.fetchone()

        if not result:
            return None

        total_amount, total_paid = result
        total_amount = round(float(total_amount), 2)
        total_paid = round(float(total_paid), 2)

        return {
            "total_amount": total_amount,
            "total_paid": total_paid,
            "remaining_balance": round(max(0, total_amount - total_paid), 2)
        }

    finally:
        conn.close()


def get_overdue_installments():
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        cursor = conn.cursor()
        refresh_installment_statuses(cursor)

        query = """
            SELECT
                installments.id,
                installment_plans.id,
                installment_plans.order_id,
                customers.name,
                installments.installment_number,
                installments.due_date,
                installments.amount_due,
                installments.amount_paid,
                installments.status
            FROM installments
            JOIN installment_plans
                ON installments.plan_id = installment_plans.id
            JOIN orders
                ON installment_plans.order_id = orders.id
            JOIN customers
                ON installment_plans.customer_id = customers.id
            WHERE installments.status = 'Overdue'
        """

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                conn.commit()
                return []

            cursor.execute(
                query + """
                    AND orders.employee_id = ?
                    ORDER BY installments.due_date ASC,
                             customers.name COLLATE NOCASE ASC
                """,
                (employee_id,)
            )
        else:
            cursor.execute(
                query + """
                    ORDER BY installments.due_date ASC,
                             customers.name COLLATE NOCASE ASC
                """
            )

        results = cursor.fetchall()
        conn.commit()
        return results

    finally:
        conn.close()


# ==========================================
# INVOICE MANAGEMENT
# ==========================================

def create_invoice(order_id):
    if not can_access_crm():
        return False, "Access denied.", None

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT id, invoice_number
            FROM invoices
            WHERE order_id = ?
        """, (order_id,))

        existing = cursor.fetchone()

        if existing:
            conn.rollback()
            return False, "Invoice already exists for this order.", existing[1]

        cursor.execute("""
            SELECT total_amount, order_status, employee_id
            FROM orders
            WHERE id = ?
        """, (order_id,))

        order = cursor.fetchone()

        if not order:
            conn.rollback()
            return False, "Order not found.", None

        total_amount, order_status, assigned_employee = order

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                conn.rollback()
                return False, "Employee account is invalid or inactive.", None

            if assigned_employee != employee_id:
                conn.rollback()
                return False, "You can create invoices only for your own orders.", None

        elif not is_admin():
            conn.rollback()
            return False, "Access denied.", None

        if order_status == "Cancelled":
            conn.rollback()
            return False, "Cannot create invoice for a cancelled order.", None

        invoice_number = f"INV-{order_id:05d}"

        cursor.execute("""
            INSERT INTO invoices (
                invoice_number, order_id, total_amount, invoice_date
            )
            VALUES (?, ?, ?, ?)
        """, (
            invoice_number,
            order_id,
            total_amount,
            current_datetime()
        ))

        conn.commit()
        return True, "Invoice created successfully!", invoice_number

    except sqlite3.IntegrityError:
        conn.rollback()
        return False, "Invoice already exists for this order.", None

    except Exception as e:
        conn.rollback()
        return False, str(e), None

    finally:
        conn.close()


def get_invoices():
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        query = """
            SELECT
                invoices.id,
                invoices.invoice_number,
                invoices.order_id,
                customers.name,
                invoices.invoice_date,
                invoices.total_amount,
                orders.payment_status
            FROM invoices
            JOIN orders ON invoices.order_id = orders.id
            JOIN customers ON orders.customer_id = customers.id
        """

        if is_employee():
            employee_id = get_current_employee_id()
            cursor = conn.cursor()

            if not valid_employee(cursor, employee_id):
                return []

            cursor.execute(query + """
                WHERE orders.employee_id = ?
                ORDER BY invoices.id DESC
            """, (employee_id,))

            return cursor.fetchall()

        return conn.execute(
            query + " ORDER BY invoices.id DESC"
        ).fetchall()

    finally:
        conn.close()


def get_invoice_details(invoice_number):
    if not can_access_crm():
        return None, []

    conn = connect_db()

    try:
        cursor = conn.cursor()

        query = """
            SELECT
                invoices.invoice_number,
                invoices.invoice_date,
                invoices.total_amount,
                orders.id,
                orders.payment_status,
                orders.order_status,
                customers.name,
                customers.email,
                customers.phone,
                customers.company
            FROM invoices
            JOIN orders ON invoices.order_id = orders.id
            JOIN customers ON orders.customer_id = customers.id
            WHERE invoices.invoice_number = ?
        """

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return None, []

            cursor.execute("""
                SELECT
                    invoices.invoice_number,
                    invoices.invoice_date,
                    invoices.total_amount,
                    orders.id,
                    orders.payment_status,
                    orders.order_status,
                    customers.name,
                    customers.email,
                    customers.phone,
                    customers.company
                FROM invoices
                JOIN orders ON invoices.order_id = orders.id
                JOIN customers ON orders.customer_id = customers.id
                WHERE invoices.invoice_number = ?
                AND orders.employee_id = ?
            """, (invoice_number, employee_id))

        else:
            cursor.execute(query, (invoice_number,))

        invoice = cursor.fetchone()

        if not invoice:
            return None, []

        cursor.execute("""
            SELECT product_name, quantity, unit_price, subtotal
            FROM order_items
            WHERE order_id = ?
            ORDER BY product_name COLLATE NOCASE ASC
        """, (invoice[3],))

        return invoice, cursor.fetchall()

    finally:
        conn.close()


# ==========================================
# EMPLOYEE MANAGEMENT
# ==========================================

def add_employee(name, email, phone, role, department):
    if not admin_only():
        return False

    conn = connect_db()

    try:
        conn.execute("""
            INSERT INTO employees (name, email, phone, role, department)
            VALUES (?, ?, ?, ?, ?)
        """, (name, email or None, phone, role, department))

        conn.commit()
        return True

    except sqlite3.IntegrityError:
        conn.rollback()
        return False

    finally:
        conn.close()


def get_employees():
    if not admin_only():
        return []

    conn = connect_db()

    try:
        return conn.execute("""
            SELECT *
            FROM employees
            ORDER BY id DESC
        """).fetchall()

    finally:
        conn.close()


def update_employee(
    employee_id,
    name,
    email,
    phone,
    role,
    department,
    status
):
    if not admin_only():
        return False

    conn = connect_db()

    try:
        cursor = conn.execute("""
            UPDATE employees
            SET name = ?,
                email = ?,
                phone = ?,
                role = ?,
                department = ?,
                status = ?
            WHERE id = ?
        """, (
            name, email or None, phone, role,
            department, status, employee_id
        ))

        conn.commit()
        return cursor.rowcount > 0

    except sqlite3.IntegrityError:
        conn.rollback()
        return False

    finally:
        conn.close()


def delete_employee(employee_id):
    if not admin_only():
        return False

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT COUNT(*)
            FROM orders
            WHERE employee_id = ?
        """, (employee_id,))

        if cursor.fetchone()[0] > 0:
            conn.rollback()
            return False

        if table_exists(cursor, "leads"):
            lead_columns = get_columns(cursor, "leads")

            if "employee_id" in lead_columns:
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM leads
                    WHERE employee_id = ?
                """, (employee_id,))

                if cursor.fetchone()[0] > 0:
                    conn.rollback()
                    return False

        if table_exists(cursor, "users"):
            user_columns = get_columns(cursor, "users")

            if "employee_id" in user_columns:
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM users
                    WHERE employee_id = ?
                """, (employee_id,))

                if cursor.fetchone()[0] > 0:
                    conn.rollback()
                    return False

        cursor.execute("""
            DELETE FROM customer_assignments
            WHERE employee_id = ?
        """, (employee_id,))

        cursor.execute("""
            DELETE FROM employees
            WHERE id = ?
        """, (employee_id,))

        deleted = cursor.rowcount > 0
        conn.commit()
        return deleted

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# CUSTOMER-EMPLOYEE ASSIGNMENTS
# ==========================================

def assign_employee_to_customer(customer_id, employee_id):
    if not admin_only():
        return False

    conn = connect_db()

    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,)
        )

        if not cursor.fetchone():
            return False

        if not valid_employee(cursor, employee_id):
            return False

        cursor.execute("""
            INSERT INTO customer_assignments (customer_id, employee_id)
            VALUES (?, ?)
            ON CONFLICT(customer_id)
            DO UPDATE SET employee_id = excluded.employee_id
        """, (customer_id, employee_id))

        conn.commit()
        return True

    except sqlite3.IntegrityError:
        conn.rollback()
        return False

    finally:
        conn.close()


def get_customer_assignments():
    if not admin_only():
        return []

    conn = connect_db()

    try:
        return conn.execute("""
            SELECT
                customer_assignments.id,
                customers.id,
                customers.name,
                customer_assignments.employee_id,
                employees.name,
                employees.role
            FROM customer_assignments
            JOIN customers ON customer_assignments.customer_id = customers.id
            JOIN employees ON customer_assignments.employee_id = employees.id
            ORDER BY customers.name COLLATE NOCASE ASC,
                     employees.name COLLATE NOCASE ASC
        """).fetchall()

    finally:
        conn.close()


# ==========================================
# EMPLOYEE SALES PERFORMANCE
# ==========================================

def get_employee_sales_performance():
    if not admin_only():
        return []

    conn = connect_db()

    try:
        return conn.execute("""
            SELECT
                employees.id,
                employees.name,
                employees.role,
                COUNT(orders.id),
                COALESCE(SUM(orders.total_amount), 0)
            FROM employees
            LEFT JOIN orders
                ON employees.id = orders.employee_id
                AND orders.order_status = 'Completed'
            GROUP BY employees.id
            ORDER BY 5 DESC
        """).fetchall()

    finally:
        conn.close()


# ==========================================
# DASHBOARD BUSINESS STATISTICS
# ==========================================

def get_dashboard_stats():
    stats = {
        "customers": 0,
        "orders": 0,
        "revenue": 0,
        "pending_orders": 0,
        "leads": 0,
        "new_leads": 0,
        "products": 0,
        "low_stock": 0
    }

    if not can_access_crm():
        return stats

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return stats

            cursor.execute("""
                SELECT COUNT(*)
                FROM customer_assignments
                WHERE employee_id = ?
            """, (employee_id,))
            stats["customers"] = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*)
                FROM orders
                WHERE employee_id = ?
            """, (employee_id,))
            stats["orders"] = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COALESCE(SUM(total_amount), 0)
                FROM orders
                WHERE employee_id = ?
                AND order_status = 'Completed'
            """, (employee_id,))
            stats["revenue"] = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*)
                FROM orders
                WHERE employee_id = ?
                AND order_status = 'Processing'
            """, (employee_id,))
            stats["pending_orders"] = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*)
                FROM leads
                WHERE employee_id = ?
            """, (employee_id,))
            stats["leads"] = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*)
                FROM leads
                WHERE employee_id = ?
                AND status = 'New'
            """, (employee_id,))
            stats["new_leads"] = cursor.fetchone()[0]

            return stats

        if not is_admin():
            return stats

        cursor.execute("SELECT COUNT(*) FROM customers")
        stats["customers"] = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM orders")
        stats["orders"] = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COALESCE(SUM(total_amount), 0)
            FROM orders
            WHERE order_status = 'Completed'
        """)
        stats["revenue"] = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM orders
            WHERE order_status = 'Processing'
        """)
        stats["pending_orders"] = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM leads")
        stats["leads"] = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM leads
            WHERE status = 'New'
        """)
        stats["new_leads"] = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM products")
        stats["products"] = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM products
            WHERE stock_quantity BETWEEN 1 AND 5
        """)
        stats["low_stock"] = cursor.fetchone()[0]

        return stats

    finally:
        conn.close()


# ==========================================
# INVENTORY INSIGHTS
# ==========================================

def get_inventory_insights():
    empty_result = {
        "total_stock_units": 0,
        "low_stock": 0,
        "out_of_stock": 0,
        "best_sellers": []
    }

    if not can_access_crm():
        return empty_result

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if is_employee():
            if not valid_employee(cursor):
                return empty_result

            total_stock_units = 0
            low_stock = 0
            out_of_stock = 0

        else:
            cursor.execute("""
                SELECT COALESCE(SUM(stock_quantity), 0)
                FROM products
            """)
            total_stock_units = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*)
                FROM products
                WHERE stock_quantity BETWEEN 1 AND 5
            """)
            low_stock = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*)
                FROM products
                WHERE stock_quantity <= 0
            """)
            out_of_stock = cursor.fetchone()[0]

        if is_employee():
            employee_id = get_current_employee_id()

            cursor.execute("""
                SELECT
                    order_items.product_name,
                    SUM(order_items.quantity) AS units_sold,
                    SUM(order_items.subtotal) AS total_sales
                FROM order_items
                JOIN orders ON order_items.order_id = orders.id
                WHERE orders.order_status = 'Completed'
                AND orders.employee_id = ?
                GROUP BY order_items.product_id, order_items.product_name
                ORDER BY units_sold DESC
                LIMIT 5
            """, (employee_id,))

            best_sellers = cursor.fetchall()

        else:
            cursor.execute("""
                SELECT
                    order_items.product_name,
                    SUM(order_items.quantity) AS units_sold,
                    SUM(order_items.subtotal) AS total_sales
                FROM order_items
                JOIN orders ON order_items.order_id = orders.id
                WHERE orders.order_status = 'Completed'
                GROUP BY order_items.product_id, order_items.product_name
                ORDER BY units_sold DESC
                LIMIT 5
            """)

            best_sellers = cursor.fetchall()

        return {
            "total_stock_units": total_stock_units,
            "low_stock": low_stock,
            "out_of_stock": out_of_stock,
            "best_sellers": best_sellers
        }

    finally:
        conn.close()


# ==========================================
# STOCK MANAGEMENT
# ==========================================

def adjust_product_stock(
    product_id,
    quantity_change,
    movement_type,
    note=""
):
    if not admin_only():
        return False, "Only Admin can adjust product stock."

    if movement_type not in ["Stock In", "Stock Out", "Adjustment"]:
        return False, "Invalid movement type."

    if (
        not isinstance(quantity_change, int)
        or isinstance(quantity_change, bool)
        or quantity_change == 0
    ):
        return False, "Quantity must be a non-zero integer."

    if movement_type == "Stock In" and quantity_change < 0:
        return False, "Stock In quantity must be positive."

    if movement_type == "Stock Out" and quantity_change > 0:
        return False, "Stock Out quantity must be negative."

    conn = connect_db()

    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT product_name, stock_quantity
            FROM products
            WHERE id = ?
        """, (product_id,))

        product = cursor.fetchone()

        if not product:
            conn.rollback()
            return False, "Product not found."

        product_name, previous_stock = product
        new_stock = previous_stock + quantity_change

        if new_stock < 0:
            conn.rollback()
            return False, "Insufficient stock."

        cursor.execute("""
            UPDATE products
            SET stock_quantity = ?
            WHERE id = ?
        """, (new_stock, product_id))

        record_stock_movement(
            cursor,
            product_id,
            product_name,
            movement_type,
            quantity_change,
            previous_stock,
            new_stock,
            note
        )

        conn.commit()
        return True, f"Stock updated successfully! New stock: {new_stock}"

    except Exception as e:
        conn.rollback()
        return False, str(e)

    finally:
        conn.close()


def get_stock_movements():
    if not admin_only():
        return []

    conn = connect_db()

    try:
        return conn.execute("""
            SELECT
                id,
                product_name,
                movement_type,
                quantity_change,
                previous_stock,
                new_stock,
                note,
                created_at
            FROM stock_movements
            ORDER BY id DESC
        """).fetchall()

    finally:
        conn.close()


# ==========================================
# SALES TREND DATA
# ==========================================

def get_sales_trend(period="daily"):
    if period not in ["daily", "monthly"]:
        return []

    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        cursor = conn.cursor()

        date_expression = (
            "DATE(COALESCE(purchase_at, order_date))"
            if period == "daily"
            else "STRFTIME('%Y-%m', COALESCE(purchase_at, order_date))"
        )

        query = f"""
            SELECT
                {date_expression} AS sales_period,
                ROUND(SUM(total_amount), 2) AS revenue,
                COUNT(*) AS order_count
            FROM orders
            WHERE order_status = 'Completed'
        """

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return []

            cursor.execute(
                query + f"""
                    AND employee_id = ?
                    GROUP BY {date_expression}
                    ORDER BY sales_period ASC
                """,
                (employee_id,)
            )

        else:
            cursor.execute(
                query + f"""
                    GROUP BY {date_expression}
                    ORDER BY sales_period ASC
                """
            )

        return cursor.fetchall()

    finally:
        conn.close()


def get_payment_trend(period="daily"):
    if period not in ["daily", "monthly"]:
        return []

    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        cursor = conn.cursor()

        date_expression = (
            "DATE(payments.payment_datetime)"
            if period == "daily"
            else "STRFTIME('%Y-%m', payments.payment_datetime)"
        )

        query = f"""
            SELECT
                {date_expression},
                ROUND(SUM(payments.amount), 2),
                COUNT(payments.id)
            FROM payments
            JOIN orders ON payments.order_id = orders.id
        """

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return []

            cursor.execute(
                query + f"""
                    WHERE orders.employee_id = ?
                    GROUP BY {date_expression}
                    ORDER BY {date_expression} ASC
                """,
                (employee_id,)
            )

        else:
            cursor.execute(
                query + f"""
                    GROUP BY {date_expression}
                    ORDER BY {date_expression} ASC
                """
            )

        return cursor.fetchall()

    finally:
        conn.close()


# ==========================================
# CUSTOMER PURCHASE HISTORY
# ==========================================

def get_customer_purchase_history(customer_id):
    if not can_access_crm():
        return []

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if is_employee():
            employee_id = get_current_employee_id()

            if not valid_employee(cursor, employee_id):
                return []

            cursor.execute("""
                SELECT 1
                FROM customer_assignments
                WHERE customer_id = ?
                AND employee_id = ?
            """, (customer_id, employee_id))

            if not cursor.fetchone():
                return []

        cursor.execute("""
            SELECT
                orders.id,
                COALESCE(orders.purchase_at, orders.order_date),
                orders.total_amount,
                orders.payment_status,
                orders.order_status,
                orders.payment_completed_at,
                orders.is_installment
            FROM orders
            WHERE orders.customer_id = ?
            ORDER BY COALESCE(orders.purchase_at, orders.order_date) DESC,
                     orders.id DESC
        """, (customer_id,))

        return cursor.fetchall()

    finally:
        conn.close()
