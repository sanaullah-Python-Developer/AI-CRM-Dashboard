from st_keyup import st_keyup
import streamlit as st
import pandas as pd

from database import connect_db, valid_employee
from auth import require_role


# ==========================================
# CONSTANTS
# ==========================================

LEAD_STATUSES = [
    "New",
    "Contacted",
    "Qualified",
    "Converted",
    "Lost"
]

EMPLOYEE_STATUSES = [
    "New",
    "Contacted",
    "Qualified",
    "Lost"
]

LEAD_SOURCES = [
    "Website",
    "Facebook",
    "Instagram",
    "Referral",
    "Other"
]


# ==========================================
# USER HELPERS
# ==========================================

def get_user_role():
    return st.session_state.get("role")


def get_employee_id():
    employee_id = st.session_state.get("employee_id")

    if employee_id is None:
        raise PermissionError(
            "Employee account is not linked to an employee record."
        )

    try:
        employee_id = int(employee_id)
    except (TypeError, ValueError):
        raise PermissionError("Invalid employee account.")

    if employee_id <= 0:
        raise PermissionError("Invalid employee account.")

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if not valid_employee(cursor, employee_id):
            raise PermissionError(
                "Your employee account is inactive or invalid."
            )

        return employee_id

    finally:
        conn.close()


# ==========================================
# SAFE DATABASE MIGRATION
# ==========================================

def ensure_lead_columns():

    conn = connect_db()

    try:
        cursor = conn.cursor()

        cursor.execute("PRAGMA table_info(leads)")
        existing_columns = {
            row[1] for row in cursor.fetchall()
        }

        if not existing_columns:
            raise RuntimeError(
                "Leads table does not exist. Initialize the database first."
            )

        migrations = {
            "employee_id": "INTEGER",
            "forwarded_to_admin": "INTEGER NOT NULL DEFAULT 0",
            "forwarded_at": "TEXT",
            "created_by_role": "TEXT"
        }

        for column, definition in migrations.items():

            if column not in existing_columns:
                cursor.execute(
                    f"ALTER TABLE leads ADD COLUMN {column} {definition}"
                )

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_leads_employee_id
            ON leads(employee_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_leads_status
            ON leads(status)
        """)

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# ADD LEAD
# ==========================================

def add_lead(name, email, source):

    require_role(["Admin", "Employee"])
    ensure_lead_columns()

    name = str(name or "").strip()
    email = str(email or "").strip()
    source = str(source or "").strip()

    if not name:
        raise ValueError("Lead name is required.")

    if len(name) > 150:
        raise ValueError("Lead name is too long.")

    if len(email) > 254:
        raise ValueError("Email address is too long.")

    if source not in LEAD_SOURCES:
        raise ValueError("Invalid lead source.")

    role = get_user_role()

    employee_id = (
        get_employee_id()
        if role == "Employee"
        else None
    )

    conn = connect_db()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO leads (
                name,
                email,
                source,
                status,
                employee_id,
                forwarded_to_admin,
                created_by_role
            )
            VALUES (?, ?, ?, 'New', ?, 0, ?)
        """, (
            name,
            email,
            source,
            employee_id,
            role
        ))

        conn.commit()
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# GET LEADS
# ==========================================

def get_leads():

    require_role(["Admin", "Employee"])
    ensure_lead_columns()

    role = get_user_role()

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if role == "Admin":

            cursor.execute("""
                SELECT
                    id,
                    name,
                    email,
                    source,
                    status,
                    employee_id,
                    COALESCE(forwarded_to_admin, 0),
                    forwarded_at,
                    created_by_role
                FROM leads
                ORDER BY
                    LOWER(TRIM(COALESCE(name, ''))) ASC,
                    id ASC
            """)

        else:

            employee_id = get_employee_id()

            cursor.execute("""
                SELECT
                    id,
                    name,
                    email,
                    source,
                    status,
                    employee_id,
                    COALESCE(forwarded_to_admin, 0),
                    forwarded_at,
                    created_by_role
                FROM leads
                WHERE employee_id = ?
                ORDER BY
                    LOWER(TRIM(COALESCE(name, ''))) ASC,
                    id ASC
            """, (employee_id,))

        return cursor.fetchall()

    finally:
        conn.close()


