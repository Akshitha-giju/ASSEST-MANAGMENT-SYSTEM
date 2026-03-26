from flask import Flask, render_template, request, redirect, url_for, session, flash
from db import get_connection

app = Flask(__name__)
app.secret_key = "asset_secret_key"

# ---------------- LOGIN ----------------
@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        con = get_connection()
        cur = con.cursor(dictionary=True)

        cur.execute("""
            SELECT * FROM users 
            WHERE email=%s AND password=%s
        """, (email, password))

        user = cur.fetchone()

        if user:
            session["user_id"] = user["user_id"]
            session["role"] = user["role"]
            session["name"] = user["name"]

            if user["role"] == "Admin":
                return redirect(url_for("admin_dashboard"))
            else:
                return redirect(url_for("employee_dashboard"))

        flash("Invalid Login", "error")
        return redirect(url_for("login"))

    return render_template("login.html")


# ---------------- ADMIN DASHBOARD ----------------
@app.route("/admin")
def admin_dashboard():
    if "user_id" not in session or session["role"] != "Admin":
        return redirect(url_for("login"))

    con = get_connection()
    cur = con.cursor(dictionary=True)

    # Fetch all assets with assignment info
    cur.execute("""
        SELECT 
            aa.assign_id,
            a.asset_id,
            a.asset_name,
            a.category,
            a.status,
            u.name AS assigned_to,
            aa.issue_date,
            aa.return_date
        FROM assets a
        LEFT JOIN asset_assignments aa ON a.asset_id = aa.asset_id AND aa.return_date IS NULL
        LEFT JOIN users u ON aa.user_id = u.user_id
    """)
    assets = cur.fetchall()

    # Total, Assigned, Available counts
    cur.execute("SELECT COUNT(*) AS count FROM assets")
    total_assets = cur.fetchone()["count"]

    cur.execute("SELECT COUNT(*) AS count FROM assets WHERE status='Assigned'")
    assigned_assets = cur.fetchone()["count"]

    cur.execute("SELECT COUNT(*) AS count FROM assets WHERE status='Available'")
    available_assets = cur.fetchone()["count"]

    # Employees list for Assign dropdown
    cur.execute("SELECT * FROM users WHERE role='Employee'")
    employees = cur.fetchall()

    # Available assets for dropdown
    cur.execute("SELECT * FROM assets WHERE status='Available'")
    available_assets_list = cur.fetchall()

    # Assets per category for bar chart
    cur.execute("""
        SELECT category, COUNT(*) AS count
        FROM assets
        GROUP BY category
    """)
    categories_data = cur.fetchall()
    categories = {row["category"]: row["count"] for row in categories_data}

    return render_template(
        "admin_dashboard.html",
        assets=assets,
        admin=session["name"],
        total_assets=total_assets,
        assigned_assets=assigned_assets,
        available_assets=available_assets,
        employees=employees,
        available_assets_list=available_assets_list,
        categories=categories
    )


# ---------------- EMPLOYEE DASHBOARD ----------------
@app.route("/employee")
def employee_dashboard():
    if "user_id" not in session or session["role"] != "Employee":
        return redirect(url_for("login"))

    con = get_connection()
    cur = con.cursor(dictionary=True)

    cur.execute("""
        SELECT 
            a.asset_name,
            a.category,
            aa.issue_date,
            a.status
        FROM asset_assignments aa
        JOIN assets a ON aa.asset_id = a.asset_id
        WHERE aa.user_id = %s
        AND aa.return_date IS NULL
    """, (session["user_id"],))

    assets = cur.fetchall()

    return render_template(
        "employee_dashboard.html",
        employee=session["name"],
        assets=assets
    )


# ---------------- ASSIGN ASSET ----------------
# ---------------- ASSIGN ASSET ----------------
@app.route("/assign-asset", methods=["GET", "POST"])
def assign_asset_page():
    if "user_id" not in session or session.get("role") != "Admin":
        return redirect(url_for("login"))

    con = get_connection()
    cur = con.cursor(dictionary=True)

    # Fetch available assets
    cur.execute(
        "SELECT asset_id, asset_name FROM assets WHERE status='Available'"
    )
    assets = cur.fetchall()

    # Fetch employees
    cur.execute(
        "SELECT user_id, name FROM users WHERE role='Employee'"
    )
    employees = cur.fetchall()

    if request.method == "POST":
        asset_id = request.form["asset_id"]
        user_id = request.form["user_id"]

        # Insert assignment
        cur.execute("""
            INSERT INTO asset_assignments (asset_id, user_id, issue_date)
            VALUES (%s, %s, CURDATE())
        """, (asset_id, user_id))

        # Update asset status
        cur.execute("""
            UPDATE assets SET status='Assigned'
            WHERE asset_id=%s
        """, (asset_id,))

        con.commit()
        cur.close()
        con.close()

        return redirect(url_for("view_assigned_assets"))

    cur.close()
    con.close()

    return render_template(
        "assign_asset.html",
        assets=assets,
        employees=employees
    )

