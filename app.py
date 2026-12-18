
import streamlit as st
import pandas as pd
import plotly.express as px
from html import escape

from customers import customer_management
from leads import lead_management
from analytics import sales_analytics
from ai_assistant import ai_assistant
from products import product_management
from orders import order_management
from invoices import invoice_management
from employees import employee_management

from database import (
    create_tables,
    get_crm_data,
    get_dashboard_stats,
    get_inventory_insights
)

from auth import (
    create_users_table,
    login_page,
    logout_user,
    employee_account_management,
    require_role
)


# ==================================================
# PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="AI CRM | Enterprise",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================================================
# PREMIUM ENTERPRISE DESIGN SYSTEM
# ==================================================

st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {
    --bg: #0B1120;
    --sidebar: #101A2D;
    --card: #152238;
    --card-hover: #1B2B45;
    --border: #263B59;

    --blue: #4F8CFF;
    --purple: #9B7BFF;
    --teal: #20C9B5;
    --orange: #FFAD5C;
    --pink: #F472B6;
    --green: #35D39A;
    --red: #FB7185;

    --white: #F8FAFF;
    --muted: #9AAAC1;
}

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp,
[data-testid="stAppViewContainer"] {
    background: var(--bg);
    color: var(--white);
}

[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    max-width: 1650px;
    padding: 1.8rem 2.3rem 3rem;
}

/* GLOBAL TYPOGRAPHY */

h1, h2, h3, h4, p, label {
    font-family: 'Inter', sans-serif;
    color: var(--white);
}

h1 {
    font-size: 29px;
    font-weight: 800;
    letter-spacing: -0.8px;
}

h2 {
    font-size: 22px;
    font-weight: 700;
}

h3 {
    font-size: 17px;
    font-weight: 700;
}

[data-testid="stCaptionContainer"] {
    color: var(--muted);
}

/* SIDEBAR */

[data-testid="stSidebar"] {
    background: var(--sidebar);
    border-right: 1px solid #243653;
}

[data-testid="stSidebar"] > div:first-child {
    background: var(--sidebar);
}

[data-testid="stSidebar"] * {
    color: #DCE6F5;
}

[data-testid="stSidebar"] hr {
    border-color: #263B59;
}

[data-testid="stSidebar"] h1 {
    color: #FFFFFF;
    font-size: 22px;
    font-weight: 800;
}

/* BRAND */

.brand-wrapper {
    padding: 12px 5px 17px;
}

