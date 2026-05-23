from flask import Flask, render_template, request, redirect, url_for, flash, session
import psycopg2

app = Flask(__name__)
app.secret_key = "your_secret_key"

# --- Database Connection ---
def get_connection():
    return psycopg2.connect(
        host="localhost",
        database="voting_db",
        user="postgres",
        password="priyanka"
    )

# --- Initialize Database ---
def init_db():
    conn = get_connection()
    c = conn.cursor()

    # Users table
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'student'
        )
    """)

    # Candidates table
    c.execute("""
        CREATE TABLE IF NOT EXISTS candidates (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            class_name TEXT NOT NULL,
            division TEXT NOT NULL,
            category TEXT NOT NULL,
            manifesto TEXT
        )
    """)

    # Votes table
    c.execute("""
        CREATE TABLE IF NOT EXISTS votes (
            id SERIAL PRIMARY KEY,
            student_email TEXT NOT NULL,
            candidate_id INTEGER NOT NULL REFERENCES candidates(id)
        )
    """)

    # Default admin
    c.execute("SELECT * FROM users WHERE email=%s AND role='admin'", ("admin",))
    if not c.fetchone():
        c.execute(
            "INSERT INTO users (email, password, role) VALUES (%s, %s, %s)",
            ("admin", "admin123", "admin")
        )

    conn.commit()
    conn.close()

# --- Routes ---

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        confirm_password = request.form.get("password2")



        if password != confirm_password:
            flash("Passwords do not match!", "danger")
            return redirect(url_for("register"))

        try:
            conn = get_connection()
            c = conn.cursor()
            c.execute(
                "INSERT INTO users (email, password, role) VALUES (%s, %s, %s)",
                (email, password, "student")
            )
            conn.commit()
            conn.close()
            flash("Registration successful! Please login.", "success")
            return redirect(url_for("index"))
        except psycopg2.Error:
            flash("User already exists!", "danger")
            return redirect(url_for("register"))

    return render_template("register.html")

@app.route("/login", methods=["POST"])
def login():
    email = request.form.get("email")
    password = request.form.get("password")

    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE email=%s AND password=%s", (email, password))
    user = c.fetchone()
    conn.close()

    if user:
        session["user"] = user[1]
        session["role"] = user[3]
        flash("Login successful!", "success")

        if user[3] == "admin":
            return redirect(url_for("admin_dashboard"))
        else:
            return redirect(url_for("home"))
    else:
        flash("Invalid email or password!", "danger")
        return redirect(url_for("index"))

# --- Admin Section ---

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        conn = get_connection()
        c = conn.cursor()
        c.execute(
            "SELECT * FROM users WHERE email=%s AND password=%s AND role='admin'",
            (email, password)
        )
        admin_user = c.fetchone()
        conn.close()

        if admin_user:
            session["user"] = admin_user[1]
            session["role"] = admin_user[3]
            flash("Admin login successful!", "success")
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid admin credentials!", "danger")
            return redirect(url_for("admin"))

    return render_template("admin.html")

@app.route("/admin_dashboard")
def admin_dashboard():
    if "user" not in session or session.get("role") != "admin":
        flash("Unauthorized access", "danger")
        return redirect(url_for("index"))

    conn = get_connection()
    c = conn.cursor()

    # Stats
    c.execute("SELECT COUNT(*) FROM votes")
    total_votes = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM candidates")
    total_candidates = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM users WHERE role='student'")
    total_students = c.fetchone()[0]

    turnout = (total_votes / total_students * 100) if total_students > 0 else 0

    # Candidates
    c.execute("SELECT id, name, class_name, division, category, manifesto FROM candidates")
    candidates = c.fetchall()

    candidate_list = [
        {
            "id": row[0],
            "name": row[1],
            "class": row[2],
            "division": row[3],
            "category": row[4],
            "manifesto": row[5],
        }
        for row in candidates
    ]

    # ✅ Voting Details (student + voted for + category)
    c.execute("""
        SELECT 
            users.email,
            candidates.name,
            candidates.category
        FROM votes
        JOIN users ON votes.student_email = users.email
        JOIN candidates ON votes.candidate_id = candidates.id
        ORDER BY candidates.category
    """)
    voting_details = c.fetchall()

    conn.close()

    return render_template(
        "admin_dashboard.html",
        total_votes=total_votes,
        total_candidates=total_candidates,
        total_students=total_students,
        turnout=round(turnout, 2),
        candidates=candidate_list,
        voting_details=voting_details
    )


@app.route("/add_candidate", methods=["POST"])
def add_candidate():
    if "user" not in session or session.get("role") != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("index"))

    name = request.form.get("name")
    class_name = request.form.get("class")
    division = request.form.get("division")
    category = request.form.get("category")
    manifesto = request.form.get("manifesto")

    if not (name and class_name and division and category):
        flash("All fields are required!", "danger")
        return redirect(url_for("admin_dashboard"))

    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "INSERT INTO candidates (name, class_name, division, category, manifesto) VALUES (%s, %s, %s, %s, %s)",
        (name, class_name, division, category, manifesto)
    )
    conn.commit()
    conn.close()

    flash("Candidate added successfully!", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/remove_candidate/<int:candidate_id>", methods=["POST"])
def remove_candidate(candidate_id):
    if "user" not in session or session.get("role") != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("index"))

    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM candidates WHERE id=%s", (candidate_id,))
    conn.commit()
    conn.close()

    flash("Candidate removed successfully!", "success")
    return redirect(url_for("admin_dashboard"))

# --- Student Section ---

@app.route("/home")
def home():
    if "user" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("index"))
    return render_template("home.html")

@app.route("/select_class", methods=["POST"])
def select_class():
    class_year = request.form.get("class_year")
    division = request.form.get("division")
    category = request.form.get("category")

    if not (class_year and division and category):
        flash("Please select Class, Division, and Category.", "warning")
        return redirect(url_for("home"))

    # Store in session for later use
    session["class_year"] = class_year
    session["division"] = division
    session["category"] = category

    return redirect(url_for("vote_page", class_year=class_year, division=division, category=category))

@app.route("/vote")
def vote_page():
    if "user" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("index"))

    class_year = request.args.get("class_year")
    division = request.args.get("division")
    category = request.args.get("category")
    user_email = session["user"]

    conn = get_connection()
    cur = conn.cursor()

    # Get candidates for selected Class + Division + Category
    cur.execute("""
        SELECT id, name, class_name, division, category, manifesto
        FROM candidates
        WHERE class_name = %s AND division = %s AND category = %s
    """, (class_year, division, category))
    candidates = cur.fetchall()

    # Check if user has voted in this category
    cur.execute("""
        SELECT votes.id
        FROM votes
        JOIN candidates ON votes.candidate_id = candidates.id
        WHERE votes.student_email = %s AND candidates.category = %s
    """, (user_email, category))
    has_voted = bool(cur.fetchone())

    conn.close()

    candidate_list = [
        {"id": c[0], "name": c[1], "class_name": c[2], "division": c[3], "category": c[4], "manifesto": c[5]}
        for c in candidates
    ]

    return render_template(
        "vote.html",
        candidate_list=candidate_list,
        has_voted=has_voted,
        selected_class=f"{class_year} {division}",
        request=request
    )

@app.route("/cast_vote", methods=["POST"])
def cast_vote():
    if "user" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("index"))

    candidate_id = request.form.get("candidate_id")
    user_email = session["user"]

    conn = get_connection()
    cur = conn.cursor()

    # Check if user already voted for that category
    cur.execute("""
        SELECT votes.id FROM votes
        JOIN candidates ON votes.candidate_id = candidates.id
        WHERE votes.student_email = %s AND candidates.category = (
            SELECT category FROM candidates WHERE id = %s
        )
    """, (user_email, candidate_id))
    if cur.fetchone():
        conn.close()
        flash("You have already voted in this category!", "warning")
        return redirect(url_for("home"))

    cur.execute("INSERT INTO votes (student_email, candidate_id) VALUES (%s, %s)", (user_email, candidate_id))
    conn.commit()
    conn.close()

    flash("Vote submitted successfully!", "success")
    return redirect(url_for("home"))

@app.route("/results")
def results():
    if "user" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("index"))

    conn = get_connection()
    c = conn.cursor()

    c.execute("""
        SELECT candidates.name, candidates.class_name, candidates.division, candidates.category, COUNT(votes.id) AS vote_count
        FROM candidates
        LEFT JOIN votes ON candidates.id = votes.candidate_id
        GROUP BY candidates.id
        ORDER BY candidates.category, vote_count DESC
    """)
    results_data = c.fetchall()
    conn.close()

    return render_template("result.html", results=results_data)

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("index"))

# --- Run App ---
if __name__ == "__main__":
    init_db()
    app.run(debug=True)
