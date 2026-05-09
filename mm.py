import os
from datetime import date

import bcrypt
import pandas as pd
import pymssql
import streamlit as st


st.set_page_config(page_title="CarRental System", layout="wide")

CAR_STATUS = ["Available", "Rented", "Maintenance", "Out of Service"]
RES_STATUS = ["Active", "Completed", "Cancelled"]


def get_secret(name, default=""):
    try:
        return st.secrets.get(name, os.getenv(name, default))
    except Exception:
        return os.getenv(name, default)


@st.cache_resource
def get_connection():
    server = get_secret("DB_SERVER", "databaseproject2026.mssql.somee.com")
    database = get_secret("DB_NAME", "databaseproject2026")
    username = get_secret("DB_USER", "malak-77_SQLLogin_3")
    password = get_secret("DB_PASSWORD", "")

    return pymssql.connect(
        server=server,
        user=username,
        password=password,
        database=database,
        login_timeout=30,
        timeout=30,
    )


try:
    conn = get_connection()
except pymssql.Error as e:
    st.error("Database connection failed.")
    st.code(str(e))
    st.stop()


def query(sql, params=()):
    return pd.read_sql(sql, conn, params=params)


def execute(sql, params=()):
    cur = conn.cursor()
    cur.execute(sql, params)
    conn.commit()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def get_options(sql):
    df = query(sql)
    if df.empty:
        return {}
    return dict(zip(df["label"], df["id"]))


def show_table(title, sql, params=()):
    st.subheader(title)
    df = query(sql, params)
    st.dataframe(df, use_container_width=True)


def dashboard():
    st.header("Dashboard")

    stats = query("""
        SELECT
            (SELECT COUNT(*) FROM Cars) AS cars,
            (SELECT COUNT(*) FROM Customers) AS customers,
            (SELECT COUNT(*) FROM Reservations) AS reservations,
            (SELECT COUNT(*) FROM Payments) AS payments
    """).iloc[0]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Cars", stats["cars"])
    c2.metric("Customers", stats["customers"])
    c3.metric("Reservations", stats["reservations"])
    c4.metric("Payments", stats["payments"])

    show_table(
        "Latest Reservations",
        """
        SELECT TOP 10 r.reservation_id, c.name, car.model, car.plate_id,
               r.start_date, r.end_date, r.status, r.total_amount
        FROM Reservations r
        JOIN Customers c ON c.customer_id = r.customer_id
        JOIN Cars car ON car.car_id = r.car_id
        ORDER BY r.reservation_id DESC
        """
    )


def cars_page():
    st.header("Cars")
    tab1, tab2, tab3 = st.tabs(["Search", "Add", "Update"])

    with tab1:
        word = st.text_input("Search")
        status = st.selectbox("Status", ["All"] + CAR_STATUS)

        sql = """
        SELECT car.car_id,
               car.model,
               car.year,
               car.plate_id,
               car.status,
               car.price_per_day,
               o.office_name
        FROM Cars car
        JOIN Offices o ON o.office_id = car.office_id
        WHERE (car.model LIKE %s OR car.plate_id LIKE %s)
        """

        params = [f"%{word}%", f"%{word}%"]

        if status != "All":
            sql += " AND car.status = %s"
            params.append(status)

        show_table("Cars", sql, params)

    with tab2:
        offices = get_options("SELECT office_id AS id, office_name AS label FROM Offices")

        with st.form("add_car"):
            model = st.text_input("Model")
            year = st.number_input("Year", 1990, 2035, 2024)
            plate = st.text_input("Plate ID")
            price = st.number_input("Price per day", 0.0, value=500.0)
            status = st.selectbox("Status", CAR_STATUS)
            office = st.selectbox("Office", list(offices.keys()))

            if st.form_submit_button("Save"):
                execute("""
                    INSERT INTO Cars(model, year, plate_id, status, price_per_day, office_id)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (model, year, plate, status, price, offices[office]))

                st.success("Car added")
                st.rerun()

    with tab3:
        df = query("SELECT car_id AS id, model + ' - ' + plate_id AS label FROM Cars")
        cars = dict(zip(df["label"], df["id"]))

        car = st.selectbox("Car", list(cars.keys()))
        new_status = st.selectbox("Status", CAR_STATUS)

        if st.button("Update"):
            execute("UPDATE Cars SET status = %s WHERE car_id = %s", (new_status, cars[car]))
            st.success("Updated")
            st.rerun()


def customers_page():
    st.header("Customers")

    tab1, tab2 = st.tabs(["List", "Add"])

    with tab1:
        show_table("Customers", "SELECT * FROM Customers")

    with tab2:
        with st.form("add_customer"):
            name = st.text_input("Name")
            email = st.text_input("Email")
            phone = st.text_input("Phone")
            password = st.text_input("Password", type="password")
            license_no = st.text_input("License")
            passport = st.text_input("Passport")
            country = st.text_input("Country")

            if st.form_submit_button("Create"):
                execute("""
                    INSERT INTO Customers(name, email, phone, password, license_no, passport_no, country)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (name, email, phone, hash_password(password), license_no, passport, country))

                st.success("Added")
                st.rerun()


