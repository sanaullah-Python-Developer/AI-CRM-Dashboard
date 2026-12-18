import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from auth import require_role

from database import (
    get_customers,
    get_products,
    get_employees,
    get_customer_assignments,
    create_order,
    get_orders,
    get_order_items,
    update_order_status,
    update_payment_status,
    record_order_payment,
    create_installment_plan,
    get_installment_plans,
    get_installment_plan_details,
    get_installments,
    record_installment_payment,
    get_payment_history,
    get_installment_balance,
    get_overdue_installments,
    get_sales_trend,
    get_payment_trend
)


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def sort_by_name(data, index):
    return sorted(
        data,
        key=lambda item: str(item[index] or "").strip().casefold()
    )


def prepare_employee_names(dataframe):
    result = dataframe.copy()

    if "Employee Name" in result.columns:
        result["Employee Name"] = (
            result["Employee Name"]
            .fillna("")
            .astype(str)
            .str.strip()
            .replace("", "Not Assigned")
        )

    return result


def get_chart_template():
    theme = st.get_option("theme.base")
    return "plotly_dark" if theme == "dark" else "plotly_white"


def format_amount(value):
    try:
        return f"Rs. {float(value or 0):,.2f}"
    except (ValueError, TypeError):
        return "Rs. 0.00"


def show_dataframe(dataframe, column_config=None):
    display_df = dataframe.copy()
    final_config = dict(column_config or {})

    amount_keywords = [
        "amount",
        "revenue",
        "subtotal",
        "unit price",
        "total sales",
        "remaining"
    ]

    for col in display_df.columns:
        column_name = str(col).strip().lower()

        if any(keyword in column_name for keyword in amount_keywords):
            display_df[col] = display_df[col].apply(format_amount)

            final_config[col] = st.column_config.TextColumn(
                str(col),
                width="large"
            )

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        column_config=final_config
    )


def get_plan_for_order(order_id):
    plans = get_installment_plans()

    for plan in plans:
        try:
            if int(plan[1]) == int(order_id):
                return plan
        except (ValueError, TypeError, IndexError):
            continue

    return None


def show_payment_history(order_id):
    payment_history = get_payment_history(order_id)

    st.markdown("#### Payment History")

    if not payment_history:
        st.info("No payment records found.")
        return

    history_df = pd.DataFrame(
        payment_history,
        columns=[
            "Payment ID",
            "Payment Type",
            "Amount",
            "Method",
            "Reference",
            "Notes",
            "Payment Date & Time",
            "Received By",
            "Installment No."
        ]
    )

    history_df = history_df.sort_values(
        "Payment ID",
        ascending=True
    ).reset_index(drop=True)

    history_df = history_df.drop(columns=["Payment ID"])

    show_dataframe(history_df)


# ==========================================
# EMPLOYEE PAYMENT RECEIVING
# ==========================================

def show_employee_payment_form(order_id, order_total, payment_status):
    """
    Employee can record actual payments only for their own
    regular orders. Database function performs ownership checks.
    """

    if payment_status == "Paid":
        st.success("This order is fully paid.")
        return

    payment_history = get_payment_history(order_id)

    total_received = 0.0

    for payment in payment_history:
        try:
            total_received += float(payment[2] or 0)
        except (ValueError, TypeError, IndexError):
            continue

    remaining_balance = round(
        float(order_total or 0) - total_received,
        2
    )

    if remaining_balance <= 0:
        st.success("This order is fully paid.")
        return

    st.divider()
    st.subheader("Receive Customer Payment")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Order Total",
        format_amount(order_total)
    )

    col2.metric(
        "Already Received",
        format_amount(total_received)
    )

    col3.metric(
        "Remaining Balance",
        format_amount(remaining_balance)
    )

    st.progress(
        min(
            max(total_received / float(order_total), 0),
            1
        ) if float(order_total or 0) > 0 else 0
    )

    st.caption(
        "You can record a full or partial payment for this order."
    )

    payment_version = st.session_state.get(
        f"employee_payment_version_{order_id}",
        0
    )

    with st.form(
        f"employee_payment_form_{order_id}_{payment_version}",
        clear_on_submit=True
    ):

        payment_amount = st.number_input(
            "Amount Received",
            min_value=0.01,
            max_value=float(remaining_balance),
            value=float(remaining_balance),
            step=100.0,
            format="%.2f"
        )

        payment_method = st.selectbox(
            "Payment Method",
            [
                "Cash",
                "Bank Transfer",
                "JazzCash",
                "EasyPaisa",
                "Card",
                "Other"
            ]
        )

        reference_number = st.text_input(
            "Reference Number",
            placeholder="Optional transaction reference"
        )

        payment_notes = st.text_area(
            "Payment Notes",
            placeholder="Optional payment details"
        )

        submit_payment = st.form_submit_button(
            "Record Customer Payment",
            type="primary",
            use_container_width=True
        )

    if submit_payment:

        if payment_amount <= 0:
            st.error("Payment amount must be greater than zero.")

        elif payment_amount > remaining_balance:
            st.error(
                "Payment cannot exceed the remaining balance."
            )

        else:
            success, message = record_order_payment(
                order_id,
                payment_amount,
                payment_method=payment_method,
                reference_number=reference_number,
                notes=payment_notes
            )

            if success:
                st.success(message)

                st.session_state[
                    f"employee_payment_version_{order_id}"
                ] = payment_version + 1

                st.rerun()

            else:
                st.error(message)


