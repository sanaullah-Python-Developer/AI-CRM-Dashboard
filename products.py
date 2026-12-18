
import streamlit as st
import pandas as pd
import sqlite3

from html import escape
from st_keyup import st_keyup

from auth import require_role

from database import (
    add_product,
    get_products,
    update_product,
    connect_db,
    adjust_product_stock,
    get_stock_movements
)


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def sort_by_name(data, name_index=1):
    if not data:
        return []

    return sorted(
        data,
        key=lambda item: str(item[name_index] or "").strip().casefold()
    )


def sort_dataframe_by_name(dataframe, column="Product Name"):
    if dataframe.empty or column not in dataframe.columns:
        return dataframe.reset_index(drop=True)

    return (
        dataframe.sort_values(
            by=column,
            key=lambda col: (
                col.fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
            ),
            ascending=True,
            kind="stable"
        )
        .reset_index(drop=True)
    )


def format_amount(value):
    try:
        return f"Rs. {float(value or 0):,.2f}"
    except (ValueError, TypeError):
        return "Rs. 0.00"


def show_amount_card(label, value, note=""):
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
                white-space: normal;
            ">
                {escape(str(value))}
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


def show_product_dataframe(dataframe, key=None):
    display_df = dataframe.copy()

    if "Unit Price" in display_df.columns:
        display_df["Unit Price"] = (
            display_df["Unit Price"].apply(format_amount)
        )

    column_config = {
        "ID": st.column_config.NumberColumn(
            "Product ID",
            format="%d",
            width="small"
        ),
        "Unit Price": st.column_config.TextColumn(
            "Unit Price",
            width="large"
        ),
        "Product Name": st.column_config.TextColumn(
            "Product Name",
            width="large"
        ),
        "SKU": st.column_config.TextColumn(
            "SKU",
            width="medium"
        ),
        "Category": st.column_config.TextColumn(
            "Category",
            width="medium"
        ),
        "Stock Quantity": st.column_config.NumberColumn(
            "Stock Quantity",
            format="%d",
            width="medium"
        )
    }

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        column_config=column_config,
        key=key
    )


def get_product_dataframe(products):
    columns = [
        "ID",
        "Product Name",
        "SKU",
        "Category",
        "Unit Price",
        "Stock Quantity",
        "Created At"
    ]

    if not products:
        return pd.DataFrame(columns=columns)

    df = pd.DataFrame(
        products,
        columns=columns
    )

    df["Unit Price"] = pd.to_numeric(
        df["Unit Price"],
        errors="coerce"
    ).fillna(0)

    df["Stock Quantity"] = pd.to_numeric(
        df["Stock Quantity"],
        errors="coerce"
    ).fillna(0)

    return sort_dataframe_by_name(df)