# ==========================================
# UPDATE LEAD STATUS
# ==========================================

def update_lead_status(
    lead_id,
    status,
    phone="",
    company=""
):

    require_role(["Admin", "Employee"])
    ensure_lead_columns()

    role = get_user_role()

    if status not in LEAD_STATUSES:
        raise ValueError("Invalid lead status.")

    if role == "Employee" and status not in EMPLOYEE_STATUSES:
        raise PermissionError(
            "Employees cannot convert leads. Only Admin can convert leads."
        )

    try:
        lead_id = int(lead_id)
    except (TypeError, ValueError):
        raise ValueError("Invalid lead ID.")

    if lead_id <= 0:
        raise ValueError("Invalid lead ID.")

    phone = str(phone or "").strip()
    company = str(company or "").strip()

    conn = connect_db()

    try:
        cursor = conn.cursor()

        if role == "Employee":

            employee_id = get_employee_id()

            cursor.execute("""
                SELECT
                    name,
                    email,
                    status,
                    COALESCE(forwarded_to_admin, 0),
                    employee_id
                FROM leads
                WHERE id = ?
                AND employee_id = ?
            """, (lead_id, employee_id))

        else:

            cursor.execute("""
                SELECT
                    name,
                    email,
                    status,
                    COALESCE(forwarded_to_admin, 0),
                    employee_id
                FROM leads
                WHERE id = ?
            """, (lead_id,))

        lead = cursor.fetchone()

        if not lead:
            raise ValueError("Lead not found or access denied.")

        name, email, current_status, forwarded, owner_id = lead

        name = str(name or "").strip()
        email = str(email or "").strip()

        if not name:
            raise ValueError("Lead name is missing.")

        if role == "Employee" and forwarded:
            raise PermissionError(
                "This lead has already been forwarded to Admin."
            )

        # ==================================
        # ADMIN-ONLY CONVERSION
        # ==================================

        if status == "Converted":

            if role != "Admin":
                raise PermissionError(
                    "Only Admin can convert a lead."
                )

            if current_status != "Qualified":
                raise ValueError(
                    "Only Qualified leads can be converted."
                )

            if owner_id is not None and not forwarded:
                raise ValueError(
                    "Employee must forward this lead to Admin before conversion."
                )

            # Check existing customer.
            if email:

                cursor.execute("""
                    SELECT id
                    FROM customers
                    WHERE LOWER(TRIM(COALESCE(email, ''))) =
                          LOWER(TRIM(?))
                    LIMIT 1
                """, (email,))

            else:

                cursor.execute("""
                    SELECT id
                    FROM customers
                    WHERE LOWER(TRIM(COALESCE(name, ''))) =
                          LOWER(TRIM(?))
                    AND (
                        email IS NULL
                        OR TRIM(email) = ''
                    )
                    LIMIT 1
                """, (name,))

            existing_customer = cursor.fetchone()

            if not existing_customer:

                cursor.execute("""
                    INSERT INTO customers (
                        name,
                        email,
                        phone,
                        company
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    name,
                    email,
                    phone,
                    company
                ))

        # ==================================
        # UPDATE STATUS
        # ==================================

        if role == "Employee":

            cursor.execute("""
                UPDATE leads
                SET status = ?
                WHERE id = ?
                AND employee_id = ?
                AND COALESCE(forwarded_to_admin, 0) = 0
            """, (
                status,
                lead_id,
                employee_id
            ))

        else:

            cursor.execute("""
                UPDATE leads
                SET status = ?
                WHERE id = ?
            """, (
                status,
                lead_id
            ))

        if cursor.rowcount == 0:
            raise ValueError(
                "Lead status could not be updated."
            )

        conn.commit()
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# FORWARD QUALIFIED LEAD TO ADMIN
# ==========================================

def forward_lead_to_admin(lead_id):

    require_role(["Employee"])
    ensure_lead_columns()

    employee_id = get_employee_id()

    try:
        lead_id = int(lead_id)
    except (TypeError, ValueError):
        raise ValueError("Invalid lead ID.")

    if lead_id <= 0:
        raise ValueError("Invalid lead ID.")

    conn = connect_db()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                status,
                COALESCE(forwarded_to_admin, 0)
            FROM leads
            WHERE id = ?
            AND employee_id = ?
        """, (
            lead_id,
            employee_id
        ))

        lead = cursor.fetchone()

        if not lead:
            raise ValueError("Lead not found or access denied.")

        status, forwarded = lead

        if status != "Qualified":
            raise ValueError(
                "Only Qualified leads can be forwarded."
            )

        if forwarded:
            raise ValueError(
                "This lead has already been forwarded."
            )

        cursor.execute("""
            UPDATE leads
            SET
                forwarded_to_admin = 1,
                forwarded_at = CURRENT_TIMESTAMP
            WHERE id = ?
            AND employee_id = ?
            AND status = 'Qualified'
            AND COALESCE(forwarded_to_admin, 0) = 0
        """, (
            lead_id,
            employee_id
        ))

        if cursor.rowcount == 0:
            raise ValueError("Lead could not be forwarded.")

        conn.commit()
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# DELETE LEAD - ADMIN ONLY
# ==========================================