# ==========================================
# INSTALLMENT INFORMATION
# ==========================================

def show_installment_information(order_id, user_role):
    plan = get_plan_for_order(order_id)

    if not plan:
        return

    plan_id = plan[0]

    st.divider()
    st.subheader("Monthly Installment Plan")

    plan_details = get_installment_plan_details(plan_id)

    if not plan_details:
        st.warning("Installment plan details could not be loaded.")
        return

    balance = get_installment_balance(plan_id)

    if not balance:
        st.warning("Installment balance could not be loaded.")
        return

    total_amount = float(balance.get("total_amount", 0) or 0)
    total_paid = float(balance.get("total_paid", 0) or 0)
    remaining_balance = float(
        balance.get("remaining_balance", 0) or 0
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("Order Total", format_amount(total_amount))
    col2.metric("Total Received", format_amount(total_paid))
    col3.metric("Remaining Balance", format_amount(remaining_balance))

    progress = 0

    if total_amount > 0:
        progress = min(max(total_paid / total_amount, 0), 1)

    st.progress(progress)
    st.caption(f"Payment Progress: {progress * 100:.1f}%")

    col1, col2, col3 = st.columns(3)

    col1.metric("Advance", format_amount(plan_details[5]))
    col2.metric("Monthly Amount", format_amount(plan_details[8]))
    col3.metric("Duration", f"{plan_details[7]} Months")

    st.write(f"**Plan Start Date:** {plan_details[9]}")
    st.write(f"**Plan Status:** {plan_details[10]}")

    if plan_details[12]:
        st.write(f"**Completion Date:** {plan_details[12]}")

    st.markdown("#### Installment Schedule")

    installments = get_installments(plan_id)

    if installments:
        installment_df = pd.DataFrame(
            installments,
            columns=[
                "Installment ID",
                "Plan ID",
                "Installment No.",
                "Due Date",
                "Amount Due",
                "Amount Paid",
                "Status",
                "Created At",
                "Paid At"
            ]
        )

        installment_df = installment_df.sort_values(
            "Installment No.",
            ascending=True
        ).reset_index(drop=True)

        schedule_display = installment_df[
            [
                "Installment No.",
                "Due Date",
                "Amount Due",
                "Amount Paid",
                "Status",
                "Paid At"
            ]
        ].copy()

        show_dataframe(schedule_display)

    else:
        st.info("No installment schedule found.")

    # ADMIN PAYMENT RECEIVING

    if (
        user_role == "Admin"
        and remaining_balance > 0
        and installments
    ):
        st.divider()
        st.markdown("#### Receive Installment Payment")

        unpaid_installments = [
            item for item in installments
            if float(item[4] or 0) > float(item[5] or 0)
        ]

        if unpaid_installments:
            installment_options = {}

            for item in unpaid_installments:
                installment_id = item[0]
                installment_number = item[2]

                amount_due = float(item[4] or 0)
                amount_paid = float(item[5] or 0)

                remaining = round(amount_due - amount_paid, 2)

                if remaining <= 0:
                    continue

                label = (
                    f"Installment {installment_number} | "
                    f"Remaining: {format_amount(remaining)}"
                )

                installment_options[label] = (
                    installment_id,
                    remaining
                )

            if installment_options:
                selected_installment = st.selectbox(
                    "Select Installment",
                    list(installment_options.keys()),
                    key=f"receive_installment_{plan_id}"
                )

                installment_id, installment_remaining = (
                    installment_options[selected_installment]
                )

                payment_version = st.session_state.get(
                    f"installment_payment_version_{plan_id}",
                    0
                )

                with st.form(
                    f"installment_payment_form_{plan_id}_{payment_version}",
                    clear_on_submit=True
                ):
                    payment_amount = st.number_input(
                        "Payment Amount",
                        min_value=0.01,
                        max_value=float(installment_remaining),
                        value=float(installment_remaining),
                        step=100.0
                    )

                    payment_method = st.selectbox(
                        "Payment Method",
                        [
                            "Cash",
                            "Bank Transfer",
                            "JazzCash",
                            "EasyPaisa",
                            "Card",
                            "Other"
                        ]
                    )

                    reference_number = st.text_input(
                        "Reference Number",
                        placeholder="Optional transaction reference"
                    )

                    payment_notes = st.text_area(
                        "Payment Notes",
                        placeholder="Optional payment notes"
                    )

                    submit_payment = st.form_submit_button(
                        "Record Payment",
                        type="primary",
                        use_container_width=True
                    )

                if submit_payment:
                    if payment_amount <= 0:
                        st.error(
                            "Payment amount must be greater than zero."
                        )

                    elif payment_amount > installment_remaining:
                        st.error(
                            "Payment cannot exceed the remaining "
                            "installment amount."
                        )

                    else:
                        success, message = record_installment_payment(
                            plan_id,
                            installment_id,
                            payment_amount,
                            payment_method=payment_method,
                            reference_number=reference_number,
                            notes=payment_notes
                        )

                        if success:
                            st.success(message)

                            st.session_state[
                                f"installment_payment_version_{plan_id}"
                            ] = payment_version + 1

                            st.rerun()

                        else:
                            st.error(message)

            else:
                st.success("All installments have been paid.")

        else:
            st.success("All installments have been paid.")

    elif user_role != "Admin" and remaining_balance > 0:
        st.info(
            "Only Admin can receive and record installment payments."
        )


# ==========================================
# MAIN ORDER MANAGEMENT
# ==========================================

def order_management():
    require_role(["Admin", "Employee"])

    user_role = st.session_state.get("role")

    st.title("Orders & Sales Management")

    st.markdown("""
    <style>
    [data-testid="stMetricValue"] {
        font-size: clamp(13px, 1.5vw, 22px) !important;
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: clip !important;
        overflow-wrap: anywhere !important;
        word-break: normal !important;
    }

    [data-testid="stMetric"] {
        min-width: 0 !important;
    }

    [data-testid="stDataFrame"] {
        width: 100% !important;
    }
    </style>
    """, unsafe_allow_html=True)

    st.caption(
        "Manage customer orders, monthly installments, "
        "payments and sales performance."
    )

    if user_role == "Admin":
        menu_options = [
            "Create Order",
            "View Orders",
            "Sales Reports"
        ]
    else:
        menu_options = [
            "Create Order",
            "View Orders"
        ]

    menu = st.selectbox(
        "Order Management",
        menu_options,
        key="orders_management_menu"
    )

    # ==========================================
    # CREATE ORDER
    # ==========================================

    if menu == "Create Order":
        st.subheader("Create New Order")

        st.caption(
            "Select a customer, sales representative and products."
        )

        customers = sort_by_name(get_customers(), 1)
        products = sort_by_name(get_products(), 1)

        if not customers:
            st.warning(
                "Please add a customer before creating an order."
            )
            return

        if not products:
            st.warning(
                "Please add products before creating an order."
            )
            return

        order_form_version = st.session_state.get(
            "order_form_version",
            0
        )

        customer_options = {
            f"{customer[1]}": customer[0]
            for customer in customers
        }

        selected_customer = st.selectbox(
            "Select Customer",
            list(customer_options.keys()),
            key=f"order_customer_{order_form_version}"
        )

        customer_id = customer_options[selected_customer]

        if user_role == "Admin":
            employees = sort_by_name(get_employees(), 1)
            assignments = get_customer_assignments()

            active_employees = [
                employee for employee in employees
                if str(employee[6] or "").strip().lower() == "active"
            ]

            if not active_employees:
                st.warning(
                    "Please add an active employee before creating an order."
                )
                return

            employee_options = {
                f"{employee[1]} | {employee[4]}": employee[0]
                for employee in active_employees
            }

            assigned_employee_id = None

            for assignment in assignments:
                if assignment[1] == customer_id:
                    assigned_employee_id = assignment[3]
                    break

            employee_ids = list(employee_options.values())

            if assigned_employee_id in employee_ids:
                default_index = employee_ids.index(assigned_employee_id)
            else:
                default_index = 0

            selected_employee = st.selectbox(
                "Assign Sales Representative",
                list(employee_options.keys()),
                index=default_index,
                key=f"order_employee_{order_form_version}"
            )

            employee_id = employee_options[selected_employee]

        else:
            employee_id = st.session_state.get("employee_id")

            if not employee_id:
                st.error(
                    "Your employee account is not properly linked. "
                    "Please contact the administrator."
                )
                return

            st.info(
                "Sales Representative: Your linked employee account"
            )

        st.divider()

        st.subheader("Order Items")

        st.caption(
            "Select product quantities. Products with zero stock "
            "are unavailable."
        )

        available_products = [
            product for product in products
            if int(product[5] or 0) > 0
        ]

        if not available_products:
            st.warning("No products are currently in stock.")
            return

        selected_items = []
        estimated_total = 0.0

        for product in available_products:
            product_id = product[0]
            product_name = product[1]
            unit_price = float(product[4] or 0)
            available_stock = int(product[5] or 0)

            with st.container(border=True):
                col1, col2, col3 = st.columns([2, 1, 1])

                with col1:
                    st.markdown(f"**{product_name}**")
                    st.caption(f"SKU: {product[2] or 'N/A'}")

                with col2:
                    st.write(format_amount(unit_price))
                    st.caption(f"Available: {available_stock}")

                with col3:
                    quantity = st.number_input(
                        "Quantity",
                        min_value=0,
                        max_value=available_stock,
                        value=0,
                        step=1,
                        key=(
                            f"order_quantity_{order_form_version}_"
                            f"{product_id}"
                        )
                    )

            if quantity > 0:
                selected_items.append({
                    "product_id": product_id,
                    "quantity": int(quantity)
                })

                estimated_total += unit_price * int(quantity)

        st.divider()

        st.subheader("Order Summary")

        col1, col2 = st.columns(2)

        col1.metric("Selected Products", len(selected_items))
        col2.metric("Estimated Total", format_amount(estimated_total))

        if user_role == "Admin":
            payment_type = st.radio(
                "Payment Type",
                [
                    "Full Payment",
                    "Monthly Installments"
                ],
                horizontal=True,
                key=f"order_payment_type_{order_form_version}"
            )
        else:
            payment_type = "Full Payment"

            st.info(
                "Employee orders use the regular full-payment workflow. "
                "Monthly installment plans are created by Admin."
            )

        payment_status = "Pending"
        advance_amount = 0.0
        duration_months = 0

        if payment_type == "Full Payment":
            if user_role == "Admin":
                payment_status = st.selectbox(
                    "Initial Payment Status",
                    ["Pending", "Paid"],
                    key=f"new_order_payment_status_{order_form_version}"
                )

                st.caption(
                    "Choose Paid only when the complete amount has "
                    "actually been received."
                )
            else:
                payment_status = "Pending"

                st.info(
                    "Initial payment status will remain Pending. "
                    "Payment can be recorded from the order details."
                )

        else:
            st.info(
                "Monthly installment orders require an advance payment. "
                "The remaining balance will be divided into monthly installments."
            )

            if estimated_total > 0:
                max_advance = max(
                    0.01,
                    round(estimated_total - 0.01, 2)
                )

                default_advance = min(
                    max(1.0, round(estimated_total * 0.20, 2)),
                    max_advance
                )

                advance_amount = st.number_input(
                    "Advance Payment",
                    min_value=0.01,
                    max_value=max_advance,
                    value=float(default_advance),
                    step=100.0,
                    key=f"order_advance_{order_form_version}"
                )

                duration_months = st.number_input(
                    "Installment Duration (Months)",
                    min_value=1,
                    max_value=120,
                    value=6,
                    step=1,
                    key=f"order_duration_{order_form_version}"
                )

                financed_amount = max(
                    0.0,
                    estimated_total - advance_amount
                )

                monthly_amount = (
                    financed_amount / duration_months
                    if duration_months > 0
                    else 0
                )

                col1, col2 = st.columns(2)

                col1.metric(
                    "Remaining Balance",
                    format_amount(financed_amount)
                )

                col2.metric(
                    "Estimated Monthly Amount",
                    format_amount(monthly_amount)
                )

                st.caption(
                    "The final installment may differ slightly "
                    "because of decimal rounding."
                )

        # PLACE ORDER

        if st.button(
            "Place Order",
            type="primary",
            use_container_width=True,
            key=f"place_order_{order_form_version}"
        ):
            if not selected_items:
                st.error("Please select at least one product.")

            elif estimated_total <= 0:
                st.error("Order total must be greater than zero.")

            elif (
                payment_type == "Monthly Installments"
                and (
                    advance_amount <= 0
                    or advance_amount >= estimated_total
                )
            ):
                st.error(
                    "Advance payment must be greater than zero "
                    "and less than the order total."
                )

            elif (
                payment_type == "Monthly Installments"
                and duration_months < 1
            ):
                st.error(
                    "Installment duration must be at least one month."
                )

            else:
                initial_status = (
                    payment_status
                    if user_role == "Admin"
                    and payment_type == "Full Payment"
                    else "Pending"
                )

                success, message, order_id = create_order(
                    customer_id,
                    selected_items,
                    initial_status,
                    employee_id=employee_id
                )

                if success:
                    if payment_type == "Monthly Installments":
                        try:
                            plan_result = create_installment_plan(
                                order_id,
                                advance_amount,
                                int(duration_months)
                            )

                            plan_success = (
                                bool(plan_result[0])
                                if isinstance(plan_result, tuple)
                                else bool(plan_result)
                            )

                            plan_message = (
                                str(plan_result[1])
                                if isinstance(plan_result, tuple)
                                and len(plan_result) > 1
                                else "Installment plan could not be created."
                            )

                        except Exception as error:
                            plan_success = False
                            plan_message = str(error)

                        if not plan_success:
                            existing_plan = get_plan_for_order(order_id)

                            if existing_plan:
                                plan_success = True

                        if plan_success:
                            st.success(
                                "Order and installment plan created successfully."
                            )

                        else:
                            st.error(
                                "The order was created, but its "
                                f"installment plan failed: {plan_message}"
                            )

                            try:
                                cancel_success, cancel_message = (
                                    update_order_status(
                                        order_id,
                                        "Cancelled"
                                    )
                                )

                                if cancel_success:
                                    st.warning(
                                        "The incomplete order was cancelled "
                                        "and its stock restoration was requested."
                                    )
                                else:
                                    st.error(
                                        "Automatic cancellation failed: "
                                        f"{cancel_message}. Contact Admin "
                                        "before collecting any payment."
                                    )

                            except Exception:
                                st.error(
                                    "Automatic cancellation could not be "
                                    "completed. Contact Admin before collecting "
                                    "any payment."
                                )

                            return

                    else:
                        st.success(message)

                    st.session_state["order_form_version"] = (
                        order_form_version + 1
                    )

                    st.rerun()

                else:
                    st.error(message)

    # ==========================================
    # VIEW ORDERS
    # ==========================================

    elif menu == "View Orders":
        st.subheader("Order Directory")

        st.caption(
            "Review orders, payment history and installment schedules."
        )

        orders = get_orders()

        if orders:
            df = pd.DataFrame(
                orders,
                columns=[
                    "Order ID",
                    "Customer",
                    "Order Date",
                    "Total Amount",
                    "Payment Status",
                    "Order Status",
                    "Employee Name"
                ]
            )

            df = prepare_employee_names(df)

            col1, col2, col3, col4 = st.columns(4)

            col1.metric("Total Orders", f"{len(df):,}")

            col2.metric(
                "Total Value",
                format_amount(df["Total Amount"].sum())
            )

            col3.metric(
                "Completed",
                int((df["Order Status"] == "Completed").sum())
            )

            col4.metric(
                "Pending Payments",
                int((df["Payment Status"] == "Pending").sum())
            )

            st.divider()

            col1, col2 = st.columns(2)

            with col1:
                search_keyword = st.text_input(
                    "Search Orders",
                    placeholder="Search by customer name"
                )

            with col2:
                status_filter = st.selectbox(
                    "Filter Order Status",
                    [
                        "All Orders",
                        "Processing",
                        "Completed",
                        "Cancelled"
                    ]
                )

            filtered_df = df.copy()

            if search_keyword.strip():
                filtered_df = filtered_df[
                    filtered_df["Customer"].astype(str).str.contains(
                        search_keyword.strip(),
                        case=False,
                        na=False,
                        regex=False
                    )
                ]

            if status_filter != "All Orders":
                filtered_df = filtered_df[
                    filtered_df["Order Status"] == status_filter
                ]

            filtered_df["_sort_name"] = (
                filtered_df["Customer"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
            )

            filtered_df = (
                filtered_df.sort_values(
                    by=["_sort_name", "Order ID"],
                    ascending=[True, True]
                )
                .drop(columns=["_sort_name"])
                .reset_index(drop=True)
            )

            directory_display = filtered_df.drop(
                columns=["Order ID"]
            )

            show_dataframe(directory_display)

            st.divider()

            st.subheader("Order Details")

            sorted_orders = sorted(
                orders,
                key=lambda order: (
                    str(order[1] or "").strip().casefold(),
                    str(order[2] or ""),
                    int(order[0])
                )
            )

            order_options = {}
            label_counts = {}

            for order in sorted_orders:
                base_label = (
                    f"{order[1]} | {order[2]} | "
                    f"{format_amount(order[3])}"
                )

                label_counts[base_label] = (
                    label_counts.get(base_label, 0) + 1
                )

                label = (
                    base_label
                    if label_counts[base_label] == 1
                    else f"{base_label} | Order {label_counts[base_label]}"
                )

                order_options[label] = order[0]

            selected_order_label = st.selectbox(
                "Select Order",
                list(order_options.keys()),
                key="view_selected_order"
            )

            selected_order = order_options[selected_order_label]

            selected_data = next(
                order for order in orders
                if int(order[0]) == int(selected_order)
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Order Amount",
                format_amount(selected_data[3])
            )

            col2.metric(
                "Payment Status",
                str(selected_data[4])
            )

            col3.metric(
                "Order Status",
                str(selected_data[5])
            )

            st.write(f"**Customer:** {selected_data[1]}")
            st.write(f"**Order Date:** {selected_data[2]}")

            employee_name = (
                str(selected_data[6]).strip()
                if selected_data[6] is not None
                else ""
            )

            st.write(
                "**Sales Representative:** "
                f"{employee_name if employee_name else 'Not Assigned'}"
            )

            # ORDERED PRODUCTS

            st.markdown("#### Ordered Products")

            items = get_order_items(selected_order)

            if items:
                items_df = pd.DataFrame(
                    items,
                    columns=[
                        "Product",
                        "Quantity",
                        "Unit Price",
                        "Subtotal"
                    ]
                )

                items_df = items_df.sort_values(
                    by="Product",
                    key=lambda col: (
                        col.astype(str)
                        .str.strip()
                        .str.casefold()
                    )
                ).reset_index(drop=True)

                show_dataframe(items_df)

            else:
                st.info("No order items found.")

            # PAYMENT HISTORY

            show_payment_history(selected_order)

            # INSTALLMENT INFORMATION

            show_installment_information(
                selected_order,
                user_role
            )

            # EMPLOYEE PAYMENT RECEIVING

            if user_role == "Employee":
                st.divider()

                if selected_data[5] == "Cancelled":
                    st.warning(
                        "Payment cannot be recorded for a cancelled order."
                    )

                elif get_plan_for_order(selected_order):
                    st.info(
                        "This is an installment order. "
                        "Only Admin can receive and record installment payments."
                    )

                else:
                    show_employee_payment_form(
                        selected_order,
                        selected_data[3],
                        selected_data[4]
                    )

            # ADMIN STATUS MANAGEMENT

            if user_role == "Admin":
                st.divider()
                st.subheader("Update Order Information")

                if selected_data[5] != "Cancelled":
                    status_options = [
                        "Processing",
                        "Completed",
                        "Cancelled"
                    ]

                    current_status = (
                        selected_data[5]
                        if selected_data[5] in status_options
                        else "Processing"
                    )

                    new_status = st.selectbox(
                        "Order Status",
                        status_options,
                        index=status_options.index(current_status),
                        key=f"order_status_{selected_order}"
                    )

                    if st.button(
                        "Update Order Status",
                        use_container_width=True,
                        key=f"update_order_status_{selected_order}"
                    ):
                        success, message = update_order_status(
                            selected_order,
                            new_status
                        )

                        if success:
                            st.success(message)
                            st.rerun()
                        else:
                            st.error(message)

                    existing_plan = get_plan_for_order(selected_order)

                    if existing_plan:
                        st.info(
                            "This is an installment order. Its payment status "
                            "is updated automatically when payments are recorded. "
                            "Manual payment status changes are disabled."
                        )

                    else:
                        current_payment = str(selected_data[4])

                        if current_payment == "Paid":
                            st.info(
                                "This order is fully paid. Its payment status "
                                "cannot be downgraded to Pending."
                            )

                        else:
                            payment_options = [
                                "Pending",
                                "Paid"
                            ]

                            new_payment = st.selectbox(
                                "Payment Status",
                                payment_options,
                                index=payment_options.index(
                                    current_payment
                                ) if current_payment in payment_options else 0,
                                key=f"payment_status_{selected_order}"
                            )

                            if st.button(
                                "Update Payment Status",
                                use_container_width=True,
                                key=f"update_payment_status_{selected_order}"
                            ):
                                payment_result = update_payment_status(
                                    selected_order,
                                    new_payment
                                )

                                if isinstance(payment_result, tuple):
                                    payment_success = bool(
                                        payment_result[0]
                                    )

                                    payment_message = (
                                        str(payment_result[1])
                                        if len(payment_result) > 1
                                        else "Payment status updated."
                                    )
                                else:
                                    payment_success = bool(payment_result)

                                    payment_message = (
                                        "Payment status updated successfully."
                                        if payment_success
                                        else "Payment status could not be updated."
                                    )

                                if payment_success:
                                    st.success(payment_message)
                                    st.rerun()
                                else:
                                    st.error(payment_message)

                else:
                    st.info(
                        "This order has been cancelled. "
                        "Order status and payment updates are unavailable."
                    )

        else:
            st.info("No orders found.")

    # ==========================================
    # SALES REPORTS - ADMIN ONLY
    # ==========================================

    elif menu == "Sales Reports":
        require_role(["Admin"])

        st.subheader("Sales Reports")

        st.caption(
            "Review order revenue, payment collections and sales performance."
        )

        orders = get_orders()

        if not orders:
            st.info("No sales data available yet.")
            return

        df = pd.DataFrame(
            orders,
            columns=[
                "Order ID",
                "Customer",
                "Order Date",
                "Total Amount",
                "Payment Status",
                "Order Status",
                "Employee Name"
            ]
        )

        df = prepare_employee_names(df)

        valid_orders = df[
            df["Order Status"] != "Cancelled"
        ].copy()

        total_orders = len(valid_orders)
        total_revenue = valid_orders["Total Amount"].sum()

        paid_revenue = valid_orders[
            valid_orders["Payment Status"] == "Paid"
        ]["Total Amount"].sum()

        pending_revenue = valid_orders[
            valid_orders["Payment Status"] == "Pending"
        ]["Total Amount"].sum()

        partial_revenue = valid_orders[
            valid_orders["Payment Status"] == "Partial"
        ]["Total Amount"].sum()

        # SALES METRICS

        st.subheader("Sales Overview")

        col1, col2, col3 = st.columns(3)

        col1.metric("Total Orders", f"{total_orders:,}")

        col2.metric(
            "Total Order Value",
            format_amount(total_revenue)
        )

        col3.metric(
            "Fully Paid Value",
            format_amount(paid_revenue)
        )

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Pending Payment Value",
            format_amount(pending_revenue)
        )

        col2.metric(
            "Partially Paid Order Value",
            format_amount(partial_revenue)
        )

        col3.metric(
            "Cancelled Orders",
            int((df["Order Status"] == "Cancelled").sum())
        )

        st.divider()

        # SALES TREND CHART

        st.subheader("Sales Trend")

        trend_period = st.selectbox(
            "Sales Trend Period",
            ["daily", "monthly"],
            format_func=lambda value: value.capitalize(),
            key="sales_trend_period"
        )

        sales_trend = get_sales_trend(trend_period)

        if sales_trend:
            trend_df = pd.DataFrame(
                sales_trend,
                columns=[
                    "Date",
                    "Revenue",
                    "Order Count"
                ]
            )

            trend_df["Revenue"] = pd.to_numeric(
                trend_df["Revenue"],
                errors="coerce"
            ).fillna(0)

            trend_df["Order Count"] = pd.to_numeric(
                trend_df["Order Count"],
                errors="coerce"
            ).fillna(0)

            fig = go.Figure()

            fig.add_trace(
                go.Scatter(
                    x=trend_df["Date"],
                    y=trend_df["Revenue"],
                    mode="lines+markers",
                    name="Sales Revenue",
                    line=dict(
                        width=3,
                        shape="linear"
                    ),
                    marker=dict(size=8),
                    hovertemplate=(
                        "Date: %{x}<br>"
                        "Revenue: Rs. %{y:,.2f}"
                        "<extra></extra>"
                    )
                )
            )

            fig.update_layout(
                title="Sales Revenue Over Time",
                xaxis_title="Date",
                yaxis_title="Revenue (Rs.)",
                template=get_chart_template(),
                hovermode="x unified",
                height=420
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

            st.caption(
                "Each marker represents a recorded sales period."
            )

        else:
            st.info("Not enough sales data to display the trend.")

        st.divider()

        # PAYMENT COLLECTION TREND

        st.subheader("Payment Collection Trend")

        payment_period = st.selectbox(
            "Payment Trend Period",
            ["daily", "monthly"],
            format_func=lambda value: value.capitalize(),
            key="payment_trend_period"
        )

        payment_trend = get_payment_trend(payment_period)

        if payment_trend:
            payment_df = pd.DataFrame(
                payment_trend,
                columns=[
                    "Date",
                    "Amount Received",
                    "Payment Count"
                ]
            )

            payment_df["Amount Received"] = pd.to_numeric(
                payment_df["Amount Received"],
                errors="coerce"
            ).fillna(0)

            payment_df["Payment Count"] = pd.to_numeric(
                payment_df["Payment Count"],
                errors="coerce"
            ).fillna(0)

            payment_fig = go.Figure()

            payment_fig.add_trace(
                go.Scatter(
                    x=payment_df["Date"],
                    y=payment_df["Amount Received"],
                    mode="lines+markers",
                    name="Payments Received",
                    line=dict(width=3),
                    marker=dict(size=8),
                    hovertemplate=(
                        "Date: %{x}<br>"
                        "Received: Rs. %{y:,.2f}"
                        "<extra></extra>"
                    )
                )
            )

            payment_fig.update_layout(
                title="Actual Payments Received Over Time",
                xaxis_title="Date",
                yaxis_title="Amount Received (Rs.)",
                template=get_chart_template(),
                hovermode="x unified",
                height=420
            )

            st.plotly_chart(
                payment_fig,
                use_container_width=True
            )

        else:
            st.info(
                "No payment collection history is available yet."
            )

        st.divider()

        # OVERDUE INSTALLMENTS

        st.subheader("Overdue Installments")

        overdue_records = get_overdue_installments()

        if overdue_records:
            overdue_df = pd.DataFrame(
                overdue_records,
                columns=[
                    "Installment ID",
                    "Plan ID",
                    "Order ID",
                    "Customer",
                    "Installment No.",
                    "Due Date",
                    "Amount Due",
                    "Amount Paid",
                    "Status"
                ]
            )

            overdue_df["Remaining Amount"] = (
                overdue_df["Amount Due"]
                - overdue_df["Amount Paid"]
            )

            overdue_df["_sort_name"] = (
                overdue_df["Customer"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
            )

            overdue_df = (
                overdue_df.sort_values(
                    by=["_sort_name", "Installment No."],
                    ascending=[True, True]
                )
                .drop(columns=["_sort_name"])
                .reset_index(drop=True)
            )

            overdue_display = overdue_df[
                [
                    "Customer",
                    "Installment No.",
                    "Due Date",
                    "Amount Due",
                    "Amount Paid",
                    "Remaining Amount",
                    "Status"
                ]
            ].copy()

            show_dataframe(overdue_display)

        else:
            st.success("There are no overdue installments.")

        st.divider()

        if not valid_orders.empty:
            # CUSTOMER SALES

            st.subheader("Customer Sales Performance")

            customer_sales = (
                valid_orders.groupby("Customer")["Total Amount"]
                .sum()
                .reset_index()
                .sort_values(
                    "Customer",
                    key=lambda col: (
                        col.astype(str)
                        .str.strip()
                        .str.casefold()
                    ),
                    ascending=True
                )
                .reset_index(drop=True)
            )

            show_dataframe(customer_sales)

            st.divider()

            # EMPLOYEE SALES

            st.subheader("Employee Sales Performance")

            employee_sales = (
                valid_orders.groupby("Employee Name")["Total Amount"]
                .sum()
                .reset_index()
                .sort_values(
                    "Employee Name",
                    key=lambda col: (
                        col.astype(str)
                        .str.strip()
                        .str.casefold()
                    ),
                    ascending=True
                )
                .reset_index(drop=True)
            )

            show_dataframe(employee_sales)

            st.divider()

            # COMPLETE ORDER HISTORY

            st.subheader("Complete Order History")

            history_df = df.copy()

            history_df["_sort_name"] = (
                history_df["Customer"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
            )

            history_df = (
                history_df.sort_values(
                    by=["_sort_name", "Order ID"],
                    ascending=[True, True]
                )
                .drop(columns=["_sort_name"])
                .reset_index(drop=True)
            )

            history_display = history_df.drop(
                columns=["Order ID"]
            )

            show_dataframe(history_display)

            st.download_button(
                "Download Sales Report CSV",
                data=history_display.to_csv(
                    index=False
                ).encode("utf-8"),
                file_name="sales_report.csv",
                mime="text/csv"
            )

        else:
            st.info(
                "No valid sales available. All existing orders are cancelled."
            )