def product_delete_dependencies(product_id):
    conn = connect_db()

    try:
        cursor = conn.cursor()
        dependencies = []

        cursor.execute("""
            SELECT COUNT(*)
            FROM order_items
            WHERE product_id = ?
        """, (product_id,))

        order_count = cursor.fetchone()[0]

        if order_count:
            dependencies.append(
                f"{order_count} order item record(s)"
            )

        cursor.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name = 'stock_movements'
        """)

        if cursor.fetchone():
            cursor.execute("""
                SELECT COUNT(*)
                FROM stock_movements
                WHERE product_id = ?
            """, (product_id,))

            movement_count = cursor.fetchone()[0]

            if movement_count:
                dependencies.append(
                    f"{movement_count} stock movement record(s)"
                )

        return dependencies

    finally:
        conn.close()


# ==========================================
# PRODUCT MANAGEMENT
# ==========================================

def product_management():

    require_role(["Admin"])

    st.title("📦 Product Management")

    st.caption(
        "Manage products, inventory levels and stock movements."
    )

    menu = st.selectbox(
        "Product Management",
        [
            "Add Product",
            "View Products",
            "Search Products",
            "Update Product",
            "Delete Product",
            "Stock Management",
            "Stock Movement History"
        ],
        key="product_management_menu"
    )

    # ==========================================
    # LOAD PRODUCTS
    # ==========================================

    try:
        products = get_products() or []

    except Exception as e:
        st.error(f"Unable to load products: {e}")
        return

    products = sort_by_name(products)
    products_df = get_product_dataframe(products)

    # ==========================================
    # PRODUCT OVERVIEW
    # ==========================================

    total_products = len(products_df)

    total_stock = (
        int(products_df["Stock Quantity"].sum())
        if not products_df.empty else 0
    )

    low_stock = (
        int(
            (
                (products_df["Stock Quantity"] <= 5)
                & (products_df["Stock Quantity"] >= 0)
            ).sum()
        )
        if not products_df.empty else 0
    )

    inventory_value = (
        float(
            (
                products_df["Unit Price"]
                * products_df["Stock Quantity"]
            ).sum()
        )
        if not products_df.empty else 0
    )

    st.subheader("Inventory Overview")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Total Products",
            f"{total_products:,}"
        )

    with col2:
        st.metric(
            "Total Stock Units",
            f"{total_stock:,}"
        )

    with col3:
        st.metric(
            "Low Stock Products",
            f"{low_stock:,}"
        )

    with col4:
        show_amount_card(
            "Inventory Value",
            format_amount(inventory_value),
            "Current stock value"
        )

    st.divider()

    # ==========================================
    # ADD PRODUCT
    # ==========================================

    if menu == "Add Product":

        st.subheader("Add New Product")

        st.caption(
            "Enter product information to add it to your inventory."
        )

        with st.form(
            "add_product_form",
            clear_on_submit=True
        ):

            col1, col2 = st.columns(2)

            with col1:

                name = st.text_input(
                    "Product Name",
                    placeholder="Enter product name"
                )

                sku = st.text_input(
                    "SKU",
                    placeholder="Enter unique SKU"
                )

                category = st.text_input(
                    "Category",
                    placeholder="Enter product category"
                )

            with col2:

                price = st.number_input(
                    "Unit Price (Rs.)",
                    min_value=0.0,
                    step=100.0,
                    format="%.2f"
                )

                stock = st.number_input(
                    "Initial Stock Quantity",
                    min_value=0,
                    step=1
                )

            submit = st.form_submit_button(
                "Add Product",
                type="primary",
                use_container_width=True
            )

            if submit:

                if not name.strip():
                    st.error("Product name is required.")

                elif price < 0 or stock < 0:
                    st.error(
                        "Price and stock cannot be negative."
                    )

                else:

                    try:

                        result = add_product(
                            name.strip(),
                            sku.strip() or None,
                            category.strip(),
                            float(price),
                            int(stock)
                        )

                        if result:
                            st.success(
                                "Product added successfully."
                            )
                            st.rerun()

                        else:
                            st.error(
                                "Product could not be added. "
                                "SKU may already exist."
                            )

                    except sqlite3.IntegrityError:
                        st.error(
                            "This SKU already exists. "
                            "Please use a unique SKU."
                        )

                    except Exception as e:
                        st.error(
                            f"Unable to add product: {e}"
                        )

    # ==========================================
    # VIEW PRODUCTS
    # ==========================================

    elif menu == "View Products":

        st.subheader("Product Directory")

        if not products_df.empty:

            # Actual Product ID retained.
            # No duplicate S.No column.

            show_product_dataframe(
                products_df,
                key="products_directory_table"
            )

            st.download_button(
                "📥 Download Product List",
                data=products_df.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name="products.csv",
                mime="text/csv",
                use_container_width=True
            )

        else:
            st.info(
                "No products found. Add your first product."
            )

    # ==========================================
    # SEARCH PRODUCTS - LIVE SEARCH
    # ==========================================

    elif menu == "Search Products":

        st.subheader("Search Products")

        if not products_df.empty:

            col1, col2 = st.columns([1, 2])

            with col1:

                search_by = st.selectbox(
                    "Search By",
                    [
                        "All Fields",
                        "Product Name",
                        "SKU",
                        "Category"
                    ],
                    key="product_search_by"
                )

            with col2:

                keyword = st_keyup(
                    "Search Keyword",
                    key="product_search_keyword",
                    debounce=250,
                    placeholder=(
                        "Start typing product name, SKU or category..."
                    )
                )

            keyword = str(keyword or "").strip()

            if keyword:

                if search_by == "All Fields":

                    search_columns = [
                        "Product Name",
                        "SKU",
                        "Category"
                    ]

                else:
                    search_columns = [search_by]

                mask = pd.Series(
                    False,
                    index=products_df.index
                )

                for column in search_columns:

                    mask = mask | products_df[column].astype(
                        str
                    ).str.contains(
                        keyword,
                        case=False,
                        na=False,
                        regex=False
                    )

                results = products_df[mask].copy()

                results = sort_dataframe_by_name(results)

                st.metric(
                    "Matching Products",
                    f"{len(results):,}"
                )

                if not results.empty:

                    # Actual Product ID retained.

                    show_product_dataframe(
                        results,
                        key="product_search_results"
                    )

                    st.download_button(
                        "📥 Download Search Results",
                        data=results.to_csv(
                            index=False
                        ).encode("utf-8-sig"),
                        file_name="product_search_results.csv",
                        mime="text/csv",
                        use_container_width=True
                    )

                else:
                    st.warning(
                        "No matching products found."
                    )

            else:
                st.info(
                    "Start typing to search products."
                )

        else:
            st.info("No products available.")

    # ==========================================
    # UPDATE PRODUCT
    # ==========================================

    elif menu == "Update Product":

        st.subheader("Update Product")

        st.caption(
            "Update product details. Use Stock Management "
            "to change inventory quantities."
        )

        if products:

            product_options = {
                f"{p[0]} - {p[1]}": p
                for p in products
            }

            selected = st.selectbox(
                "Select Product",
                list(product_options.keys()),
                key="update_product_select"
            )

            product = product_options[selected]

            with st.form(
                f"update_product_form_{product[0]}"
            ):

                col1, col2 = st.columns(2)

                with col1:

                    name = st.text_input(
                        "Product Name",
                        value=product[1] or "",
                        key=f"update_product_name_{product[0]}"
                    )

                    sku = st.text_input(
                        "SKU",
                        value=product[2] or "",
                        key=f"update_product_sku_{product[0]}"
                    )

                    category = st.text_input(
                        "Category",
                        value=product[3] or "",
                        key=f"update_product_category_{product[0]}"
                    )

                with col2:

                    price = st.number_input(
                        "Unit Price (Rs.)",
                        min_value=0.0,
                        value=float(product[4] or 0),
                        step=100.0,
                        format="%.2f",
                        key=f"update_product_price_{product[0]}"
                    )

                    st.text_input(
                        "Current Stock Quantity",
                        value=str(int(product[5] or 0)),
                        disabled=True,
                        key=f"update_product_stock_display_{product[0]}"
                    )

                    st.caption(
                        "Stock quantity can only be changed "
                        "through Stock Management."
                    )

                submit = st.form_submit_button(
                    "Save Product Changes",
                    type="primary",
                    use_container_width=True
                )

                if submit:

                    if not name.strip():
                        st.error("Product name is required.")

                    elif price < 0:
                        st.error("Price cannot be negative.")

                    else:

                        try:

                            result = update_product(
                                product[0],
                                name.strip(),
                                sku.strip() or None,
                                category.strip(),
                                float(price),
                                int(product[5] or 0)
                            )

                            if result:
                                st.success(
                                    "Product updated successfully."
                                )
                                st.rerun()

                            else:
                                st.error(
                                    "Product update failed. "
                                    "SKU may already exist."
                                )

                        except sqlite3.IntegrityError:
                            st.error(
                                "This SKU already exists. "
                                "Please use a unique SKU."
                            )

                        except Exception as e:
                            st.error(
                                f"Unable to update product: {e}"
                            )

        else:
            st.info("No products available to update.")

    # ==========================================
    # DELETE PRODUCT
    # ==========================================

    elif menu == "Delete Product":

        st.subheader("Delete Product")

        st.caption(
            "Products linked to orders or stock history "
            "cannot be deleted."
        )

        if products:

            product_options = {
                f"{p[0]} - {p[1]}": p
                for p in products
            }

            selected = st.selectbox(
                "Select Product",
                list(product_options.keys()),
                key="delete_product_select"
            )

            product = product_options[selected]

            st.warning(
                f"Selected product: {product[1]} | ID: {product[0]}"
            )

            confirm_delete = st.checkbox(
                "I confirm that I want to delete this product.",
                key=f"confirm_delete_product_{product[0]}"
            )

            if st.button(
                "Delete Product",
                type="primary",
                disabled=not confirm_delete,
                use_container_width=True,
                key=f"delete_product_button_{product[0]}"
            ):

                try:

                    dependencies = product_delete_dependencies(
                        product[0]
                    )

                    if dependencies:

                        st.error(
                            "This product cannot be deleted because "
                            "it has linked records: "
                            + ", ".join(dependencies)
                            + "."
                        )

                    else:

                        conn = connect_db()

                        try:

                            cursor = conn.cursor()

                            cursor.execute("""
                                DELETE FROM products
                                WHERE id = ?
                            """, (product[0],))

                            deleted = cursor.rowcount

                            conn.commit()

                            if deleted:
                                st.success(
                                    "Product deleted successfully."
                                )
                                st.rerun()

                            else:
                                st.warning(
                                    "Product was not found."
                                )

                        except Exception:
                            conn.rollback()
                            raise

                        finally:
                            conn.close()

                except sqlite3.IntegrityError:
                    st.error(
                        "This product is linked to other records "
                        "and cannot be deleted."
                    )

                except Exception as e:
                    st.error(
                        f"Unable to delete product: {e}"
                    )

        else:
            st.info("No products available to delete.")

    # ==========================================
    # STOCK MANAGEMENT
    # ==========================================

    elif menu == "Stock Management":

        st.subheader("Inventory Stock Management")

        st.caption(
            "Record stock received, issued or adjusted."
        )

        if products:

            product_options = {
                f"{p[0]} - {p[1]}": p
                for p in products
            }

            selected = st.selectbox(
                "Select Product",
                list(product_options.keys()),
                key="stock_product"
            )

            product = product_options[selected]

            product_id = product[0]

            current_stock = int(product[5] or 0)

            st.metric(
                "Current Stock",
                f"{current_stock:,} units"
            )

            st.divider()

            with st.form(
                f"stock_management_form_{product_id}",
                clear_on_submit=True
            ):

                movement_type = st.selectbox(
                    "Stock Operation",
                    [
                        "Stock In",
                        "Stock Out",
                        "Adjustment"
                    ],
                    key=f"stock_movement_type_{product_id}"
                )

                quantity = st.number_input(
                    "Quantity",
                    min_value=1,
                    step=1,
                    value=1,
                    key=f"stock_quantity_{product_id}"
                )

                adjustment = None

                if movement_type == "Adjustment":

                    adjustment = st.radio(
                        "Adjustment Type",
                        [
                            "Increase Stock",
                            "Decrease Stock"
                        ],
                        horizontal=True,
                        key=f"stock_adjustment_type_{product_id}"
                    )

                note = st.text_input(
                    "Reason / Note",
                    placeholder="Enter reason for stock movement",
                    key=f"stock_note_{product_id}"
                )

                if movement_type == "Stock In":
                    quantity_change = int(quantity)

                elif movement_type == "Stock Out":
                    quantity_change = -int(quantity)

                elif adjustment == "Increase Stock":
                    quantity_change = int(quantity)

                else:
                    quantity_change = -int(quantity)

                expected_stock = (
                    current_stock + quantity_change
                )

                st.write(
                    f"**Expected New Stock:** "
                    f"{expected_stock:,} units"
                )

                submit = st.form_submit_button(
                    "Update Stock",
                    type="primary",
                    use_container_width=True
                )

                if submit:

                    if expected_stock < 0:

                        st.error(
                            "Insufficient stock. "
                            "Stock quantity cannot become negative."
                        )

                    else:

                        try:

                            success, message = adjust_product_stock(
                                product_id,
                                quantity_change,
                                movement_type,
                                note.strip()
                            )

                            if success:
                                st.success(message)
                                st.rerun()

                            else:
                                st.error(message)

                        except Exception as e:
                            st.error(
                                f"Unable to update stock: {e}"
                            )

        else:
            st.info(
                "Please add a product before managing stock."
            )

    # ==========================================
    # STOCK MOVEMENT HISTORY
    # ==========================================

    elif menu == "Stock Movement History":

        st.subheader("Stock Movement History")

        st.caption(
            "Review inventory changes and download movement records."
        )

        try:
            movements = get_stock_movements() or []

        except Exception as e:
            st.error(
                f"Unable to load stock movement history: {e}"
            )
            return

        if movements:

            df = pd.DataFrame(
                movements,
                columns=[
                    "ID",
                    "Product Name",
                    "Movement Type",
                    "Quantity Change",
                    "Previous Stock",
                    "New Stock",
                    "Note",
                    "Date"
                ]
            )

            df["Quantity Change"] = pd.to_numeric(
                df["Quantity Change"],
                errors="coerce"
            ).fillna(0)

            df["Previous Stock"] = pd.to_numeric(
                df["Previous Stock"],
                errors="coerce"
            ).fillna(0)

            df["New Stock"] = pd.to_numeric(
                df["New Stock"],
                errors="coerce"
            ).fillna(0)

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Total Movements",
                f"{len(df):,}"
            )

            col2.metric(
                "Stock In Entries",
                int(
                    (df["Movement Type"] == "Stock In").sum()
                )
            )

            col3.metric(
                "Stock Out Entries",
                int(
                    (df["Movement Type"] == "Stock Out").sum()
                )
            )

            st.divider()

            movement_filter = st.selectbox(
                "Filter Movement Type",
                [
                    "All Movements",
                    "Stock In",
                    "Stock Out",
                    "Adjustment",
                    "Sale",
                    "Sale Return"
                ],
                key="stock_history_filter"
            )

            if movement_filter != "All Movements":

                filtered_df = df[
                    df["Movement Type"] == movement_filter
                ].copy()

            else:
                filtered_df = df.copy()

            filtered_df = filtered_df.sort_values(
                by="ID",
                ascending=False,
                kind="stable"
            ).reset_index(drop=True)

            st.metric(
                "Displayed Records",
                f"{len(filtered_df):,}"
            )

            if not filtered_df.empty:

                # Keep actual Movement ID.
                # No duplicate S.No column.

                st.dataframe(
                    filtered_df,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "ID": st.column_config.NumberColumn(
                            "Movement ID",
                            format="%d"
                        ),
                        "Quantity Change": st.column_config.NumberColumn(
                            "Quantity Change",
                            format="%+d"
                        ),
                        "Previous Stock": st.column_config.NumberColumn(
                            "Previous Stock",
                            format="%d"
                        ),
                        "New Stock": st.column_config.NumberColumn(
                            "New Stock",
                            format="%d"
                        )
                    }
                )

                st.download_button(
                    "📥 Download Stock History CSV",
                    data=filtered_df.to_csv(
                        index=False
                    ).encode("utf-8-sig"),
                    file_name="stock_movement_history.csv",
                    mime="text/csv",
                    use_container_width=True
                )

            else:
                st.info(
                    "No records found for this movement type."
                )

        else:
            st.info(
                "No stock movement history available."
            )