.brand-logo {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 43px;
    height: 43px;
    border-radius: 13px;
    background: linear-gradient(135deg, #438BFF, #926BFF);
    color: white;
    font-size: 22px;
    font-weight: 800;
    box-shadow: 0 5px 20px rgba(79,140,255,0.25);
    margin-bottom: 12px;
}

.brand-title {
    color: #FFFFFF;
    font-size: 25px;
    font-weight: 800;
    letter-spacing: -1px;
}

.brand-subtitle {
    color: #8298B8;
    font-size: 9px;
    letter-spacing: 2.2px;
    margin-top: 5px;
}

/* PROFILE CARD */

.user-card {
    background: linear-gradient(135deg, #1B2B45, #18243A);
    border: 1px solid #304969;
    border-radius: 13px;
    padding: 15px;
    margin: 13px 0 17px;
}

.user-avatar {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 38px;
    height: 38px;
    border-radius: 11px;
    background: linear-gradient(135deg, #438BFF, #926BFF);
    color: white;
    font-size: 17px;
    font-weight: 800;
    margin-bottom: 10px;
}

.user-name {
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 700;
}

.user-role {
    color: #65B9FF;
    font-size: 11px;
    font-weight: 600;
    margin-top: 5px;
}

.user-handle {
    color: #91A4C0;
    font-size: 11px;
    margin-top: 5px;
}

/* NAVIGATION */

[data-testid="stSidebar"] [role="radiogroup"] {
    gap: 7px;
}

[data-testid="stSidebar"] [role="radiogroup"] label {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 10px 12px;
    transition: all 0.2s ease;
}

[data-testid="stSidebar"] [role="radiogroup"] label:hover {
    background: #1B2B45;
    border-color: #304969;
}

[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
    background: linear-gradient(90deg, #214B80, #263D68);
    border: 1px solid #3D75B9;
}

[data-testid="stSidebar"] [role="radiogroup"] label p {
    color: #C8D6E9;
    font-size: 13px;
    font-weight: 600;
}

[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
    color: #FFFFFF;
}

/* SIDEBAR SECTION */

.sidebar-section {
    color: #7892B4;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1.8px;
    margin: 17px 0 9px;
}

/* HERO */

.hero-box {
    position: relative;
    overflow: hidden;
    background: linear-gradient(
        115deg,
        #17345A 0%,
        #253D70 52%,
        #493B83 100%
    );
    border: 1px solid #45629B;
    border-radius: 17px;
    padding: 30px 32px;
    margin-bottom: 23px;
    box-shadow: 0 12px 35px rgba(0,0,0,0.18);
}

.hero-box:after {
    content: "";
    position: absolute;
    width: 230px;
    height: 230px;
    right: -55px;
    top: -115px;
    border-radius: 50%;
    background: rgba(255,255,255,0.06);
    pointer-events: none;
}

.hero-eyebrow {
    color: #A9C9FF;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 2px;
    margin-bottom: 10px;
}

.hero-title {
    color: #FFFFFF;
    font-size: 27px;
    font-weight: 800;
    letter-spacing: -0.9px;
}

.hero-description {
    color: #C2D2EE;
    font-size: 13px;
    margin-top: 9px;
    max-width: 650px;
    line-height: 1.7;
}

/* SECTION HEADINGS */

.section-heading {
    color: #F4F7FF;
    font-size: 18px;
    font-weight: 750;
    margin-top: 21px;
    margin-bottom: 14px;
}

.section-subtitle {
    color: #8296B2;
    font-size: 11px;
    margin-top: -8px;
    margin-bottom: 14px;
}

/* KPI CARDS */

.kpi-card {
    position: relative;
    overflow: hidden;
    background: linear-gradient(145deg, #182943, #142238);
    border: 1px solid #2B4262;
    border-radius: 13px;
    padding: 19px;
    min-height: 137px;
    transition: all 0.2s ease;
    box-sizing: border-box;
    width: 100%;
}

.kpi-card:hover {
    background: linear-gradient(145deg, #203653, #192A43);
    transform: translateY(-3px);
    border-color: var(--accent);
    box-shadow: 0 8px 24px rgba(0,0,0,0.16);
}

.kpi-card:before {
    content: "";
    position: absolute;
    left: 0;
    top: 0;
    width: 4px;
    height: 100%;
    background: var(--accent);
}

.kpi-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}

.kpi-label {
    color: #AFC0D8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.3px;
}

.kpi-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 34px;
    height: 34px;
    min-width: 34px;
    border-radius: 10px;
    background: var(--icon-bg);
    color: var(--accent);
    font-size: 16px;
}

.kpi-value {
    color: #FFFFFF;
    font-size: 25px;
    font-weight: 800;
    letter-spacing: -0.8px;
    margin-top: 13px;
    overflow-wrap: anywhere;
}

.kpi-note {
    color: #879BB7;
    font-size: 10px;
    margin-top: 7px;
}

/* HTML CARDS */

[data-testid="stHtml"] {
    width: 100%;
}

/* METRICS */

[data-testid="stMetric"] {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 17px;
}

[data-testid="stMetricLabel"] {
    color: #AFC0D8;
}

[data-testid="stMetricValue"] {
    color: #FFFFFF;
    font-weight: 800;
}

/* BUTTONS */

.stButton > button,
.stFormSubmitButton > button {
    background: linear-gradient(135deg, #285A98, #315FA5);
    color: #FFFFFF;
    border: 1px solid #477FC2;
    border-radius: 9px;
    min-height: 41px;
    font-weight: 650;
    transition: all 0.2s ease;
}

.stButton > button:hover,
.stFormSubmitButton > button:hover {
    background: linear-gradient(135deg, #3674BA, #4779C4);
    border-color: #75A9F5;
    color: #FFFFFF;
    transform: translateY(-1px);
}

/* INPUTS */

.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
.stDateInput input,
.stTimeInput input {
    background: #142238;
    color: #FFFFFF;
    border: 1px solid #344D70;
    border-radius: 8px;
}

.stTextInput input:focus,
.stTextArea textarea:focus,
.stNumberInput input:focus {
    border-color: var(--blue);
    box-shadow: 0 0 0 1px var(--blue);
}

[data-baseweb="select"] > div {
    background: #142238;
    border-color: #344D70;
    border-radius: 8px;
    color: #FFFFFF;
}

/* DATA TABLES */

[data-testid="stDataFrame"],
[data-testid="stTable"] {
    background: #152238;
    border: 1px solid #2B4262;
    border-radius: 11px;
    overflow: hidden;
}

/* FORMS */

[data-testid="stForm"] {
    background: #152238;
    border: 1px solid #2B4262;
    border-radius: 13px;
    padding: 21px;
}

/* EXPANDERS */

[data-testid="stExpander"] {
    background: #152238;
    border: 1px solid #2B4262;
    border-radius: 10px;
}

/* TABS */

[data-testid="stTabs"] button {
    color: #AFC0D8;
    font-weight: 650;
}

[data-testid="stTabs"] button[aria-selected="true"] {
    color: #75AAFF;
}

/* CHARTS */

[data-testid="stPlotlyChart"] {
    background: #152238;
    border: 1px solid #2B4262;
    border-radius: 13px;
    padding: 10px;
}

/* CHECKBOX AND RADIO */

[data-testid="stCheckbox"] label,
[data-testid="stRadio"] label {
    color: #DCE6F5;
}

/* ALERTS */

[data-testid="stAlert"] {
    border-radius: 10px;
}

/* DIVIDERS */

hr {
    border-color: #263B59;
}

/* FOOTER */

footer {
    visibility: hidden;
}

/* RESPONSIVE */

@media (max-width: 768px) {

    .block-container {
        padding: 1rem 1rem 2rem;
    }

    .hero-box {
        padding: 22px;
    }

    .hero-title {
        font-size: 22px;
    }

    .kpi-value {
        font-size: 21px;
    }
}

</style>
""", unsafe_allow_html=True)


# ==================================================
# DATABASE INITIALIZATION
# ==================================================

create_tables()
create_users_table()


# ==================================================
# LOGIN
# ==================================================

if not st.session_state.get("logged_in", False):
    login_page()
    st.stop()


# ==================================================
# ROLE VALIDATION
# ==================================================

user_role = st.session_state.get("role", "")

if user_role not in ["Admin", "Employee"]:
    logout_user()
    st.error("Invalid user role. Please login again.")
    st.stop()


full_name = escape(str(st.session_state.get("full_name", "User")))
username = escape(str(st.session_state.get("username", "")))


# ==================================================
# SIDEBAR BRANDING
# ==================================================

st.sidebar.html("""
<div class="brand-wrapper">
    <div class="brand-logo">A</div>
    <div class="brand-title">AI CRM</div>
    <div class="brand-subtitle">ENTERPRISE MANAGEMENT</div>
</div>
""")

st.sidebar.divider()


# ==================================================
# USER PROFILE
# ==================================================

avatar_letter = full_name[:1].upper() if full_name else "U"

st.sidebar.html(
    f"""
    <div class="user-card">
        <div class="user-avatar">{avatar_letter}</div>
        <div class="user-name">{full_name}</div>
        <div class="user-role">{escape(user_role)} Account</div>
        <div class="user-handle">@{username}</div>
    </div>
    """
)


# ==================================================
# LOGOUT
# ==================================================

if st.sidebar.button("Logout", use_container_width=True):
    logout_user()
    st.rerun()


st.sidebar.divider()


# ==================================================
# NAVIGATION - WITHOUT EMOJIS
# ==================================================

if user_role == "Admin":

    navigation = {
        "Dashboard": "Dashboard",
        "Customers": "Customers",
        "Leads": "Leads",
        "Products": "Products",
        "Orders & Sales": "Orders & Sales",
        "Payments & Invoices": "Payments & Invoices",
        "Employee Management": "Employee Management",
        "Employee Accounts": "Employee Accounts",
        "Analytics": "Analytics",
        "AI Assistant": "AI Assistant"
    }

else:

    navigation = {
        "Dashboard": "Dashboard",
        "Customers": "Customers",
        "Leads": "Leads",
        "Orders & Sales": "Orders & Sales",
        "Payments & Invoices": "Payments & Invoices",
        "AI Assistant": "AI Assistant"
    }


st.sidebar.markdown(
    '<div class="sidebar-section">WORKSPACE</div>',
    unsafe_allow_html=True
)

selected_page = st.sidebar.radio(
    "Navigation",
    list(navigation.keys()),
    label_visibility="collapsed"
)

menu = navigation[selected_page]

st.sidebar.divider()

st.sidebar.markdown(
    '<div class="sidebar-section">SYSTEM INFORMATION</div>',
    unsafe_allow_html=True
)

st.sidebar.caption("AI CRM Enterprise Edition")
st.sidebar.caption("Version 2.0 | Premium UI")


# ==================================================
# KPI CARD FUNCTION
# ==================================================

def show_kpi(label, value, note="Business overview"):

    label_text = str(label).lower()

    if "customer" in label_text:
        accent = "#4F8CFF"
        icon = "♙"

    elif "lead" in label_text:
        accent = "#9B7BFF"
        icon = "◎"

    elif any(x in label_text for x in ["product", "stock", "inventory"]):
        accent = "#20C9B5"
        icon = "▦"

    elif any(x in label_text for x in ["order", "sales", "revenue"]):
        accent = "#FFAD5C"
        icon = "↗"

    else:
        accent = "#F472B6"
        icon = "✦"

    icon_bg = accent + "20"

    card_html = f"""
    <div class="kpi-card"
         style="--accent:{accent}; --icon-bg:{icon_bg};">

        <div class="kpi-top">
            <div class="kpi-label">{escape(str(label))}</div>
            <div class="kpi-icon">{icon}</div>
        </div>

        <div class="kpi-value">{escape(str(value))}</div>

        <div class="kpi-note">{escape(str(note))}</div>

    </div>
    """

    st.html(card_html)


# ==================================================
# DASHBOARD
# ==================================================

if menu == "Dashboard":

    require_role(["Admin", "Employee"])

    crm_data = get_crm_data()

    customers = crm_data["customers"]
    leads = crm_data["leads"]

    stats = get_dashboard_stats()

    inventory = (
        get_inventory_insights()
        if user_role == "Admin"
        else None
    )

    # HEADER

    st.html(
        f"""
        <div class="hero-box">
            <div class="hero-eyebrow">AI CRM / ENTERPRISE WORKSPACE</div>

            <div class="hero-title">
                Welcome Back, {full_name}!
            </div>

            <div class="hero-description">
                Your business command center is ready. Track sales performance,
                manage customer relationships, monitor operations and make
                smarter business decisions with AI-powered insights.
            </div>
        </div>
        """
    )

    st.caption("WORKSPACE  /  BUSINESS OVERVIEW")

    # BUSINESS OVERVIEW

    st.html(
        '<div class="section-heading">Business Overview</div>'
    )

    st.html(
        '<div class="section-subtitle">A quick snapshot of your CRM operations.</div>'
    )

    if user_role == "Admin":

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            show_kpi(
                "Total Customers",
                f"{stats.get('customers', 0):,}",
                "Registered customers"
            )

        with col2:
            show_kpi(
                "Total Leads",
                f"{stats.get('leads', 0):,}",
                "Business opportunities"
            )

        with col3:
            show_kpi(
                "Total Products",
                f"{stats.get('products', 0):,}",
                "Product records"
            )

        with col4:
            show_kpi(
                "Total Orders",
                f"{stats.get('orders', 0):,}",
                "Recorded orders"
            )

    else:

        col1, col2 = st.columns(2)

        with col1:
            show_kpi(
                "My Customers",
                f"{stats.get('customers', 0):,}",
                "Assigned customers"
            )

        with col2:
            show_kpi(
                "My Orders",
                f"{stats.get('orders', 0):,}",
                "My recorded orders"
            )

    st.write("")

    # SALES PERFORMANCE

    st.html(
        '<div class="section-heading">Sales Performance</div>'
    )

    st.html(
        '<div class="section-subtitle">Track completed sales and pending business activities.</div>'
    )

    revenue = stats.get("revenue", 0) or 0

    if user_role == "Admin":

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            show_kpi(
                "Completed Sales Value",
                f"Rs. {revenue:,.2f}",
                "Value of completed orders"
            )

        with col2:
            show_kpi(
                "Pending Orders",
                f"{stats.get('pending_orders', 0):,}",
                "Awaiting completion"
            )

        with col3:
            show_kpi(
                "Low Stock Products",
                f"{stats.get('low_stock', 0):,}",
                "Stock attention required"
            )

        with col4:
            show_kpi(
                "New Leads",
                f"{stats.get('new_leads', 0):,}",
                "New opportunities"
            )

    else:

        col1, col2 = st.columns(2)

        with col1:
            show_kpi(
                "My Completed Sales",
                f"Rs. {revenue:,.2f}",
                "Value of completed orders"
            )

        with col2:
            show_kpi(
                "Pending Orders",
                f"{stats.get('pending_orders', 0):,}",
                "Awaiting completion"
            )

    st.divider()

    # INVENTORY

    if user_role == "Admin":

        st.html(
            '<div class="section-heading">Inventory Insights</div>'
        )

        st.html(
            '<div class="section-subtitle">Monitor stock availability and product performance.</div>'
        )

        col1, col2, col3 = st.columns(3)

        with col1:
            show_kpi(
                "Total Stock Units",
                f"{inventory.get('total_stock_units', 0):,}",
                "Units in inventory"
            )

        with col2:
            show_kpi(
                "Low Stock Products",
                f"{inventory.get('low_stock', 0):,}",
                "Below stock threshold"
            )

        with col3:
            show_kpi(
                "Out of Stock",
                f"{inventory.get('out_of_stock', 0):,}",
                "Unavailable products"
            )

        st.write("")

        st.html(
            '<div class="section-heading">Best-Selling Products</div>'
        )

        best_sellers = inventory.get("best_sellers", [])

        if best_sellers:

            best_sellers_df = pd.DataFrame(
                best_sellers,
                columns=[
                    "Product Name",
                    "Units Sold",
                    "Total Sales"
                ]
            )

            best_sellers_df = best_sellers_df.sort_values(
                by="Units Sold",
                ascending=False
            ).reset_index(drop=True)

            best_sellers_df.insert(
                0,
                "S.No",
                range(1, len(best_sellers_df) + 1)
            )

            best_sellers_df["Total Sales"] = (
                best_sellers_df["Total Sales"].apply(
                    lambda value: f"Rs. {value:,.2f}"
                )
            )

            st.dataframe(
                best_sellers_df,
                use_container_width=True,
                hide_index=True
            )

        else:
            st.info("No completed product sales available yet.")

        st.divider()

    # CRM OVERVIEW CHART

    st.html(
        '<div class="section-heading">CRM Overview</div>'
    )

    st.html(
        '<div class="section-subtitle">Visual summary of your business records.</div>'
    )

    if user_role == "Admin":

        chart_data = pd.DataFrame({
            "Category": [
                "Customers",
                "Leads",
                "Products",
                "Orders"
            ],
            "Total": [
                stats.get("customers", 0),
                stats.get("leads", 0),
                stats.get("products", 0),
                stats.get("orders", 0)
            ]
        })

    else:

        chart_data = pd.DataFrame({
            "Category": [
                "Customers",
                "Orders"
            ],
            "Total": [
                stats.get("customers", 0),
                stats.get("orders", 0)
            ]
        })

    color_map = {
        "Customers": "#4F8CFF",
        "Leads": "#9B7BFF",
        "Products": "#20C9B5",
        "Orders": "#FFAD5C"
    }

    fig = px.bar(
        chart_data,
        x="Category",
        y="Total",
        color="Category",
        text="Total",
        color_discrete_map=color_map
    )

    fig.update_traces(
        textposition="outside",
        marker_line_width=0,
        textfont=dict(
            color="#EAF1FF",
            size=12
        )
    )

    fig.update_layout(
        height=380,
        showlegend=False,
        plot_bgcolor="#152238",
        paper_bgcolor="#152238",
        font=dict(
            family="Inter",
            color="#DCE6F5",
            size=12
        ),
        margin=dict(
            l=20,
            r=20,
            t=35,
            b=25
        ),
        xaxis_title="",
        yaxis_title="Total Records",
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            color="#AFC0D8"
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor="#2B4262",
            zeroline=False,
            color="#AFC0D8"
        )
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        config={"displayModeBar": False}
    )

    st.divider()

    # RECENT ACTIVITY

    st.html(
        '<div class="section-heading">Recent Activity</div>'
    )

    st.html(
        '<div class="section-subtitle">Latest customer and lead records.</div>'
    )

    if user_role == "Admin":
        col1, col2 = st.columns(2)
    else:
        col1 = st.container()
        col2 = None

    # RECENT CUSTOMERS

    with col1:

        st.markdown("#### Recent Customers")

        if customers:

            recent_customers = pd.DataFrame(
                customers,
                columns=[
                    "ID",
                    "Name",
                    "Email",
                    "Phone",
                    "Company"
                ]
            )

            recent_customers["ID"] = pd.to_numeric(
                recent_customers["ID"],
                errors="coerce"
            )

            recent_customers = (
                recent_customers
                .sort_values("ID", ascending=False)
                .head(5)
                .copy()
            )

            recent_customers.insert(
                0,
                "S.No",
                range(1, len(recent_customers) + 1)
            )

            recent_customers.drop(
                columns=["ID"],
                inplace=True
            )

            st.dataframe(
                recent_customers,
                use_container_width=True,
                hide_index=True
            )

        else:
            st.info("No customers available.")

    # RECENT LEADS

    if user_role == "Admin":

        with col2:

            st.markdown("#### Recent Leads")

            if leads:

                recent_leads = pd.DataFrame(
                    leads,
                    columns=[
                        "ID",
                        "Name",
                        "Email",
                        "Source",
                        "Status"
                    ]
                )

                recent_leads["ID"] = pd.to_numeric(
                    recent_leads["ID"],
                    errors="coerce"
                )

                recent_leads = (
                    recent_leads
                    .sort_values("ID", ascending=False)
                    .head(5)
                    .copy()
                )

                recent_leads.insert(
                    0,
                    "S.No",
                    range(1, len(recent_leads) + 1)
                )

                recent_leads.drop(
                    columns=["ID"],
                    inplace=True
                )

                st.dataframe(
                    recent_leads,
                    use_container_width=True,
                    hide_index=True
                )

            else:
                st.info("No leads available.")

    st.divider()

    st.caption(
        "AI CRM Enterprise Edition | Premium Business Management System"
    )


# ==================================================
# CUSTOMER MANAGEMENT
# ==================================================

elif menu == "Customers":

    require_role(["Admin", "Employee"])
    customer_management()


# ==================================================
# LEAD MANAGEMENT
# ==================================================

elif menu == "Leads":

    require_role(["Admin", "Employee"])
    lead_management()


# ==================================================
# PRODUCT MANAGEMENT
# ==================================================

elif menu == "Products":

    require_role(["Admin"])
    product_management()


# ==================================================
# ORDERS & SALES
# ==================================================

elif menu == "Orders & Sales":

    require_role(["Admin", "Employee"])
    order_management()


# ==================================================
# PAYMENTS & INVOICES
# ==================================================

elif menu == "Payments & Invoices":

    require_role(["Admin", "Employee"])
    invoice_management()


# ==================================================
# EMPLOYEE MANAGEMENT
# ==================================================

elif menu == "Employee Management":

    require_role(["Admin"])
    employee_management()


# ==================================================
# EMPLOYEE ACCOUNTS
# ==================================================

elif menu == "Employee Accounts":

    require_role(["Admin"])
    employee_account_management()


# ==================================================
# ANALYTICS
# ==================================================

elif menu == "Analytics":

    require_role(["Admin"])
    sales_analytics()


# ==================================================
# AI ASSISTANT
# ==================================================

elif menu == "AI Assistant":

    require_role(["Admin", "Employee"])
    ai_assistant()
