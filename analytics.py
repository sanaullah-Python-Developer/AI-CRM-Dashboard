
import streamlit as st
import pandas as pd
import plotly.express as px
import os
import time
import json

from dotenv import load_dotenv
from google import genai

from database import connect_db
from auth import require_role


# ==================================================
# CONFIGURATION
# ==================================================

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-3.5-flash-lite"


# ==================================================
# HELPER FUNCTIONS
# ==================================================

def sort_dataframe_by_name(dataframe, column):

    if dataframe.empty or column not in dataframe.columns:
        return dataframe

    return dataframe.sort_values(
        by=column,
        key=lambda col: col.fillna("").astype(str).str.casefold(),
        kind="stable"
    ).reset_index(drop=True)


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


def get_chart_theme():

    theme = st.get_option("theme.base")

    if str(theme).lower() == "dark":
        return {
            "template": "plotly_dark",
            "gridcolor": "rgba(255,255,255,0.15)"
        }

    return {
        "template": "plotly_white",
        "gridcolor": "rgba(0,0,0,0.10)"
    }


def safe_sum(dataframe, column):

    if dataframe.empty or column not in dataframe.columns:
        return 0.0

    values = pd.to_numeric(
        dataframe[column],
        errors="coerce"
    ).fillna(0)

    return float(values.sum())


def safe_numeric(dataframe, columns):

    dataframe = dataframe.copy()

    for column in columns:

        if column in dataframe.columns:

            dataframe[column] = pd.to_numeric(
                dataframe[column],
                errors="coerce"
            ).fillna(0)

    return dataframe


def get_lead_metrics(leads):

    if leads.empty or "status" not in leads.columns:

        return {
            "converted": 0,
            "lost": 0,
            "pending": 0,
            "new": 0,
            "conversion_rate": 0.0
        }

    statuses = (
        leads["status"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
    )

    converted = int((statuses == "converted").sum())
    lost = int((statuses == "lost").sum())

    pending = int(
        statuses.isin(
            ["new", "contacted", "qualified"]
        ).sum()
    )

    new = int((statuses == "new").sum())

    conversion_rate = (
        converted / len(leads) * 100
        if len(leads) else 0.0
    )

    return {
        "converted": converted,
        "lost": lost,
        "pending": pending,
        "new": new,
        "conversion_rate": conversion_rate
    }


def get_status_counts(dataframe, column):

    if dataframe.empty or column not in dataframe.columns:
        return pd.DataFrame(columns=[column, "Total"])

    return (
        dataframe[column]
        .fillna("Unknown")
        .astype(str)
        .value_counts()
        .rename_axis(column)
        .reset_index(name="Total")
    )


# ==================================================
# GEMINI CONFIGURATION
# ==================================================

def generate_business_report(client, ai_prompt):

    for attempt in range(3):

        try:

            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=ai_prompt
            )

            report = getattr(response, "text", None)

            if not report:
                raise ValueError(
                    "Gemini returned an empty report."
                )

            return report

        except Exception as error:

            error_text = str(error).upper()

            temporary_error = any(
                code in error_text
                for code in [
                    "503",
                    "UNAVAILABLE",
                    "429",
                    "RESOURCE_EXHAUSTED",
                    "INTERNAL"
                ]
            )

            if not temporary_error or attempt == 2:
                raise

            time.sleep(2 * (attempt + 1))

    return None


# ==================================================
# LOAD ANALYTICS DATA
# ==================================================

