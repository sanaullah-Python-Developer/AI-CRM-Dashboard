
import streamlit as st
import pandas as pd

from auth import require_role

from database import (
    add_employee,
    get_employees,
    update_employee,
    delete_employee,
    get_customers,
    assign_employee_to_customer,
    get_customer_assignments,
    get_employee_sales_performance
)


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def sort_by_name(data, name_index=1):

    if not data:
        return []

    return sorted(
        data,
        key=lambda row: str(row[name_index] or "").casefold()
    )


def add_serial_number(dataframe):

    dataframe = dataframe.copy()

    if "S.No" in dataframe.columns:
        dataframe = dataframe.drop(columns=["S.No"])

    dataframe.insert(
        0,
        "S.No",
        range(1, len(dataframe) + 1)
    )

    return dataframe


def sort_dataframe_by_name(dataframe, column):

    if dataframe.empty or column not in dataframe.columns:
        return dataframe

    return dataframe.sort_values(
        by=column,
        key=lambda col: col.fillna("").astype(str).str.casefold(),
        kind="stable"
    ).reset_index(drop=True)


def get_employee_dataframe(employees):

    columns = [
        "ID",
        "Name",
        "Email",
        "Phone",
        "Role",
        "Department",
        "Status",
        "Hire Date"
    ]

    if not employees:
        return pd.DataFrame(columns=columns)

    return pd.DataFrame(
        employees,
        columns=columns
    )


# ==========================================
# EMPLOYEE MANAGEMENT
# ==========================================

