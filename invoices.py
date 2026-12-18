import streamlit as st
import pandas as pd

from auth import require_role

from database import (
    get_orders,
    create_invoice,
    get_invoices,
    get_invoice_details
)

from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm

from xml.sax.saxutils import escape
from io import BytesIO


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def sort_by_name(data, index):
    return sorted(
        data,
        key=lambda item: str(item[index] or "").casefold()
    )


def add_serial_number(dataframe):
    result = dataframe.copy()
    result.insert(0, "S.No", range(1, len(result) + 1))
    return result


def format_amount(value):
    try:
        return f"Rs. {float(value or 0):,.2f}"
    except (ValueError, TypeError):
        return "Rs. 0.00"


def show_amount_card(label, value, note=""):

    amount_text = escape(str(value))

    st.html(
        f"""
        <div style="
            background: linear-gradient(145deg, #182943, #142238);
            border: 1px solid #2B4262;
            border-radius: 12px;
            padding: 17px 16px;
            min-height: 112px;
            width: 100%;
            box-sizing: border-box;
            overflow: visible;
        ">
            <div style="
                color: #AFC0D8;
                font-size: 11px;
                font-weight: 700;
                margin-bottom: 13px;
            ">
                {escape(str(label))}
            </div>

            <div style="
                color: #FFFFFF;
                font-size: clamp(16px, 1.5vw, 23px);
                font-weight: 800;
                line-height: 1.5;
                overflow-wrap: anywhere;
                word-break: normal;
                white-space: normal;
            ">
                {amount_text}
            </div>

            <div style="
                color: #879BB7;
                font-size: 10px;
                margin-top: 6px;
            ">
                {escape(str(note))}
            </div>
        </div>
        """
    )


# ==========================================
# GENERATE PDF INVOICE
# ==========================================