# ---------------- RETURN ASSET ----------------
@app.route("/return_asset/<int:assign_id>")
def return_asset(assign_id):
    if "user_id" not in session or session["role"] != "Admin":
        return redirect(url_for("login"))

    con = get_connection()
    cur = con.cursor()

    cur.execute("""
        UPDATE asset_assignments
        SET return_date = CURDATE()
        WHERE assign_id=%s
    """, (assign_id,))

    flash("Asset returned successfully!", "success")
    return redirect(url_for("admin_dashboard"))


# ---------------- DASHBOARD DATA INJECTION ----------------
@app.context_processor
def inject_dashboard_data():
    if "user_id" in session and session["role"] == "Admin":
        con = get_connection()
        cur = con.cursor(dictionary=True)

        # Total assets
        cur.execute("SELECT COUNT(*) AS count FROM assets")
        total_assets = cur.fetchone()["count"]

        # Assigned assets
        cur.execute("SELECT COUNT(*) AS count FROM assets WHERE status='Assigned'")
        assigned_assets = cur.fetchone()["count"]

        # Available assets
        cur.execute("SELECT COUNT(*) AS count FROM assets WHERE status='Available'")
        available_assets = cur.fetchone()["count"]

        # Employees
        cur.execute("SELECT * FROM users WHERE role='Employee'")
        employees = cur.fetchall()

        # Available assets list for dropdown
        cur.execute("SELECT * FROM assets WHERE status='Available'")
        available_assets_list = cur.fetchall()

        return dict(
            total_assets=total_assets,
            assigned_assets=assigned_assets,
            available_assets=available_assets,
            employees=employees,
            available_assets_list=available_assets_list
        )
    return dict()
#--------------- ADD ASSET --------------
@app.route("/add-asset", methods=["GET", "POST"])
def add_asset():
    if "user_id" not in session or session["role"] != "Admin":
        return redirect(url_for("login"))

    if request.method == "POST":
        asset_name = request.form["asset_name"]
        category = request.form["category"]

        con = get_connection()
        cur = con.cursor()

        cur.execute(
            "INSERT INTO assets (asset_name, category) VALUES (%s, %s)",
            (asset_name, category)
        )

        con.commit()
        cur.close()
        con.close()

        return redirect(url_for("admin_dashboard"))

    return render_template("add_asset.html")
#--------------- EDIT ASSET --------------
@app.route("/edit-asset/<int:asset_id>", methods=["GET", "POST"])
def edit_asset(asset_id):
    if "user_id" not in session or session["role"] != "Admin":
        return redirect(url_for("login"))

    con = get_connection()
    cur = con.cursor(dictionary=True)

    if request.method == "POST":
        asset_name = request.form["asset_name"]
        category = request.form["category"]

        cur.execute("""
            UPDATE assets
            SET asset_name = %s, category = %s
            WHERE asset_id = %s
        """, (asset_name, category, asset_id))

        con.commit()
        cur.close()
        con.close()

        return redirect(url_for("admin_dashboard"))

    # GET request – load asset data
    cur.execute("SELECT * FROM assets WHERE asset_id = %s", (asset_id,))
    asset = cur.fetchone()

    cur.close()
    con.close()

    return render_template("edit_asset.html", asset=asset)
#--------------- VIEW ASSIGNED ASSET --------------
@app.route('/view_assigned_assets')
def view_assigned_assets():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    con = get_connection()
    cur = con.cursor(dictionary=True)

    if session['role'] == 'Admin':
      cur.execute("""
        SELECT
            aa.assign_id,
            a.asset_name,
            a.category,
            u.name AS employee_name,
            aa.issue_date,
            aa.return_date
        FROM asset_assignments aa
        JOIN assets a ON aa.asset_id = a.asset_id
        JOIN users u ON aa.user_id = u.user_id
    """)
    else:
      cur.execute("""
        SELECT
            aa.assign_id,
            a.asset_name,
            a.category,
            '' AS employee_name,
            aa.issue_date,
            aa.return_date
        FROM asset_assignments aa
        JOIN assets a ON aa.asset_id = a.asset_id
        WHERE aa.user_id = %s
    """, (session['user_id'],))

    records = cur.fetchall()
    return render_template('view_assigned_assets.html', records=records)

# ---------------- RETURN ASSET ----------------
# ---------------- RETURN ASSET ----------------
@app.route("/return-asset/<int:assign_id>")
def return_assigned_asset(assign_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    con = get_connection()
    cur = con.cursor()

    cur.execute(
        "SELECT asset_id FROM asset_assignments WHERE assign_id = %s",
        (assign_id,)
    )
    asset = cur.fetchone()

    if asset:
        asset_id = asset[0]

        cur.execute("""
            UPDATE asset_assignments
            SET return_date = CURDATE()
            WHERE assign_id = %s
        """, (assign_id,))

        cur.execute("""
            UPDATE assets
            SET status = 'Available'
            WHERE asset_id = %s
        """, (asset_id,))

        con.commit()

    cur.close()
    con.close()

    return redirect(url_for("view_assigned_assets"))


# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)