def employee_management():

    require_role(["Admin"])

    st.title("👥 Employee & Sales Team Management")

    st.caption(
        "Manage employee records, customer assignments "
        "and sales performance."
    )

    menu = [
        "Add Employee",
        "View Employees",
        "Search Employees",
        "Update Employee",
        "Delete Employee",
        "Assign Customers",
        "Sales Performance"
    ]

    choice = st.selectbox(
        "Employee Management",
        menu,
        key="employee_management_menu"
    )

    try:
        employees = get_employees() or []

    except Exception as e:

        st.error(f"Unable to load employees: {e}")
        return

    employee_df = get_employee_dataframe(employees)

    # ==========================================
    # EMPLOYEE OVERVIEW
    # ==========================================

    total_employees = len(employee_df)

    if not employee_df.empty:

        active_employees = int(
            (
                employee_df["Status"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.lower() == "active"
            ).sum()
        )

        inactive_employees = int(
            (
                employee_df["Status"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.lower() == "inactive"
            ).sum()
        )

        department_count = employee_df[
            "Department"
        ].dropna().nunique()

    else:

        active_employees = 0
        inactive_employees = 0
        department_count = 0

    st.subheader("Employee Overview")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total Employees",
        f"{total_employees:,}"
    )

    col2.metric(
        "Active Employees",
        f"{active_employees:,}"
    )

    col3.metric(
        "Inactive Employees",
        f"{inactive_employees:,}"
    )

    col4.metric(
        "Departments",
        f"{department_count:,}"
    )

    st.divider()

    # ==========================================
    # ADD EMPLOYEE
    # ==========================================

    if choice == "Add Employee":

        st.subheader("Add New Employee")

        st.caption(
            "Enter employee information to create a new record."
        )

        with st.form(
            "add_employee_form",
            clear_on_submit=True
        ):

            col1, col2 = st.columns(2)

            with col1:

                name = st.text_input(
                    "Employee Name",
                    placeholder="Enter full name"
                )

                email = st.text_input(
                    "Email Address",
                    placeholder="Enter email address"
                )

                phone = st.text_input(
                    "Phone Number",
                    placeholder="Enter phone number"
                )

            with col2:

                role = st.selectbox(
                    "Role",
                    [
                        "Admin",
                        "Manager",
                        "Sales Representative"
                    ]
                )

                department = st.selectbox(
                    "Department",
                    [
                        "Sales",
                        "Marketing",
                        "HR",
                        "IT",
                        "Operations"
                    ]
                )

            submit = st.form_submit_button(
                "Add Employee",
                type="primary",
                use_container_width=True
            )

            if submit:

                if not name.strip() or not email.strip():

                    st.error(
                        "Employee name and email are required."
                    )

                else:

                    try:

                        result = add_employee(
                            name.strip(),
                            email.strip(),
                            phone.strip(),
                            role,
                            department
                        )

                        if result is False:

                            st.error(
                                "Employee could not be added. "
                                "This email may already exist."
                            )

                        else:

                            st.success(
                                "Employee added successfully."
                            )

                            st.rerun()

                    except Exception as e:

                        st.error(
                            f"Unable to add employee: {e}"
                        )

    # ==========================================
    # VIEW EMPLOYEES
    # ==========================================

    elif choice == "View Employees":

        st.subheader("Employee Directory")

        if not employee_df.empty:

            col1, col2 = st.columns(2)

            with col1:

                status_filter = st.selectbox(
                    "Filter by Status",
                    [
                        "All",
                        "Active",
                        "Inactive"
                    ],
                    key="view_employee_status_filter"
                )

            with col2:

                department_options = sorted(
                    employee_df["Department"]
                    .dropna()
                    .unique()
                    .tolist(),
                    key=lambda value: str(value).casefold()
                )

                department_filter = st.selectbox(
                    "Filter by Department",
                    ["All"] + department_options,
                    key="view_employee_department_filter"
                )

            filtered_df = employee_df.copy()

            if status_filter != "All":

                filtered_df = filtered_df[
                    filtered_df["Status"]
                    .fillna("")
                    .astype(str)
                    .str.strip()
                    .str.lower()
                    == status_filter.lower()
                ]

            if department_filter != "All":

                filtered_df = filtered_df[
                    filtered_df["Department"]
                    == department_filter
                ]

            filtered_df = sort_dataframe_by_name(
                filtered_df,
                "Name"
            )

            display_df = add_serial_number(filtered_df)

            st.metric(
                "Displayed Employees",
                f"{len(display_df):,}"
            )

            st.dataframe(
                display_df,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "📥 Download Employee Directory",
                data=display_df.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name="employee_directory.csv",
                mime="text/csv",
                use_container_width=True
            )

        else:

            st.info(
                "No employees found. Add your first employee."
            )

    # ==========================================
    # SEARCH EMPLOYEES
    # ==========================================

    elif choice == "Search Employees":

        st.subheader("Search Employees")

        if not employee_df.empty:

            search = st.text_input(
                "Search Employee",
                placeholder=(
                    "Name, email, role, department or phone"
                ),
                key="employee_search_input"
            )

            if search.strip():

                mask = employee_df.astype(str).apply(
                    lambda col: col.str.contains(
                        search.strip(),
                        case=False,
                        na=False,
                        regex=False
                    )
                ).any(axis=1)

                results = employee_df[mask].copy()

                results = sort_dataframe_by_name(
                    results,
                    "Name"
                )

                display_results = add_serial_number(results)

                st.metric(
                    "Matching Employees",
                    f"{len(display_results):,}"
                )

                if not display_results.empty:

                    st.dataframe(
                        display_results,
                        use_container_width=True,
                        hide_index=True
                    )

                else:

                    st.warning(
                        "No matching employees found."
                    )

            else:

                st.info(
                    "Enter a search keyword to find employees."
                )

        else:

            st.info(
                "No employees available to search."
            )

    # ==========================================
    # UPDATE EMPLOYEE
    # ==========================================

    elif choice == "Update Employee":

        st.subheader("Update Employee")

        st.caption(
            "Select an employee and modify their information."
        )

        if employees:

            sorted_employees = sort_by_name(employees)

            employee_options = {
                f"{emp[1]} ({emp[2]}) - ID: {emp[0]}": emp
                for emp in sorted_employees
            }

            selected = st.selectbox(
                "Select Employee",
                list(employee_options.keys()),
                key="update_employee_select"
            )

            emp = employee_options[selected]

            with st.form(
                f"update_employee_form_{emp[0]}"
            ):

                col1, col2 = st.columns(2)

                with col1:

                    name = st.text_input(
                        "Employee Name",
                        value=emp[1] or "",
                        key=f"update_employee_name_{emp[0]}"
                    )

                    email = st.text_input(
                        "Email Address",
                        value=emp[2] or "",
                        key=f"update_employee_email_{emp[0]}"
                    )

                    phone = st.text_input(
                        "Phone Number",
                        value=emp[3] or "",
                        key=f"update_employee_phone_{emp[0]}"
                    )

                with col2:

                    roles = [
                        "Admin",
                        "Manager",
                        "Sales Representative"
                    ]

                    departments = [
                        "Sales",
                        "Marketing",
                        "HR",
                        "IT",
                        "Operations"
                    ]

                    statuses = [
                        "Active",
                        "Inactive"
                    ]

                    role = st.selectbox(
                        "Role",
                        roles,
                        index=(
                            roles.index(emp[4])
                            if emp[4] in roles else 0
                        ),
                        key=f"update_employee_role_{emp[0]}"
                    )

                    department = st.selectbox(
                        "Department",
                        departments,
                        index=(
                            departments.index(emp[5])
                            if emp[5] in departments else 0
                        ),
                        key=f"update_employee_department_{emp[0]}"
                    )

                    status = st.selectbox(
                        "Employment Status",
                        statuses,
                        index=(
                            statuses.index(emp[6])
                            if emp[6] in statuses else 0
                        ),
                        key=f"update_employee_status_{emp[0]}"
                    )

                submit = st.form_submit_button(
                    "Save Employee Changes",
                    type="primary",
                    use_container_width=True
                )

                if submit:

                    if not name.strip() or not email.strip():

                        st.error(
                            "Employee name and email are required."
                        )

                    else:

                        try:

                            result = update_employee(
                                emp[0],
                                name.strip(),
                                email.strip(),
                                phone.strip(),
                                role,
                                department,
                                status
                            )

                            if result is False:

                                st.error(
                                    "Employee update failed. "
                                    "Please check the email and "
                                    "employee information."
                                )

                            else:

                                st.success(
                                    "Employee updated successfully."
                                )

                                st.rerun()

                        except Exception as e:

                            st.error(
                                f"Unable to update employee: {e}"
                            )

        else:

            st.info(
                "No employees available to update."
            )

    # ==========================================
    # DELETE EMPLOYEE
    # ==========================================

    elif choice == "Delete Employee":

        st.subheader("Delete Employee")

        st.caption(
            "Review the selected employee before deleting the record."
        )

        if employees:

            sorted_employees = sort_by_name(employees)

            employee_options = {
                f"{emp[1]} - {emp[2]} (ID: {emp[0]})": emp
                for emp in sorted_employees
            }

            selected = st.selectbox(
                "Select Employee",
                list(employee_options.keys()),
                key="delete_employee_select"
            )

            emp = employee_options[selected]

            st.warning(
                f"Selected employee: {emp[1]} | ID: {emp[0]}"
            )

            confirm = st.checkbox(
                "I confirm that I want to delete this employee.",
                key=f"confirm_delete_employee_{emp[0]}"
            )

            if st.button(
                "Delete Employee",
                type="primary",
                disabled=not confirm,
                use_container_width=True,
                key=f"delete_employee_button_{emp[0]}"
            ):

                try:

                    result = delete_employee(emp[0])

                    if result:

                        st.success(
                            "Employee deleted successfully."
                        )

                        st.rerun()

                    else:

                        st.error(
                            "Employee cannot be deleted. "
                            "They may have existing orders, leads, "
                            "customer assignments or a linked user "
                            "account. Resolve related records first."
                        )

                except Exception as e:

                    st.error(
                        f"Unable to delete employee: {e}"
                    )

        else:

            st.info(
                "No employees available to delete."
            )

    # ==========================================
    # ASSIGN CUSTOMERS
    # ==========================================

    elif choice == "Assign Customers":

        st.subheader("Customer Assignment")

        st.caption(
            "Assign customers to active employees."
        )

        try:

            employees = get_employees() or []
            customers = get_customers() or []

        except Exception as e:

            st.error(
                f"Unable to load assignment records: {e}"
            )
            return

        active_employees = [
            emp for emp in employees
            if str(emp[6] or "").strip().lower() == "active"
        ]

        active_employees = sort_by_name(active_employees)
        customers = sort_by_name(customers)

        if not active_employees:

            st.info(
                "No active employees available."
            )

        elif not customers:

            st.info(
                "No customers available."
            )

        else:

            customer_options = {
                f"{customer[1]} ({customer[2]}) - ID: {customer[0]}": customer
                for customer in customers
            }

            employee_options = {
                f"{emp[1]} - {emp[4]} (ID: {emp[0]})": emp
                for emp in active_employees
            }

            with st.form(
                "assign_customer_form",
                clear_on_submit=True
            ):

                col1, col2 = st.columns(2)

                with col1:

                    selected_customer = st.selectbox(
                        "Select Customer",
                        list(customer_options.keys()),
                        key="assign_customer_select"
                    )

                with col2:

                    selected_employee = st.selectbox(
                        "Assign to Employee",
                        list(employee_options.keys()),
                        key="assign_employee_select"
                    )

                customer = customer_options[selected_customer]
                employee = employee_options[selected_employee]

                submit_assignment = st.form_submit_button(
                    "Assign Customer",
                    type="primary",
                    use_container_width=True
                )

                if submit_assignment:

                    try:

                        result = assign_employee_to_customer(
                            customer[0],
                            employee[0]
                        )

                        if result:

                            st.success(
                                "Customer assigned successfully."
                            )

                            st.rerun()

                        else:

                            st.error(
                                "Customer assignment failed. "
                                "Please check the existing assignment."
                            )

                    except Exception as e:

                        st.error(
                            f"Unable to assign customer: {e}"
                        )

        st.divider()

        st.subheader("Current Customer Assignments")

        try:

            assignments = get_customer_assignments() or []

        except Exception as e:

            st.error(
                f"Unable to load customer assignments: {e}"
            )
            assignments = []

        if assignments:

            assignment_df = pd.DataFrame(
                assignments,
                columns=[
                    "Assignment ID",
                    "Customer ID",
                    "Customer Name",
                    "Employee ID",
                    "Employee Name",
                    "Employee Role"
                ]
            )

            assignment_df = assignment_df.sort_values(
                by=["Customer Name", "Employee Name"],
                key=lambda col: (
                    col.fillna("").astype(str).str.casefold()
                ),
                kind="stable"
            ).reset_index(drop=True)

            display_assignments = add_serial_number(
                assignment_df
            )

            st.metric(
                "Total Assignments",
                f"{len(display_assignments):,}"
            )

            st.dataframe(
                display_assignments,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info(
                "No customer assignments found."
            )

    # ==========================================
    # SALES PERFORMANCE
    # ==========================================

    elif choice == "Sales Performance":

        st.subheader("Employee Sales Performance")

        st.caption(
            "Compare employee-wise orders and sales results."
        )

        try:

            performance = get_employee_sales_performance() or []

        except Exception as e:

            st.error(
                f"Unable to load sales performance: {e}"
            )
            return

        if performance:

            df = pd.DataFrame(
                performance,
                columns=[
                    "Employee ID",
                    "Employee Name",
                    "Role",
                    "Total Orders",
                    "Total Sales"
                ]
            )

            df["Total Orders"] = pd.to_numeric(
                df["Total Orders"],
                errors="coerce"
            ).fillna(0)

            df["Total Sales"] = pd.to_numeric(
                df["Total Sales"],
                errors="coerce"
            ).fillna(0)

            df = sort_dataframe_by_name(
                df,
                "Employee Name"
            )

            total_sales = df["Total Sales"].sum()
            total_orders = df["Total Orders"].sum()

            active_sales_employees = int(
                (df["Total Sales"] > 0).sum()
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Total Employee Orders",
                f"{int(total_orders):,}"
            )

            col2.metric(
                "Total Employee Sales",
                f"Rs. {total_sales:,.2f}"
            )

            col3.metric(
                "Employees with Sales",
                f"{active_sales_employees:,}"
            )

            st.divider()

            st.subheader("Performance Records")

            display_df = add_serial_number(df)

            st.dataframe(
                display_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Total Sales": st.column_config.NumberColumn(
                        "Total Sales",
                        format="Rs. %.2f"
                    )
                }
            )

            st.divider()

            chart_df = df[
                df["Total Sales"] > 0
            ].sort_values(
                "Total Sales",
                ascending=False
            )

            if not chart_df.empty:

                st.subheader(
                    "Employee Sales Comparison"
                )

                st.bar_chart(
                    chart_df.set_index(
                        "Employee Name"
                    )["Total Sales"],
                    y_label="Sales Amount (Rs.)"
                )

            else:

                st.info(
                    "No employee sales recorded yet."
                )

            st.download_button(
                "📥 Download Sales Performance CSV",
                data=display_df.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name="employee_sales_performance.csv",
                mime="text/csv",
                use_container_width=True
            )

        else:

            st.info(
                "No sales performance data available."
            )