def reservations_page():
    st.header("Reservations")

    tab1, tab2, tab3 = st.tabs(["List", "Reserve", "Actions"])

    base_sql = """
    SELECT r.reservation_id, c.name, car.model,
           r.start_date, r.end_date, r.status, r.total_amount
    FROM Reservations r
    JOIN Customers c ON c.customer_id = r.customer_id
    JOIN Cars car ON car.car_id = r.car_id
    """

    with tab1:
        show_table("Reservations", base_sql)

    with tab2:
        customers = get_options("SELECT customer_id AS id, name AS label FROM Customers")
        cars_df = query("""
            SELECT car_id AS id,
                   model + ' - ' + plate_id AS label
            FROM Cars
            WHERE status = 'Available'
        """)
        cars = dict(zip(cars_df["label"], cars_df["id"]))

        offices = get_options("SELECT office_id AS id, office_name AS label FROM Offices")

        with st.form("reserve"):
            customer = st.selectbox("Customer", list(customers.keys()))
            car = st.selectbox("Car", list(cars.keys()))
            pickup = st.selectbox("Pickup", list(offices.keys()))
            dropoff = st.selectbox("Return", list(offices.keys()))
            start = st.date_input("Start", date.today())
            end = st.date_input("End", date.today())

            if st.form_submit_button("Reserve"):
                if end < start:
                    st.error("Invalid dates")
                    st.stop()

                price = query("SELECT price_per_day FROM Cars WHERE car_id = %s", (cars[car],)).iloc[0][0]
                total = price * ((end - start).days + 1)

                execute("""
                    INSERT INTO Reservations(
                        customer_id, car_id, pickup_office_id, return_office_id,
                        start_date, end_date, status, total_amount
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, 'Active', %s)
                """, (customers[customer], cars[car], offices[pickup], offices[dropoff], start, end, total))

                execute("UPDATE Cars SET status = 'Rented' WHERE car_id = %s", (cars[car],))

                st.success("Reserved")
                st.rerun()

    with tab3:
        res = get_options("SELECT reservation_id AS id, CAST(reservation_id AS VARCHAR) AS label FROM Reservations")
        r = st.selectbox("Reservation", list(res.keys()))

        if st.button("Complete"):
            execute("UPDATE Reservations SET status = 'Completed' WHERE reservation_id = %s", (res[r],))
            st.success("Done")
            st.rerun()


def payments_page():
    st.header("Payments")

    tab1, tab2 = st.tabs(["List", "Add"])

    with tab1:
        show_table("Payments", """
            SELECT p.payment_id, p.amount, p.payment_date, c.name
            FROM Payments p
            JOIN Reservations r ON r.reservation_id = p.reservation_id
            JOIN Customers c ON c.customer_id = r.customer_id
        """)

    with tab2:
        res = get_options("SELECT reservation_id AS id, CAST(reservation_id AS VARCHAR) AS label FROM Reservations")

        with st.form("pay"):
            r = st.selectbox("Reservation", list(res.keys()))
            amount = st.number_input("Amount", 0.0, value=500.0)
            d = st.date_input("Date", date.today())

            if st.form_submit_button("Pay"):
                execute(
                    "INSERT INTO Payments(reservation_id, amount, payment_date) VALUES (%s, %s, %s)",
                    (res[r], amount, d)
                )
                st.success("Saved")
                st.rerun()


st.title("CarRental System")

page = st.sidebar.radio("Menu", ["Dashboard", "Cars", "Customers", "Reservations", "Payments"])

if page == "Dashboard":
    dashboard()
elif page == "Cars":
    cars_page()
elif page == "Customers":
    customers_page()
elif page == "Reservations":
    reservations_page()
else:
    payments_page()