def load_analytics_data():

    conn = connect_db()

    try:

        customers = pd.read_sql_query(
            "SELECT id FROM customers",
            conn
        )

        leads = pd.read_sql_query("""
            SELECT
                status,
                source
            FROM leads
        """, conn)

        orders = pd.read_sql_query("""
            SELECT
                orders.id,
                orders.customer_id,
                orders.order_date,
                orders.total_amount,
                orders.payment_status,
                orders.order_status,
                orders.employee_id,
                employees.name AS employee_name
            FROM orders
            LEFT JOIN employees
                ON orders.employee_id = employees.id
            ORDER BY orders.id DESC
        """, conn)

        order_items = pd.read_sql_query("""
            SELECT
                order_items.order_id,
                order_items.product_id,
                order_items.product_name,
                order_items.quantity,
                order_items.unit_price,
                order_items.subtotal,
                orders.order_status
            FROM order_items
            JOIN orders
                ON order_items.order_id = orders.id
        """, conn)

        employees = pd.read_sql_query("""
            SELECT
                id,
                name,
                role,
                department,
                status
            FROM employees
        """, conn)

        payments = pd.read_sql_query("""
            SELECT
                id,
                order_id,
                amount,
                payment_type,
                payment_datetime
            FROM payments
            ORDER BY payment_datetime ASC
        """, conn)

    finally:
        conn.close()

    # Normalize numeric columns.

    orders = safe_numeric(
        orders,
        ["id", "customer_id", "total_amount", "employee_id"]
    )

    order_items = safe_numeric(
        order_items,
        [
            "order_id",
            "product_id",
            "quantity",
            "unit_price",
            "subtotal"
        ]
    )

    payments = safe_numeric(
        payments,
        ["id", "order_id", "amount"]
    )

    return (
        customers,
        leads,
        orders,
        order_items,
        employees,
        payments
    )


# ==================================================
# BUSINESS METRICS
# ==================================================

