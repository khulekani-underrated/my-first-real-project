from flask import Flask, render_template, request, redirect, url_for, send_file, session, flash
from database import get_db_connection, initialise_database, calculate_guarantee_expiry
from datetime import datetime
import uuid
import qrcode
import io
import urllib.parse
from werkzeug.security import check_password_hash

app = Flask(__name__)
# Secret key is required for login sessions to work
app.secret_key = "super_secret_workshop_key_change_me_later" 
initialise_database()


# --- LOGIN & LOGOUT ROUTES ---

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        
        connection = get_db_connection()
        user = connection.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        connection.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("home"))
        else:
            flash("Invalid username or password", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# --- MAIN APPLICATION ROUTES ---

@app.route("/")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    connection = get_db_connection()
    total_customers = connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    active_jobs = connection.execute("SELECT COUNT(*) FROM jobs WHERE status != 'Completed'").fetchone()[0]
    
    outstanding_row = connection.execute("""
        SELECT COALESCE(SUM((jobs.labour_cost + jobs.parts_cost) - COALESCE(payments.total_paid, 0)), 0)
        FROM jobs LEFT JOIN (SELECT job_id, SUM(amount) as total_paid FROM payments GROUP BY job_id) payments ON jobs.id = payments.job_id
    """).fetchone()
    outstanding_payments = outstanding_row[0] if outstanding_row else 0
    
    today = datetime.now().strftime("%Y-%m-%d")
    active_guarantees = connection.execute("SELECT COUNT(*) FROM jobs WHERE guarantee_expiry >= ?", (today,)).fetchone()[0]
    
    recent_jobs = connection.execute("""
        SELECT jobs.*, vehicles.registration, customers.full_name FROM jobs
        JOIN vehicles ON jobs.vehicle_id = vehicles.id
        JOIN customers ON vehicles.customer_id = customers.id
        ORDER BY jobs.id DESC LIMIT 5
    """).fetchall()
    connection.close()
    
    return render_template("index.html", total_customers=total_customers, active_jobs=active_jobs, outstanding_payments=outstanding_payments, active_guarantees=active_guarantees, recent_jobs=recent_jobs)


@app.route("/customers")
def customers():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    connection = get_db_connection()
    customer_list = connection.execute("SELECT * FROM customers ORDER BY id DESC").fetchall()
    connection.close()
    return render_template("customers.html", customers=customer_list)


@app.route("/add-customer", methods=["POST"])
def add_customer():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    full_name = request.form["full_name"].strip()
    phone = request.form["phone"].strip()
    connection = get_db_connection()
    connection.execute("INSERT INTO customers (full_name, phone) VALUES (?, ?)", (full_name, phone))
    connection.commit()
    connection.close()
    return redirect(url_for("customers"))


@app.route("/vehicles")
def vehicles():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    connection = get_db_connection()
    vehicle_list = connection.execute("""
        SELECT vehicles.*, customers.full_name FROM vehicles 
        JOIN customers ON vehicles.customer_id = customers.id ORDER BY vehicles.id DESC
    """).fetchall()
    customer_list = connection.execute("SELECT * FROM customers ORDER BY full_name").fetchall()
    connection.close()
    return render_template("vehicles.html", vehicles=vehicle_list, customers=customer_list)


@app.route("/add-vehicle", methods=["POST"])
def add_vehicle():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    customer_id = request.form["customer_id"]
    registration = request.form["registration"].strip().upper()
    make = request.form["make"].strip()
    model = request.form["model"].strip()
    year = request.form.get("year") or None
    connection = get_db_connection()
    connection.execute("INSERT INTO vehicles (customer_id, registration, make, model, year) VALUES (?, ?, ?, ?, ?)", (customer_id, registration, make, model, year))
    connection.commit()
    connection.close()
    return redirect(url_for("vehicles"))


@app.route("/jobs")
def jobs():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    connection = get_db_connection()
    search_query = request.args.get('search', '')
    
    if search_query:
        job_list = connection.execute("""
            SELECT jobs.*, vehicles.registration, vehicles.make, vehicles.model, customers.full_name,
                   COALESCE(SUM(payments.amount), 0) AS total_paid,
                   ((jobs.labour_cost + jobs.parts_cost) - COALESCE(SUM(payments.amount), 0)) AS balance_due
            FROM jobs JOIN vehicles ON jobs.vehicle_id = vehicles.id
            JOIN customers ON vehicles.customer_id = customers.id
            LEFT JOIN payments ON jobs.id = payments.job_id
            WHERE vehicles.registration LIKE ? OR jobs.job_number LIKE ? OR customers.full_name LIKE ?
            GROUP BY jobs.id ORDER BY jobs.id DESC
        """, (f'%{search_query}%', f'%{search_query}%', f'%{search_query}%')).fetchall()
    else:
        job_list = connection.execute("""
            SELECT jobs.*, vehicles.registration, vehicles.make, vehicles.model, customers.full_name,
                   COALESCE(SUM(payments.amount), 0) AS total_paid,
                   ((jobs.labour_cost + jobs.parts_cost) - COALESCE(SUM(payments.amount), 0)) AS balance_due
            FROM jobs JOIN vehicles ON jobs.vehicle_id = vehicles.id
            JOIN customers ON vehicles.customer_id = customers.id
            LEFT JOIN payments ON jobs.id = payments.job_id
            GROUP BY jobs.id ORDER BY jobs.id DESC
        """).fetchall()

    vehicle_list = connection.execute("""
        SELECT vehicles.*, customers.full_name FROM vehicles 
        JOIN customers ON vehicles.customer_id = customers.id ORDER BY vehicles.registration
    """).fetchall()
    connection.close()
    return render_template("jobs.html", jobs=job_list, vehicles=vehicle_list, search_query=search_query)


@app.route("/add-job", methods=["POST"])
def add_job():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    vehicle_id = request.form["vehicle_id"]
    problem_reported = request.form["problem_reported"].strip()
    diagnosis = request.form.get("diagnosis", "").strip()
    work_performed = request.form.get("work_performed", "").strip()
    labour_cost = request.form.get("labour_cost", "0") or "0"
    parts_cost = request.form.get("parts_cost", "0") or "0"
    status = request.form.get("status", "Received")
    date_completed = request.form.get("date_completed", "").strip()
    guarantee_months = request.form.get("guarantee_months", "6") or "6"
    
    connection = get_db_connection()
    job_number = f"JOB-{uuid.uuid4().hex[:6].upper()}"
    expiry = calculate_guarantee_expiry(date_completed, guarantee_months)
    
    connection.execute("""
        INSERT INTO jobs (job_number, vehicle_id, problem_reported, diagnosis, work_performed, labour_cost, parts_cost, status, date_completed, guarantee_months, guarantee_expiry)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (job_number, vehicle_id, problem_reported, diagnosis, work_performed, float(labour_cost), float(parts_cost), status, date_completed or None, int(guarantee_months), expiry))
    connection.commit()
    connection.close()
    return redirect(url_for("jobs"))


@app.route("/add-payment", methods=["POST"])
def add_payment():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    job_id = request.form["job_id"]
    amount = request.form["amount"]
    payment_method = request.form["payment_method"]
    payment_date = datetime.now().strftime("%Y-%m-%d")
    
    connection = get_db_connection()
    connection.execute("INSERT INTO payments (job_id, amount, payment_method, payment_date) VALUES (?, ?, ?, ?)", (job_id, float(amount), payment_method, payment_date))
    connection.commit()
    connection.close()
    return redirect(url_for("jobs"))


@app.route("/guarantees")
def guarantees():
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    connection = get_db_connection()
    job_list = connection.execute("""
        SELECT jobs.*, vehicles.registration, customers.full_name FROM jobs
        JOIN vehicles ON jobs.vehicle_id = vehicles.id
        JOIN customers ON vehicles.customer_id = customers.id
        WHERE jobs.guarantee_expiry IS NOT NULL ORDER BY jobs.guarantee_expiry ASC
    """).fetchall()
    connection.close()
    return render_template("guarantees.html", jobs=job_list)


@app.route("/job/<int:job_id>")
def job_receipt(job_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
        
    connection = get_db_connection()
    job = connection.execute("""
        SELECT jobs.*, vehicles.registration, vehicles.make, vehicles.model, 
               customers.full_name, customers.phone,
               COALESCE(SUM(payments.amount), 0) AS total_paid,
               ((jobs.labour_cost + jobs.parts_cost) - COALESCE(SUM(payments.amount), 0)) AS balance_due
        FROM jobs
        JOIN vehicles ON jobs.vehicle_id = vehicles.id
        JOIN customers ON vehicles.customer_id = customers.id
        LEFT JOIN payments ON jobs.id = payments.job_id
        WHERE jobs.id = ?
        GROUP BY jobs.id
    """, (job_id,)).fetchone()
    connection.close()
    
    if not job:
        return "Job not found", 404

    message = f"Hello {job['full_name']}, this is a message from the workshop regarding your {job['make']} {job['model']} ({job['registration']}). "
    if job['balance_due'] > 0:
        message += f"Your balance due is R{job['balance_due']:.2f}. "
    else:
        message += "Your vehicle is paid in full and ready for collection. "
    
    clean_phone = ''.join(filter(str.isdigit, job['phone']))
    whatsapp_link = f"https://wa.me/{clean_phone}?text={urllib.parse.quote(message)}"
    job_url = url_for('job_receipt', job_id=job['id'], _external=True)

    return render_template("receipt.html", job=job, whatsapp_link=whatsapp_link, job_url=job_url)


@app.route("/qr/<int:job_id>")
def generate_qr(job_id):
    job_url = url_for('job_receipt', job_id=job_id, _external=True)
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(job_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    img_io = io.BytesIO()
    img.save(img_io, 'PNG')
    img_io.seek(0)
    return send_file(img_io, mimetype='image/png')


if __name__ == "__main__":
    app.run(debug=True)