def delete_lead(lead_id):

    require_role(["Admin"])
    ensure_lead_columns()

    try:
        lead_id = int(lead_id)
    except (TypeError, ValueError):
        raise ValueError("Invalid lead ID.")

    if lead_id <= 0:
        raise ValueError("Invalid lead ID.")

    conn = connect_db()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM leads
            WHERE id = ?
        """, (lead_id,))

        deleted = cursor.rowcount

        conn.commit()
        return deleted > 0

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# LEAD MANAGEMENT
# ==========================================

def lead_management():

    require_role(["Admin", "Employee"])
    ensure_lead_columns()

    user_role = get_user_role()
    is_admin = user_role == "Admin"

    st.title("Lead Management")

    st.caption(
        "Manage potential customers, track lead progress and review qualified leads."
    )

    st.divider()

    # ======================================
    # FETCH LEADS
    # ======================================

    leads = get_leads()

    columns = [
        "ID",
        "Name",
        "Email",
        "Source",
        "Status",
        "Employee ID",
        "Forwarded",
        "Forwarded At",
        "Created By"
    ]

    df = pd.DataFrame(leads, columns=columns)

    sorted_leads = sorted(
        leads,
        key=lambda lead: (
            str(lead[1] or "").strip().casefold(),
            lead[0]
        )
    )

    # ======================================
    # STATISTICS
    # ======================================

    total_leads = len(df)

    new_leads = (
        (df["Status"] == "New").sum()
        if not df.empty else 0
    )

    qualified_leads = (
        (df["Status"] == "Qualified").sum()
        if not df.empty else 0
    )

    converted_leads = (
        (df["Status"] == "Converted").sum()
        if not df.empty else 0
    )

    forwarded_leads = (
        (df["Forwarded"] == 1).sum()
        if not df.empty else 0
    )

    st.subheader("Lead Overview")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Leads", total_leads)
    col2.metric("New Leads", new_leads)
    col3.metric("Qualified Leads", qualified_leads)
    col4.metric("Converted Leads", converted_leads)

    if is_admin:
        st.caption(
            f"Leads awaiting Admin review: {forwarded_leads}"
        )

    st.divider()

    # ======================================
    # TABS
    # ======================================

    if is_admin:

        tab1, tab2, tab3, tab4 = st.tabs([
            "Add Lead",
            "Lead Directory",
            "Update / Convert",
            "Delete Lead"
        ])

    else:

        tab1, tab2, tab3, tab4 = st.tabs([
            "Add Lead",
            "My Leads",
            "Update Status",
            "Forward to Admin"
        ])

    # ======================================
    # ADD LEAD
    # ======================================

    with tab1:

        st.subheader("Add New Lead")

        with st.form("lead_form", clear_on_submit=True):

            col1, col2 = st.columns(2)

            with col1:
                name = st.text_input(
                    "Lead Name",
                    placeholder="Enter lead name"
                )

                email = st.text_input(
                    "Email Address",
                    placeholder="example@email.com"
                )

            with col2:
                source = st.selectbox(
                    "Lead Source",
                    LEAD_SOURCES
                )

            submitted = st.form_submit_button(
                "Add Lead",
                type="primary",
                use_container_width=True
            )

            if submitted:

                try:
                    add_lead(name, email, source)

                    st.success("Lead added successfully.")
                    st.rerun()

                except Exception as e:
                    st.error(f"Error adding lead: {e}")

    # ======================================
    # LEAD DIRECTORY
    # ======================================

    with tab2:

        st.subheader(
            "Lead Directory" if is_admin else "My Leads"
        )

        if not df.empty:

            col1, col2 = st.columns(2)

            with col1:
                search = st_keyup(
                    "Search by name or email",
                    key="lead_search",
                    debounce=250,
                    placeholder="Start typing lead name or email..."
                )

            with col2:
                selected_status = st.selectbox(
                    "Filter by Status",
                    ["All Status"] + LEAD_STATUSES,
                    key="lead_status_filter"
                )

            source_values = (
                df["Source"]
                .fillna("")
                .astype(str)
                .str.strip()
            )

            unique_sources = sorted(
                [
                    value
                    for value in source_values.unique()
                    if value
                ],
                key=str.casefold
            )

            selected_source = st.selectbox(
                "Filter by Source",
                ["All Sources"] + unique_sources,
                key="lead_source_filter"
            )

            filtered_df = df.copy()

            if search.strip():

                search_value = search.strip().casefold()

                filtered_df = filtered_df[
                    filtered_df.apply(
                        lambda row:
                            search_value in str(
                                row["Name"] or ""
                            ).casefold()
                            or search_value in str(
                                row["Email"] or ""
                            ).casefold(),
                        axis=1
                    )
                ]

            if selected_status != "All Status":

                filtered_df = filtered_df[
                    filtered_df["Status"] == selected_status
                ]

            if selected_source != "All Sources":

                filtered_df = filtered_df[
                    filtered_df["Source"].fillna("").astype(str).str.strip()
                    == selected_source
                ]

            filtered_df = filtered_df.sort_values(
                by="Name",
                key=lambda column:
                    column.fillna("").astype(str).str.strip().str.casefold()
            )

            display_df = filtered_df.copy()

            display_df.insert(
                0,
                "S.No",
                range(1, len(display_df) + 1)
            )

            display_df = display_df.drop(
                columns=["ID", "Employee ID", "Created By"]
            )

            display_df = display_df.rename(
                columns={
                    "Forwarded": "Forwarded to Admin"
                }
            )

            display_df["Forwarded to Admin"] = (
                display_df["Forwarded to Admin"]
                .map({1: "Yes", 0: "No"})
            )

            st.caption(
                f"Showing {len(display_df)} of {total_leads} leads"
            )

            st.dataframe(
                display_df,
                use_container_width=True,
                hide_index=True,
                height=400
            )

        else:
            st.info("No leads available. Add your first lead.")

    # ======================================
    # UPDATE / CONVERT
    # ======================================

    with tab3:

        st.subheader(
            "Update / Convert Lead"
            if is_admin
            else "Update My Lead Status"
        )

        editable_leads = [
            lead for lead in sorted_leads
            if is_admin or not lead[6]
        ]

        if editable_leads:

            lead_ids = [
                lead[0] for lead in editable_leads
            ]

            selected_id = st.selectbox(
                "Select Lead",
                lead_ids,
                format_func=lambda lead_id: next(
                    f"{lead[1] or ''} (ID: {lead[0]})"
                    for lead in editable_leads
                    if lead[0] == lead_id
                ),
                key="update_lead"
            )

            current_lead = next(
                lead for lead in editable_leads
                if lead[0] == selected_id
            )

            current_status = current_lead[4]

            st.write(
                f"Current Status: **{current_status}**"
            )

            if current_lead[6] and is_admin:
                st.info(
                    "This lead was forwarded by an employee and is awaiting Admin review."
                )

            available_statuses = (
                LEAD_STATUSES if is_admin
                else EMPLOYEE_STATUSES
            )

            status_index = (
                available_statuses.index(current_status)
                if current_status in available_statuses
                else 0
            )

            with st.form("update_lead_form", clear_on_submit=True):

                status = st.selectbox(
                    "New Status",
                    available_statuses,
                    index=status_index
                )

                phone = ""
                company = ""

                if status == "Converted" and is_admin:

                    st.info(
                        "A customer record will be created if one does not already exist."
                    )

                    col1, col2 = st.columns(2)

                    with col1:
                        phone = st.text_input(
                            "Customer Phone Number (Optional)"
                        )

                    with col2:
                        company = st.text_input(
                            "Company Name (Optional)"
                        )

                update_btn = st.form_submit_button(
                    "Update Status / Convert Lead",
                    type="primary",
                    use_container_width=True
                )

                if update_btn:

                    try:
                        update_lead_status(
                            selected_id,
                            status,
                            phone,
                            company
                        )

                        if status == "Converted":
                            st.success(
                                "Lead converted successfully. Customer record created or already exists."
                            )
                        else:
                            st.success(
                                "Lead status updated successfully."
                            )

                        st.rerun()

                    except Exception as e:
                        st.error(f"Error updating lead: {e}")

        else:

            st.info(
                "No editable leads available."
                if is_admin
                else "All your forwarded leads are awaiting Admin review."
            )

    # ======================================
    # EMPLOYEE: FORWARD TO ADMIN
    # ======================================

    if not is_admin:

        with tab4:

            st.subheader("Forward Qualified Lead")

            st.caption(
                "Qualified leads can be forwarded to Admin for customer conversion review."
            )

            qualified_leads_list = [
                lead for lead in sorted_leads
                if lead[4] == "Qualified" and not lead[6]
            ]

            if qualified_leads_list:

                forward_ids = [
                    lead[0] for lead in qualified_leads_list
                ]

                selected_forward_id = st.selectbox(
                    "Select Qualified Lead",
                    forward_ids,
                    format_func=lambda lead_id: next(
                        f"{lead[1] or ''} (ID: {lead[0]})"
                        for lead in qualified_leads_list
                        if lead[0] == lead_id
                    ),
                    key="forward_lead_select"
                )

                if st.button(
                    "Forward Lead to Admin",
                    type="primary",
                    use_container_width=True
                ):

                    try:
                        forward_lead_to_admin(selected_forward_id)

                        st.success(
                            "Lead forwarded to Admin successfully."
                        )

                        st.rerun()

                    except Exception as e:
                        st.error(f"Error forwarding lead: {e}")

            else:
                st.info(
                    "No Qualified leads available for forwarding."
                )

            already_forwarded = [
                lead for lead in sorted_leads
                if lead[6]
            ]

            if already_forwarded:

                st.divider()
                st.subheader("Forwarded Leads")

                forwarded_df = pd.DataFrame(
                    [
                        [
                            lead[0],
                            lead[1],
                            lead[2],
                            lead[4],
                            lead[7]
                        ]
                        for lead in already_forwarded
                    ],
                    columns=[
                        "ID",
                        "Name",
                        "Email",
                        "Status",
                        "Forwarded At"
                    ]
                )

                st.dataframe(
                    forwarded_df,
                    use_container_width=True,
                    hide_index=True
                )

    # ======================================
    # ADMIN: DELETE LEAD
    # ======================================

    if is_admin:

        with tab4:

            st.subheader("Delete Lead")

            st.warning(
                "Deleting a lead is a permanent action."
            )

            if sorted_leads:

                lead_ids = [
                    lead[0] for lead in sorted_leads
                ]

                delete_id = st.selectbox(
                    "Select Lead to Delete",
                    lead_ids,
                    format_func=lambda lead_id: next(
                        f"{lead[1] or ''} (ID: {lead[0]})"
                        for lead in sorted_leads
                        if lead[0] == lead_id
                    ),
                    key="delete_lead"
                )

                confirm_delete = st.checkbox(
                    "I confirm that I want to delete this lead.",
                    key="confirm_lead_delete"
                )

                if st.button(
                    "Delete Lead",
                    type="primary",
                    disabled=not confirm_delete,
                    use_container_width=True
                ):

                    try:

                        if delete_lead(delete_id):
                            st.success("Lead deleted successfully.")
                            st.rerun()

                        else:
                            st.warning("Lead not found.")

                    except Exception as e:
                        st.error(f"Error deleting lead: {e}")

            else:
                st.info("No leads available to delete.")

    # ======================================
    # ACCESS INFORMATION
    # ======================================

    st.divider()

    if is_admin:

        st.info(
            "Admin Access: View all leads, review forwarded leads, update statuses, convert Qualified leads into customers and delete leads."
        )

    else:

        st.info(
            "Employee Access: Manage only your own leads. Qualified leads must be forwarded to Admin. Only Admin can convert leads into customers."
        )