def calculate_business_metrics(
    customers,
    leads,
    orders,
    order_items,
    payments
):

    if "order_status" not in orders.columns:
        orders["order_status"] = ""

    order_status = (
        orders["order_status"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.casefold()
    )

    completed = orders[
        order_status == "completed"
    ].copy()

    processing = orders[
        order_status == "processing"
    ].copy()

    cancelled = orders[
        order_status == "cancelled"
    ].copy()

    total_payment_received = safe_sum(
        payments,
        "amount"
    )

    completed_order_value = safe_sum(
        completed,
        "total_amount"
    )

    processing_value = safe_sum(
        processing,
        "total_amount"
    )

    lead_metrics = get_lead_metrics(leads)

    if "order_status" in order_items.columns:

        item_status = (
            order_items["order_status"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
        )

        completed_items = order_items[
            item_status == "completed"
        ].copy()

    else:

        completed_items = pd.DataFrame()

    product_sales = pd.DataFrame()

    if (
        not completed_items.empty
        and "product_name" in completed_items.columns
    ):

        product_sales = (
            completed_items
            .groupby("product_name", dropna=False)
            .agg(
                quantity=("quantity", "sum"),
                revenue=("subtotal", "sum")
            )
            .reset_index()
        )

    employee_sales = pd.DataFrame()

    if (
        not completed.empty
        and "employee_name" in completed.columns
        and "id" in completed.columns
    ):

        employee_orders = completed[
            completed["employee_name"].notna()
            & (completed["employee_name"].astype(str).str.strip() != "")
        ].copy()

        if not employee_orders.empty:

            employee_sales = (
                employee_orders
                .groupby("employee_name")
                .agg(
                    orders=("id", "count"),
                    revenue=("total_amount", "sum")
                )
                .reset_index()
            )

    return {
        "completed": completed,
        "processing": processing,
        "cancelled": cancelled,
        "completed_items": completed_items,
        "product_sales": product_sales,
        "employee_sales": employee_sales,
        "payment_received": total_payment_received,
        "completed_order_value": completed_order_value,
        "processing_value": processing_value,
        "lead_metrics": lead_metrics
    }


# ==================================================
# LOCAL BACKUP REPORT
# ==================================================

def build_fallback_report(
    customers,
    leads,
    orders,
    order_items,
    employees,
    payments
):

    metrics = calculate_business_metrics(
        customers,
        leads,
        orders,
        order_items,
        payments
    )

    completed = metrics["completed"]
    processing = metrics["processing"]
    cancelled = metrics["cancelled"]

    lead_metrics = metrics["lead_metrics"]

    report = []

    report.append("# Complete CRM Business Report")

    report.append("")
    report.append("## 1. Business Overview")

    report.append(f"- Total Customers: {len(customers)}")
    report.append(f"- Total Leads: {len(leads)}")
    report.append(f"- Total Orders: {len(orders)}")
    report.append(f"- Completed Orders: {len(completed)}")
    report.append(f"- Processing Orders: {len(processing)}")
    report.append(f"- Cancelled Orders: {len(cancelled)}")

    report.append(
        f"- Actual Payments Received: Rs. "
        f"{metrics['payment_received']:,.2f}"
    )

    report.append(
        f"- Completed Order Value: Rs. "
        f"{metrics['completed_order_value']:,.2f}"
    )

    report.append(
        f"- Processing Sales Value: Rs. "
        f"{metrics['processing_value']:,.2f}"
    )

    report.append("")
    report.append("## 2. Customer Analysis")

    report.append(
        f"- Total customer records: {len(customers)}"
    )

    report.append("")
    report.append("## 3. Lead Analysis")

    report.append(f"- Total Leads: {len(leads)}")
    report.append(f"- Converted Leads: {lead_metrics['converted']}")
    report.append(f"- Lost Leads: {lead_metrics['lost']}")
    report.append(f"- Pending Leads: {lead_metrics['pending']}")
    report.append(f"- New Leads: {lead_metrics['new']}")

    report.append(
        f"- Conversion Rate: "
        f"{lead_metrics['conversion_rate']:.1f}%"
    )

    if not leads.empty and "source" in leads.columns:

        report.append("")
        report.append("Lead Sources:")

        sources = (
            leads["source"]
            .fillna("Unknown")
            .astype(str)
            .value_counts()
        )

        for source, count in sources.items():
            report.append(f"- {source}: {count}")

    report.append("")
    report.append("## 4. Sales and Payment Analysis")

    report.append(
        f"- Actual Payments Received: Rs. "
        f"{metrics['payment_received']:,.2f}"
    )

    report.append(
        f"- Completed Order Value: Rs. "
        f"{metrics['completed_order_value']:,.2f}"
    )

    report.append(
        f"- Processing Sales Value: Rs. "
        f"{metrics['processing_value']:,.2f}"
    )

    report.append(
        "- Actual Payments Received includes recorded payments, "
        "installment advances and installment payments."
    )

    report.append(
        "- Completed Order Value represents completed orders, "
        "not necessarily money already received."
    )

    report.append("")
    report.append("## 5. Product Performance")

    product_sales = metrics["product_sales"]

    if not product_sales.empty:

        product_sales = sort_dataframe_by_name(
            product_sales,
            "product_name"
        )

        for _, row in product_sales.iterrows():

            report.append(
                f"- {row['product_name']}: "
                f"{row['quantity']:,.0f} units, "
                f"Order Value Rs. {row['revenue']:,.2f}"
            )

    else:

        report.append(
            "- No completed product sales are available."
        )

    report.append("")
    report.append("## 6. Employee Sales Performance")

    employee_sales = metrics["employee_sales"]

    if not employee_sales.empty:

        employee_sales = sort_dataframe_by_name(
            employee_sales,
            "employee_name"
        )

        for _, row in employee_sales.iterrows():

            report.append(
                f"- {row['employee_name']}: "
                f"{row['orders']:,.0f} completed orders, "
                f"Order Value Rs. {row['revenue']:,.2f}"
            )

    else:

        report.append(
            "- No employee-assigned completed orders are available."
        )

    report.append("")
    report.append("## 7. Business Recommendations")

    recommendations = []

    if lead_metrics["pending"] > 0:
        recommendations.append(
            "Follow up with pending leads to improve conversion."
        )

    if lead_metrics["lost"] > 0:
        recommendations.append(
            "Review lost leads to identify reasons for unsuccessful conversions."
        )

    if len(processing) > 0:
        recommendations.append(
            "Monitor processing orders and complete them on time."
        )

    if len(cancelled) > 0:
        recommendations.append(
            "Review cancelled orders to identify operational issues."
        )

    if (
        metrics["payment_received"]
        < metrics["completed_order_value"]
    ):
        recommendations.append(
            "Review outstanding balances and payment collection."
        )

    if len(customers) == 0:
        recommendations.append(
            "Build the customer database with genuine customer records."
        )

    recommendations.append(
        "Monitor product and employee performance regularly."
    )

    for index, recommendation in enumerate(
        recommendations[:5],
        start=1
    ):
        report.append(f"{index}. {recommendation}")

    report.append("")
    report.append("---")

    report.append(
        "This backup report uses actual CRM database records. "
        "It is calculated locally using Python and is not generated by Gemini AI."
    )

    return "\n".join(report)


# ==================================================
# GEMINI SAFE SUMMARY
# ==================================================

def build_ai_summary(
    customers,
    leads,
    orders,
    order_items,
    employees,
    payments
):

    metrics = calculate_business_metrics(
        customers,
        leads,
        orders,
        order_items,
        payments
    )

    lead_metrics = metrics["lead_metrics"]

    completed = metrics["completed"]
    processing = metrics["processing"]
    cancelled = metrics["cancelled"]

    # Aggregated employee statistics only.

    employee_orders = completed[
        completed["employee_id"].notna()
    ].copy()

    employee_summary = {
        "employees_with_completed_orders": int(
            employee_orders["employee_id"].nunique()
        ),
        "completed_orders_assigned": len(employee_orders),
        "completed_order_value": round(
            safe_sum(employee_orders, "total_amount"),
            2
        )
    }

    # Aggregated product statistics.

    product_summary = []

    product_sales = metrics["product_sales"]

    if not product_sales.empty:

        product_sales = product_sales.sort_values(
            "revenue",
            ascending=False
        ).head(10)

        for _, row in product_sales.iterrows():

            product_summary.append({
                "product": str(row["product_name"]),
                "units_sold": int(row["quantity"]),
                "order_value": round(
                    float(row["revenue"]),
                    2
                )
            })

    # Aggregated lead sources.

    lead_sources = {}

    if not leads.empty and "source" in leads.columns:

        lead_sources = {
            str(key): int(value)
            for key, value in (
                leads["source"]
                .fillna("Unknown")
                .astype(str)
                .value_counts()
                .items()
            )
        }

    # Aggregated payment types.

    payment_types = {}

    if (
        not payments.empty
        and "payment_type" in payments.columns
    ):

        payment_types = {
            str(key): round(float(value), 2)
            for key, value in (
                payments.groupby(
                    "payment_type",
                    dropna=False
                )["amount"]
                .sum()
                .items()
            )
        }

    return {
        "business_overview": {
            "total_customers": len(customers),
            "total_leads": len(leads),
            "total_orders": len(orders),
            "completed_orders": len(completed),
            "processing_orders": len(processing),
            "cancelled_orders": len(cancelled)
        },

        "lead_analysis": {
            "converted_leads": lead_metrics["converted"],
            "lost_leads": lead_metrics["lost"],
            "pending_leads": lead_metrics["pending"],
            "new_leads": lead_metrics["new"],
            "conversion_rate_percent": round(
                lead_metrics["conversion_rate"],
                2
            ),
            "lead_sources": lead_sources
        },

        "sales_and_payments": {
            "actual_payments_received": round(
                metrics["payment_received"],
                2
            ),
            "completed_order_value": round(
                metrics["completed_order_value"],
                2
            ),
            "processing_sales_value": round(
                metrics["processing_value"],
                2
            ),
            "payment_type_totals": payment_types
        },

        "product_performance": product_summary,

        "employee_performance": employee_summary
    }


# ==================================================
# CHART HELPER
# ==================================================

def display_chart(fig):

    chart_theme = get_chart_theme()

    fig.update_layout(
        template=chart_theme["template"],
        margin=dict(l=20, r=20, t=55, b=25),
        font=dict(
            family="Arial",
            size=12
        ),
        title=dict(
            font=dict(size=17)
        ),
        legend_title_text=""
    )

    fig.update_xaxes(
        showgrid=False,
        zeroline=False
    )

    fig.update_yaxes(
        showgrid=True,
        gridcolor=chart_theme["gridcolor"],
        zeroline=False
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )


# ==================================================
# MAIN SALES ANALYTICS
# ==================================================

def sales_analytics():

    require_role(["Admin"])

    st.title("Sales Analytics")

    st.caption(
        "Business intelligence, sales performance, lead conversion "
        "and employee analysis."
    )

    (
        customers,
        leads,
        orders,
        order_items,
        employees,
        payments
    ) = load_analytics_data()

    metrics = calculate_business_metrics(
        customers,
        leads,
        orders,
        order_items,
        payments
    )

    completed = metrics["completed"]
    processing = metrics["processing"]
    cancelled = metrics["cancelled"]
    completed_items = metrics["completed_items"]

    total_customers = len(customers)
    total_leads = len(leads)
    total_orders = len(orders)

    total_revenue = metrics["payment_received"]
    completed_order_value = metrics["completed_order_value"]
    pending_value = metrics["processing_value"]

    lead_metrics = metrics["lead_metrics"]

    converted = lead_metrics["converted"]
    lost = lead_metrics["lost"]
    pending_leads = lead_metrics["pending"]
    new_leads = lead_metrics["new"]
    conversion_rate = lead_metrics["conversion_rate"]

    # ==================================================
    # TOP BUSINESS METRICS
    # ==================================================

    st.subheader("Business Overview")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total Customers",
        f"{total_customers:,}"
    )

    col2.metric(
        "Total Leads",
        f"{total_leads:,}"
    )

    col3.metric(
        "Total Orders",
        f"{total_orders:,}"
    )

    col4.metric(
        "Payments Received",
        f"Rs. {total_revenue:,.2f}"
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "New Leads",
        f"{new_leads:,}"
    )

    col2.metric(
        "Conversion Rate",
        f"{conversion_rate:.1f}%"
    )

    col3.metric(
        "Processing Sales Value",
        f"Rs. {pending_value:,.2f}"
    )

    col4.metric(
        "Completed Order Value",
        f"Rs. {completed_order_value:,.2f}"
    )

    st.caption(
        "Payments Received means actual recorded payments, including "
        "installment advances and installments. Completed Order Value "
        "is the full value of completed orders."
    )

    st.divider()

    # ==================================================
    # ANALYTICS TABS
    # ==================================================

    (
        overview_tab,
        leads_tab,
        sales_tab,
        performance_tab,
        ai_tab
    ) = st.tabs([
        "Business Overview",
        "Lead Analytics",
        "Sales & Payments",
        "Performance",
        "AI Business Report"
    ])

    # ==================================================
    # BUSINESS OVERVIEW TAB
    # ==================================================

    with overview_tab:

        st.subheader("Order Status Overview")

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Completed Orders",
            f"{len(completed):,}"
        )

        col2.metric(
            "Processing Orders",
            f"{len(processing):,}"
        )

        col3.metric(
            "Cancelled Orders",
            f"{len(cancelled):,}"
        )

        if total_orders > 0:

            order_status_data = get_status_counts(
                orders,
                "order_status"
            )

            order_status_data = order_status_data.rename(
                columns={"Total": "Orders"}
            )

            fig = px.pie(
                order_status_data,
                names="order_status",
                values="Orders",
                hole=0.58,
                title="Order Status Distribution"
            )

            display_chart(fig)

        else:

            st.info("No orders available yet.")

        st.divider()

        st.subheader("Payment Status Overview")

        if total_orders > 0:

            payment_data = get_status_counts(
                orders,
                "payment_status"
            )

            payment_data = payment_data.rename(
                columns={"Total": "Orders"}
            )

            fig = px.bar(
                payment_data,
                x="payment_status",
                y="Orders",
                text="Orders",
                title="Payment Status Distribution"
            )

            display_chart(fig)

        else:

            st.info("No payment records available.")

        st.divider()

        st.subheader("Actual Payment Collection")

        if not payments.empty:

            payment_summary = (
                payments
                .groupby(
                    "payment_type",
                    dropna=False
                )["amount"]
                .sum()
                .reset_index()
            )

            payment_summary["payment_type"] = (
                payment_summary["payment_type"]
                .fillna("Unknown")
            )

            fig = px.pie(
                payment_summary,
                names="payment_type",
                values="amount",
                hole=0.58,
                title="Payments Received by Payment Type"
            )

            display_chart(fig)

        else:

            st.info(
                "No payment transactions have been recorded yet."
            )

    # ==================================================
    # LEAD ANALYTICS TAB
    # ==================================================

    with leads_tab:

        st.subheader("Lead Conversion Performance")

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Total Leads", f"{total_leads:,}")
        col2.metric("Converted Leads", f"{converted:,}")
        col3.metric("Lost Leads", f"{lost:,}")
        col4.metric("Pending Leads", f"{pending_leads:,}")

        st.metric(
            "Overall Conversion Rate",
            f"{conversion_rate:.1f}%"
        )

        st.caption(
            "Conversion rate = Converted Leads / Total Leads × 100."
        )

        st.divider()

        if total_leads > 0:

            col1, col2 = st.columns(2)

            with col1:

                status_data = get_status_counts(
                    leads,
                    "status"
                )

                status_data = status_data.rename(
                    columns={"Total": "Leads"}
                )

                fig = px.pie(
                    status_data,
                    names="status",
                    values="Leads",
                    hole=0.58,
                    title="Lead Status Distribution"
                )

                display_chart(fig)

            with col2:

                if "source" in leads.columns:

                    source_data = get_status_counts(
                        leads,
                        "source"
                    )

                    source_data = source_data.rename(
                        columns={"Total": "Leads"}
                    )

                    fig = px.bar(
                        source_data,
                        x="source",
                        y="Leads",
                        text="Leads",
                        title="Leads by Source"
                    )

                    display_chart(fig)

                else:

                    st.info(
                        "Lead source information is unavailable."
                    )

        else:

            st.info("Add leads to view lead analytics.")

    # ==================================================
    # SALES & PAYMENTS TAB
    # ==================================================

    with sales_tab:

        st.subheader("Product Sales Performance")

        if not completed_items.empty:

            product_sales = (
                completed_items
                .groupby("product_name", dropna=False)
                .agg(
                    Quantity_Sold=("quantity", "sum"),
                    Revenue=("subtotal", "sum")
                )
                .reset_index()
            )

            product_sales = sort_dataframe_by_name(
                product_sales,
                "product_name"
            )

            display_products = add_serial_number(
                product_sales
            )

            st.dataframe(
                display_products,
                use_container_width=True,
                hide_index=True
            )

            chart_product_sales = product_sales.sort_values(
                "Revenue",
                ascending=False
            )

            fig = px.bar(
                chart_product_sales,
                x="product_name",
                y="Revenue",
                text="Revenue",
                title="Completed Order Value by Product",
                labels={
                    "product_name": "Product",
                    "Revenue": "Order Value (Rs.)"
                }
            )

            display_chart(fig)

            st.download_button(
                "Download Product Sales CSV",
                data=display_products.to_csv(
                    index=False
                ).encode("utf-8"),
                file_name="Product_Sales_Report.csv",
                mime="text/csv"
            )

        else:

            st.info(
                "No completed product sales available yet."
            )

        st.divider()

        st.subheader("Actual Monthly Payment Collection")

        if not payments.empty:

            monthly_data = payments.copy()

            monthly_data["payment_datetime"] = pd.to_datetime(
                monthly_data["payment_datetime"],
                errors="coerce"
            )

            monthly_data = monthly_data.dropna(
                subset=["payment_datetime"]
            )

            if not monthly_data.empty:

                monthly_data["Month"] = (
                    monthly_data["payment_datetime"]
                    .dt.to_period("M")
                    .astype(str)
                )

                monthly_payments = (
                    monthly_data
                    .groupby("Month")["amount"]
                    .sum()
                    .reset_index()
                    .sort_values("Month")
                )

                fig = px.line(
                    monthly_payments,
                    x="Month",
                    y="amount",
                    markers=True,
                    title="Monthly Actual Payments Received",
                    labels={
                        "Month": "Month",
                        "amount": "Payments Received (Rs.)"
                    }
                )

                display_chart(fig)

                st.download_button(
                    "Download Monthly Payment CSV",
                    data=monthly_payments.to_csv(
                        index=False
                    ).encode("utf-8"),
                    file_name="Monthly_Payment_Report.csv",
                    mime="text/csv"
                )

            else:

                st.info(
                    "Valid payment dates are not available."
                )

        else:

            st.info(
                "No payment transactions available yet."
            )

    # ==================================================
    # PERFORMANCE TAB
    # ==================================================

    with performance_tab:

        st.subheader("Employee Sales Performance")

        employee_sales = metrics["employee_sales"]

        if not employee_sales.empty:

            employee_sales = sort_dataframe_by_name(
                employee_sales,
                "employee_name"
            )

            display_employees = add_serial_number(
                employee_sales
            )

            st.dataframe(
                display_employees,
                use_container_width=True,
                hide_index=True
            )

            chart_employee_sales = employee_sales.sort_values(
                "revenue",
                ascending=False
            )

            fig = px.bar(
                chart_employee_sales,
                x="employee_name",
                y="revenue",
                text="revenue",
                title="Employee-wise Completed Order Value",
                labels={
                    "employee_name": "Employee",
                    "revenue": "Order Value (Rs.)"
                }
            )

            display_chart(fig)

            st.download_button(
                "Download Employee Performance CSV",
                data=display_employees.to_csv(
                    index=False
                ).encode("utf-8"),
                file_name="Employee_Performance_Report.csv",
                mime="text/csv"
            )

        else:

            st.info(
                "No employee-assigned completed orders available yet."
            )

    # ==================================================
    # AI BUSINESS REPORT TAB
    # ==================================================

    with ai_tab:

        st.subheader("AI Business Insights")

        st.caption(
            "Generate a business report using summarized CRM business data."
        )

        st.info(
            "Customer identities, contact details and employee names "
            "are not sent to Gemini."
        )

        if st.button(
            "Generate Business Report",
            type="primary",
            use_container_width=True
        ):

            report = None
            report_type = "Local CRM Backup Report"

            if API_KEY:

                try:

                    with st.spinner(
                        "Analyzing summarized CRM business data..."
                    ):

                        ai_summary = build_ai_summary(
                            customers,
                            leads,
                            orders,
                            order_items,
                            employees,
                            payments
                        )

                        summary_json = json.dumps(
                            ai_summary,
                            indent=2,
                            ensure_ascii=False
                        )

                        ai_prompt = f"""
You are a professional enterprise CRM business analyst.

Analyze the following summarized CRM business information.

The data contains aggregated business metrics only.
It does not contain customer identities, contact details,
employee names, employee IDs or private customer records.

CRM BUSINESS SUMMARY:

{summary_json}

IMPORTANT BUSINESS RULES:

- Actual Payments Received means the sum of recorded payment transactions.
- This includes full payments, installment advances and installment payments.
- Completed Order Value represents the full value of completed orders.
- Processing Sales Value is not actual received revenue.
- Cancelled orders must not be included in completed order value.
- Product performance represents completed order item values.
- Employee performance represents completed order values.
- Do not treat completed order value as actual money collected.
- Do not invent figures or missing records.
- Do not attempt to identify customers or employees.
- If data is missing, clearly state that it is unavailable.

Generate a professional report with these sections:

1. Overall Business Overview
2. Customer Analysis
3. Lead Analysis
4. Lead Conversion Performance
5. Sales and Revenue Analysis
6. Payment Collection Analysis
7. Product Performance
8. Employee Sales Performance
9. Business Strengths
10. Areas Requiring Improvement
11. Five Practical Business Recommendations

Use only the supplied summarized CRM data.
Do not invent figures or records.
Keep the report professional and easy to understand.
"""

                        client = genai.Client(
                            api_key=API_KEY
                        )

                        report = generate_business_report(
                            client,
                            ai_prompt
                        )

                        if report:
                            report_type = "Gemini AI Report"

                except Exception as error:

                    st.warning(
                        "Gemini AI is temporarily unavailable. "
                        "The local backup report will be generated."
                    )

                    st.caption(str(error)[:300])

            else:

                st.warning(
                    "Gemini API key not found. "
                    "The local backup report will be generated."
                )

            # AUTOMATIC LOCAL BACKUP

            if not report:

                try:

                    report = build_fallback_report(
                        customers,
                        leads,
                        orders,
                        order_items,
                        employees,
                        payments
                    )

                except Exception as error:

                    st.error(
                        f"Backup report error: {error}"
                    )

                    return

            # DISPLAY REPORT

            if report:

                if report_type == "Gemini AI Report":

                    st.success(
                        "Gemini AI business report generated successfully."
                    )

                else:

                    st.info(
                        "Local CRM backup report generated. "
                        "This report uses Python calculations, not Gemini AI."
                    )

                st.divider()

                st.subheader(report_type)

                st.markdown(report)

                st.download_button(
                    label="Download Business Report",
                    data=report,
                    file_name="CRM_Business_Report.md",
                    mime="text/markdown",
                    use_container_width=True
                )
