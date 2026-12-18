
import streamlit as st
import pandas as pd
import sqlite3

from database import (
    add_customer,
    get_customers,
    connect_db
)

from auth import require_role


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def sort_by_name(data):

    if data.empty:
        return data.copy()

    return (
        data.sort_values(
            by="Name",
            key=lambda column: (
                column.fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
            ),
            ascending=True
        )
        .reset_index(drop=True)
    )


def sort_customer_records(customers):

    return sorted(
        customers,
        key=lambda customer: (
            str(customer[1] or "").strip().casefold(),
            customer[0]
        )
    )


def validate_customer_data(name, email, phone, company):

    name = str(name or "").strip()
    email = str(email or "").strip()
    phone = str(phone or "").strip()
    company = str(company or "").strip()

    if not name:
        raise ValueError("Customer name is required.")

    if len(name) > 150:
        raise ValueError("Customer name is too long.")

    if len(email) > 254:
        raise ValueError("Email address is too long.")

    if len(phone) > 50:
        raise ValueError("Phone number is too long.")

    if len(company) > 150:
        raise ValueError("Company name is too long.")

    return name, email, phone, company


# ==========================================
# UPDATE CUSTOMER - ADMIN ONLY
# ==========================================

def update_customer_record(
    customer_id,
    name,
    email,
    phone,
    company
):

    require_role(["Admin"])

    try:
        customer_id = int(customer_id)
    except (TypeError, ValueError):
        raise ValueError("Invalid customer ID.")

    if customer_id <= 0:
        raise ValueError("Invalid customer ID.")

    name, email, phone, company = validate_customer_data(
        name,
        email,
        phone,
        company
    )

    conn = connect_db()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE customers
            SET
                name = ?,
                email = ?,
                phone = ?,
                company = ?
            WHERE id = ?
        """, (
            name,
            email,
            phone,
            company,
            customer_id
        ))

        if cursor.rowcount == 0:
            raise ValueError("Customer record was not found.")

        conn.commit()
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# DELETE CUSTOMER - ADMIN ONLY
# ==========================================

def delete_customer_record(customer_id):

    require_role(["Admin"])

    try:
        customer_id = int(customer_id)
    except (TypeError, ValueError):
        raise ValueError("Invalid customer ID.")

    if customer_id <= 0:
        raise ValueError("Invalid customer ID.")

    conn = connect_db()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM customers
            WHERE id = ?
        """, (customer_id,))

        deleted = cursor.rowcount

        conn.commit()
        return deleted > 0

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==========================================
# CUSTOMER MANAGEMENT
# ==========================================