def generate_invoice_pdf(invoice, items):

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm
    )

    styles = getSampleStyleSheet()
    elements = []

    invoice_number = invoice[0]
    invoice_date = invoice[1]
    total_amount = float(invoice[2] or 0)
    order_id = invoice[3]
    payment_status = invoice[4]
    order_status = invoice[5]

    customer_name = invoice[6] or "N/A"
    customer_email = invoice[7] or "N/A"
    customer_phone = invoice[8] or "N/A"
    customer_company = invoice[9] or "N/A"

    # INVOICE HEADER

    elements.append(
        Paragraph("AI CRM", styles["Title"])
    )

    elements.append(
        Paragraph("SALES INVOICE", styles["Heading2"])
    )

    elements.append(Spacer(1, 12))

    # INVOICE INFORMATION

    invoice_info = [
        ["Invoice Number", escape(str(invoice_number))],
        ["Invoice Date", escape(str(invoice_date))],
        ["Order ID", escape(str(order_id))]
    ]

    info_table = Table(
        invoice_info,
        colWidths=[45 * mm, 125 * mm]
    )

    info_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF0F6")),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#243B53")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5DDE5")),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    elements.append(info_table)
    elements.append(Spacer(1, 20))

    # CUSTOMER INFORMATION

    elements.append(
        Paragraph("CUSTOMER INFORMATION", styles["Heading2"])
    )

    customer_info = [
        ["Customer Name", escape(str(customer_name))],
        ["Email", escape(str(customer_email))],
        ["Phone", escape(str(customer_phone))],
        ["Company", escape(str(customer_company))]
    ]

    customer_table = Table(
        customer_info,
        colWidths=[45 * mm, 125 * mm]
    )

    customer_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF0F6")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5DDE5")),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    elements.append(customer_table)
    elements.append(Spacer(1, 20))

    # PRODUCT TABLE

    elements.append(
        Paragraph("ORDER DETAILS", styles["Heading2"])
    )

    table_data = [
        ["Product", "Quantity", "Unit Price", "Subtotal"]
    ]

    sorted_items = sorted(
        items,
        key=lambda item: str(item[0] or "").casefold()
    )

    for item in sorted_items:

        product_name, quantity, unit_price, subtotal = item

        table_data.append([
            Paragraph(
                escape(str(product_name)),
                styles["Normal"]
            ),
            str(quantity),
            format_amount(unit_price),
            format_amount(subtotal)
        ])

    product_table = Table(
        table_data,
        colWidths=[65 * mm, 25 * mm, 40 * mm, 40 * mm],
        repeatRows=1
    )

    product_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B53")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5DDE5")),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 7)
    ]))

    elements.append(product_table)
    elements.append(Spacer(1, 20))

    # TOTAL AND STATUS

    summary_data = [
        ["Total Amount", format_amount(total_amount)],
        ["Payment Status", escape(str(payment_status))],
        ["Order Status", escape(str(order_status))]
    ]

    summary_table = Table(
        summary_data,
        colWidths=[55 * mm, 115 * mm]
    )

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF0F6")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, 0), "Helvetica-Bold"),
        ("TEXTCOLOR", (1, 0), (1, 0), colors.HexColor("#1F4E78")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5DDE5")),
        ("PADDING", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    elements.append(summary_table)
    elements.append(Spacer(1, 30))

    elements.append(
        Paragraph(
            "Thank you for your business.",
            styles["Italic"]
        )
    )

    doc.build(elements)

    buffer.seek(0)

    return buffer.getvalue()


# ==========================================
# INVOICE MANAGEMENT - ADMIN & EMPLOYEE
# ==========================================

def invoice_management():

    require_role(["Admin", "Employee"])

    user_role = st.session_state.get("role")

    st.title("Payments & Invoices")

    st.caption(
        "Generate invoices, review billing records and download PDF documents."
    )

    menu = st.selectbox(
        "Invoice Management",
        [
            "Generate Invoice",
            "View Invoices",
            "Download Invoice"
        ],
        key="invoice_management_menu"
    )

    # Database filters invoices according to logged-in user.
    # Admin receives all invoices.
    # Employee receives only their own invoices.

    invoices = get_invoices()

    # ==========================================
    # INVOICE OVERVIEW
    # ==========================================

    total_invoices = len(invoices) if invoices else 0

    total_invoice_value = (
        sum(float(invoice[5] or 0) for invoice in invoices)
        if invoices else 0
    )

    paid_invoices = (
        sum(1 for invoice in invoices if invoice[6] == "Paid")
        if invoices else 0
    )

    pending_invoices = (
        sum(1 for invoice in invoices if invoice[6] == "Pending")
        if invoices else 0
    )

    st.subheader("Invoice Overview")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Total Invoices",
            f"{total_invoices:,}"
        )

    with col2:
        show_amount_card(
            "Invoice Value",
            format_amount(total_invoice_value),
            "Total invoice value"
        )

    with col3:
        st.metric(
            "Paid Invoices",
            f"{paid_invoices:,}"
        )

    with col4:
        st.metric(
            "Pending Invoices",
            f"{pending_invoices:,}"
        )

    st.divider()

    # ==========================================
    # GENERATE INVOICE
    # ==========================================

    if menu == "Generate Invoice":

        st.subheader("Generate New Invoice")

        st.caption(
            "Create an invoice for an eligible order."
        )

        # get_orders() already filters Employee orders.

        orders = get_orders()

        available_orders = [
            order for order in orders
            if order[5] != "Cancelled"
        ]

        available_orders = sorted(
            available_orders,
            key=lambda order: (
                str(order[1] or "").casefold(),
                int(order[0])
            )
        )

        if not available_orders:

            st.info(
                "No eligible orders available for invoicing."
            )

        else:

            order_options = {
                (
                    f"{order[1]} - Order #{order[0]} - "
                    f"{format_amount(order[3])}"
                ): order[0]
                for order in available_orders
            }

            selected_order = st.selectbox(
                "Select Order",
                list(order_options.keys()),
                key="generate_invoice_order"
            )

            order_id = order_options[selected_order]

            selected_data = next(
                order for order in available_orders
                if order[0] == order_id
            )

            st.markdown("#### Selected Order Summary")

            col1, col2, col3 = st.columns(3)

            with col1:
                st.metric(
                    "Order ID",
                    str(order_id)
                )

            with col2:
                st.metric(
                    "Customer",
                    str(selected_data[1])
                )

            with col3:
                show_amount_card(
                    "Order Amount",
                    format_amount(selected_data[3]),
                    "Selected order value"
                )

            if st.button(
                "Generate Invoice",
                type="primary",
                use_container_width=True
            ):

                success, message, invoice_number = create_invoice(order_id)

                if success:

                    st.success(
                        f"{message} Invoice Number: {invoice_number}"
                    )

                    st.rerun()

                else:
                    st.warning(message)

    # ==========================================
    # VIEW INVOICES
    # ==========================================

    elif menu == "View Invoices":

        st.subheader("Invoice Directory")

        if invoices:

            df = pd.DataFrame(
                invoices,
                columns=[
                    "ID",
                    "Invoice Number",
                    "Order ID",
                    "Customer",
                    "Invoice Date",
                    "Total Amount",
                    "Payment Status"
                ]
            )

            # SEARCH AND FILTER

            col1, col2 = st.columns(2)

            with col1:

                search_keyword = st.text_input(
                    "Search Invoice",
                    placeholder="Invoice number or customer"
                )

            with col2:

                payment_filter = st.selectbox(
                    "Payment Status",
                    [
                        "All",
                        "Paid",
                        "Pending",
                        "Partial"
                    ]
                )

            filtered_df = df.copy()

            if search_keyword.strip():

                keyword = search_keyword.strip()

                mask = (
                    filtered_df["Invoice Number"].astype(str).str.contains(
                        keyword,
                        case=False,
                        na=False,
                        regex=False
                    )
                    |
                    filtered_df["Customer"].astype(str).str.contains(
                        keyword,
                        case=False,
                        na=False,
                        regex=False
                    )
                )

                filtered_df = filtered_df[mask]

            if payment_filter != "All":

                filtered_df = filtered_df[
                    filtered_df["Payment Status"] == payment_filter
                ]

            filtered_df = filtered_df.sort_values(
                by=["Customer", "Invoice Number"],
                key=lambda col: (
                    col.astype(str).str.casefold()
                    if col.name == "Customer"
                    else col
                ),
                ascending=True
            ).reset_index(drop=True)

            st.metric(
                "Displayed Invoices",
                len(filtered_df)
            )

            # Keep original numeric values for CSV
            csv_df = add_serial_number(filtered_df)

            # Format amounts only for on-screen display
            display_df = csv_df.copy()

            display_df["Total Amount"] = (
                display_df["Total Amount"].apply(format_amount)
            )

            st.dataframe(
                display_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Total Amount": st.column_config.TextColumn(
                        "Total Amount",
                        width="large"
                    ),
                    "Invoice Number": st.column_config.TextColumn(
                        "Invoice Number",
                        width="medium"
                    ),
                    "Customer": st.column_config.TextColumn(
                        "Customer",
                        width="large"
                    )
                }
            )

            st.download_button(
                "Download Invoice Records CSV",
                data=csv_df.to_csv(index=False).encode("utf-8"),
                file_name="invoice_records.csv",
                mime="text/csv"
            )

        else:

            st.info("No invoices generated yet.")

    # ==========================================
    # DOWNLOAD INVOICE
    # ==========================================

    elif menu == "Download Invoice":

        st.subheader("Download Invoice PDF")

        st.caption(
            "Select an invoice to prepare its printable PDF document."
        )

        if not invoices:

            st.info(
                "Please generate an invoice first."
            )

        else:

            sorted_invoices = sorted(
                invoices,
                key=lambda invoice: (
                    str(invoice[3] or "").casefold(),
                    str(invoice[1] or "").casefold()
                )
            )

            invoice_options = {
                f"{invoice[3]} - {invoice[1]}": invoice[1]
                for invoice in sorted_invoices
            }

            selected_invoice = st.selectbox(
                "Select Invoice",
                list(invoice_options.keys()),
                key="download_selected_invoice"
            )

            invoice_number = invoice_options[selected_invoice]

            if st.button(
                "Prepare Invoice PDF",
                type="primary",
                use_container_width=True
            ):

                invoice, items = get_invoice_details(invoice_number)

                if invoice:

                    pdf_data = generate_invoice_pdf(
                        invoice,
                        items
                    )

                    st.session_state["prepared_invoice_pdf"] = pdf_data

                    st.session_state["prepared_invoice_number"] = (
                        invoice_number
                    )

                    st.success(
                        "Invoice PDF prepared successfully."
                    )

                else:

                    st.error("Invoice not found.")

            if (
                st.session_state.get("prepared_invoice_pdf")
                and st.session_state.get("prepared_invoice_number") == invoice_number
            ):

                st.download_button(
                    label="Download Invoice PDF",
                    data=st.session_state["prepared_invoice_pdf"],
                    file_name=f"{invoice_number}.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True
                )