def customer_management():

    require_role(["Admin", "Employee"])

    user_role = st.session_state.get("role")
    is_admin = user_role == "Admin"

    st.title("Customer Management")

    st.caption(
        "Manage customer records, contact information and company details."
    )

    st.divider()

    # ======================================
    # FETCH CUSTOMERS
    # ======================================

    try:
        customers = get_customers()

    except Exception as e:
        st.error(f"Unable to load customers: {e}")
        return

    columns = [
        "ID",
        "Name",
        "Email",
        "Phone",
        "Company"
    ]

    df = pd.DataFrame(
        customers if customers else [],
        columns=columns
    )

    # ======================================
    # CUSTOMER STATISTICS
    # ======================================

    total_customers = len(df)

    total_companies = (
        df["Company"]
        .fillna("")
        .astype(str)
        .str.strip()
        .replace("", pd.NA)
        .dropna()
        .nunique()
    )

    customers_with_email = (
        df["Email"]
        .fillna("")
        .astype(str)
        .str.strip()
        .ne("")
        .sum()
    )

    customers_with_phone = (
        df["Phone"]
        .fillna("")
        .astype(str)
        .str.strip()
        .ne("")
        .sum()
    )

    st.subheader("Customer Overview")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Total Customers", total_customers)

    with col2:
        st.metric("Total Companies", total_companies)

    with col3:
        st.metric("Email Records", customers_with_email)

    with col4:
        st.metric("Phone Records", customers_with_phone)

    st.divider()

    # ======================================
    # TABS
    # ======================================

    if is_admin:

        tab1, tab2, tab3, tab4 = st.tabs([
            "Add Customer",
            "View Customers",
            "Update Customer",
            "Delete Customer"
        ])

    else:

        tab1, tab2 = st.tabs([
            "Add Customer",
            "View Customers"
        ])

    # ======================================
    # ADD CUSTOMER
    # ======================================

    with tab1:

        st.subheader("Add New Customer")

        with st.form(
            "customer_form",
            clear_on_submit=True
        ):

            col1, col2 = st.columns(2)

            with col1:

                name = st.text_input(
                    "Customer Name",
                    placeholder="Enter customer name"
                )

                email = st.text_input(
                    "Email Address",
                    placeholder="example@email.com"
                )

            with col2:

                phone = st.text_input(
                    "Phone Number",
                    placeholder="Enter phone number"
                )

                company = st.text_input(
                    "Company Name",
                    placeholder="Enter company name"
                )

            submitted = st.form_submit_button(
                "Add Customer",
                type="primary",
                use_container_width=True
            )

            if submitted:

                try:

                    name, email, phone, company = validate_customer_data(
                        name,
                        email,
                        phone,
                        company
                    )

                    result = add_customer(
                        name,
                        email,
                        phone,
                        company
                    )

                    if result is False or result is None:

                        st.error(
                            "Customer could not be added. Please check the details."
                        )

                    else:

                        st.success(
                            "Customer added successfully."
                        )

                        st.rerun()

                except Exception as e:

                    st.error(f"Unable to add customer: {e}")

    # ======================================
    # VIEW CUSTOMERS
    # ======================================

    with tab2:

        st.subheader("Customer Directory")

        if not df.empty:

            col1, col2 = st.columns([2, 1])

            with col1:

                search = st.text_input(
                    "Search Customers",
                    placeholder="Type name, email, phone or company...",
                    key="customer_search",
                    on_change=None
                )

            with col2:

                company_values = (
                    df["Company"]
                    .fillna("")
                    .astype(str)
                    .str.strip()
                )

                companies = sorted(
                    [
                        value
                        for value in company_values.unique().tolist()
                        if value
                    ],
                    key=str.casefold
                )

                companies = ["All Companies"] + companies

                selected_company = st.selectbox(
                    "Filter by Company",
                    companies,
                    key="customer_company_filter"
                )

            filtered_df = df.copy()

            search_value = str(search or "").strip().casefold()

            if search_value:

                search_mask = filtered_df.apply(
                    lambda row: any(
                        search_value in str(value or "").casefold()
                        for value in row
                    ),
                    axis=1
                )

                filtered_df = filtered_df[search_mask]

            if selected_company != "All Companies":

                filtered_df = filtered_df[
                    filtered_df["Company"]
                    .fillna("")
                    .astype(str)
                    .str.strip()
                    == selected_company
                ]

            filtered_df = sort_by_name(filtered_df)

            display_df = filtered_df.copy()

            display_df.insert(
                0,
                "S.No",
                range(1, len(display_df) + 1)
            )

            display_df.drop(
                columns=["ID"],
                inplace=True
            )

            st.caption(
                f"Showing {len(display_df)} of {total_customers} customers | Sorted A to Z"
            )

            st.dataframe(
                display_df,
                use_container_width=True,
                hide_index=True,
                height=400
            )

        else:

            st.info(
                "No customer records available. Add your first customer."
            )

    # ======================================
    # ADMIN UPDATE AND DELETE
    # ======================================

    if is_admin:

        sorted_customers = sort_customer_records(customers)

        # ==================================
        # UPDATE CUSTOMER
        # ==================================

        with tab3:

            st.subheader("Update Customer")

            if sorted_customers:

                customer_ids = [
                    customer[0]
                    for customer in sorted_customers
                ]

                selected_id = st.selectbox(
                    "Select Customer",
                    customer_ids,
                    format_func=lambda x: (
                        f"{next(c[1] or '' for c in sorted_customers if c[0] == x)} "
                        f"(ID: {x})"
                    ),
                    key="update_customer_id"
                )

                selected_customer = next(
                    customer
                    for customer in sorted_customers
                    if customer[0] == selected_id
                )

                # Unique form version after successful update.
                update_version_key = "customer_update_form_version"

                if update_version_key not in st.session_state:
                    st.session_state[update_version_key] = 0

                form_version = st.session_state[update_version_key]

                with st.form(
                    f"update_customer_form_{selected_id}_{form_version}",
                    clear_on_submit=True
                ):

                    col1, col2 = st.columns(2)

                    with col1:

                        updated_name = st.text_input(
                            "Customer Name",
                            value=selected_customer[1] or "",
                            key=f"update_customer_name_{selected_id}_{form_version}"
                        )

                        updated_email = st.text_input(
                            "Email Address",
                            value=selected_customer[2] or "",
                            key=f"update_customer_email_{selected_id}_{form_version}"
                        )

                    with col2:

                        updated_phone = st.text_input(
                            "Phone Number",
                            value=selected_customer[3] or "",
                            key=f"update_customer_phone_{selected_id}_{form_version}"
                        )

                        updated_company = st.text_input(
                            "Company Name",
                            value=selected_customer[4] or "",
                            key=f"update_customer_company_{selected_id}_{form_version}"
                        )

                    update_btn = st.form_submit_button(
                        "Save Changes",
                        type="primary",
                        use_container_width=True
                    )

                    if update_btn:

                        try:

                            update_customer_record(
                                selected_id,
                                updated_name,
                                updated_email,
                                updated_phone,
                                updated_company
                            )

                            st.session_state[update_version_key] += 1

                            st.success(
                                "Customer updated successfully."
                            )

                            st.rerun()

                        except sqlite3.IntegrityError:

                            st.error(
                                "Customer information conflicts with an existing database record."
                            )

                        except Exception as e:

                            st.error(
                                f"Unable to update customer: {e}"
                            )

            else:

                st.info("No customers available to update.")

        # ==================================
        # DELETE CUSTOMER
        # ==================================

        with tab4:

            st.subheader("Delete Customer")

            st.warning(
                "Deleting a customer is a permanent action. "
                "Related records may prevent deletion."
            )

            if sorted_customers:

                customer_ids = [
                    customer[0]
                    for customer in sorted_customers
                ]

                delete_id = st.selectbox(
                    "Select Customer to Delete",
                    customer_ids,
                    format_func=lambda x: (
                        f"{next(c[1] or '' for c in sorted_customers if c[0] == x)} "
                        f"(ID: {x})"
                    ),
                    key="delete_customer_id"
                )

                confirm_delete = st.checkbox(
                    "I confirm that I want to delete this customer.",
                    key="confirm_customer_delete"
                )

                if st.button(
                    "Delete Customer",
                    type="primary",
                    disabled=not confirm_delete,
                    use_container_width=True
                ):

                    try:

                        deleted = delete_customer_record(delete_id)

                        if deleted:

                            st.success(
                                "Customer deleted successfully."
                            )

                            st.rerun()

                        else:

                            st.warning(
                                "Customer record was not found."
                            )

                    except sqlite3.IntegrityError:

                        st.error(
                            "This customer has related orders or records. "
                            "Resolve those records before removing the customer."
                        )

                    except Exception as e:

                        st.error(
                            f"Unable to delete customer: {e}"
                        )

            else:

                st.info("No customers available to delete.")

    # ======================================
    # ACCESS INFORMATION
    # ======================================

    st.divider()

    if is_admin:

        st.info(
            "Admin Access: You can add, view, search, update and delete customer records."
        )

    else:

        st.info(
            "Employee Access: You can add, view and search customers. "
            "Only Admin users can update or delete customer records."
        )
