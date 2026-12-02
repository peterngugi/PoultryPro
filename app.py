import re
import hmac
import sqlite3
import secrets

from functools import wraps
from datetime import date, timedelta

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    g
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from config import Config
from database import get_db, close_db, init_db
from website import website_bp


app = Flask(__name__)

# Load application configuration
app.config.from_object(Config)

# Register database cleanup
app.teardown_appcontext(close_db)

# Register public website
app.register_blueprint(website_bp)

# Initialize database
with app.app_context():
    init_db()

# Close database connection after each request
app.teardown_appcontext(close_db)


# Generate CSRF token for forms
def get_csrf_token():

    if "_csrf_token" not in session:
        import secrets
        session["_csrf_token"] = secrets.token_hex(32)

    return session["_csrf_token"]


@app.context_processor
def inject_csrf_token():

    return {"csrf_token": get_csrf_token}


# Basic CSRF protection for POST requests
@app.before_request
def protect_forms():

    if request.method == "POST":

        submitted_token = request.form.get("csrf_token", "")
        expected_token = session.get("_csrf_token", "")

        if not expected_token or not hmac.compare_digest(
            submitted_token, expected_token
        ):
            flash("Invalid form submission. Please try again.", "error")
            return redirect(request.referrer or url_for("website.home"))


@app.context_processor
def inject_csrf_token():

    def generate_csrf_token():

        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_hex(32)

        return session["_csrf_token"]

    return dict(csrf_token=generate_csrf_token)
    if request.method == "POST":

        submitted_token = request.form.get("csrf_token", "")

        expected_token = session.get("_csrf_token", "")

        if not expected_token or not hmac.compare_digest(
            submitted_token, expected_token
        ):
            flash("Invalid form submission. Please try again.", "error")
            return redirect(request.referrer or url_for("website.home"))


# Load logged-in user
@app.before_request
def load_user():

    user_id = session.get("user_id")

    g.user = None

    if user_id:

        g.user = get_db().execute(
            "SELECT id, full_name, email FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

        if g.user is None:
            session.clear()


# Protect pages that require login
def login_required(view):

    @wraps(view)
    def wrapped_view(**kwargs):

        if g.user is None:

            flash("Please log in to access your dashboard.", "error")

            return redirect(url_for("login"))

        return view(**kwargs)

    return wrapped_view


# User registration
@app.route("/register", methods=["GET", "POST"])
def register():

    if g.user:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone_number = request.form.get("phone_number", "").strip()
        farm_name = request.form.get("farm_name", "").strip()
        farm_location = request.form.get("farm_location", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        error = None

        if not full_name or len(full_name) > 100:
            error = "Enter your full name (maximum 100 characters)."

        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            error = "Enter a valid email address."

        elif len(email) > 254:
            error = "Email address is too long."

        elif not phone_number or len(phone_number) > 20:
            error = "Enter a valid phone number."

        elif not farm_name or len(farm_name) > 100:
            error = "Enter your farm name (maximum 100 characters)."

        elif not farm_location or len(farm_location) > 150:
            error = "Enter your farm location (maximum 150 characters)."

        elif len(password) < 8:
            error = "Password must contain at least 8 characters."

        elif len(password) > 128:
            error = "Password is too long."

        elif password != confirm_password:
            error = "Passwords do not match."

        if error is None:

            db = get_db()

            existing_user = db.execute(
                "SELECT id FROM users WHERE email = ?",
                (email,)
            ).fetchone()

            if existing_user:
                error = "This email is already registered."

        if error:

            flash(error, "error")

        else:

            password_hash = generate_password_hash(password)

            db.execute(
                """
                INSERT INTO users
                (
                    full_name,
                    email,
                    phone_number,
                    farm_name,
                    farm_location,
                    password_hash
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    full_name,
                    email,
                    phone_number,
                    farm_name,
                    farm_location,
                    password_hash
                )
            )

            db.commit()

            flash(
                "Your PoultryPro account has been created successfully. Please log in.",
                "success"
            )

            return redirect(url_for("login"))

    return render_template("register.html")

# User login
@app.route("/login", methods=["GET", "POST"])
def login():

    if g.user:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()

        password = request.form.get("password", "")

        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if user is None or not check_password_hash(
            user["password_hash"], password
        ):

            flash("Incorrect email or password.", "error")

        else:

            session.clear()

            session["user_id"] = user["id"]

            flash(
                f"Welcome back, {user['full_name']}!",
                "success"
            )

            return redirect(url_for("dashboard"))

    return render_template("login.html")


# Dashboard - Login required
@app.route("/dashboard")
@login_required
def dashboard():

    db = get_db()

    stats = {}

    # Total remaining birds
    stats["total_birds"] = db.execute("""
        SELECT COALESCE(SUM(current_quantity), 0)
        FROM flocks
        WHERE user_id = ?
    """, (g.user["id"],)).fetchone()[0]

    # Today's mortality
    stats["mortality_today"] = db.execute("""
        SELECT COALESCE(SUM(m.quantity), 0)
        FROM mortality_records m
        JOIN flocks f ON m.flock_id = f.id
        WHERE f.user_id = ?
        AND m.death_date = ?
    """, (
        g.user["id"],
        date.today().isoformat()
    )).fetchone()[0]

    # Egg production will be connected in Stage 6
    stats["eggs_today"] = db.execute("""
        SELECT COALESCE(SUM(
            small_eggs + medium_eggs +
            large_eggs + extra_large_eggs
        ), 0)
        FROM egg_production
        WHERE user_id = ? AND production_date = ?
    """, (
        g.user["id"],
        date.today().isoformat()
    )).fetchone()[0]

    # Feed stock will be connected in Stage 5
    stats["feed_stock"] = db.execute("""
        SELECT
            COALESCE((
                SELECT SUM(quantity_kg)
                FROM feed_purchases
                WHERE user_id = ?
            ), 0)
            -
            COALESCE((
                SELECT SUM(quantity_kg)
                FROM feed_consumption
                WHERE user_id = ?
            ), 0)
    """, (g.user["id"], g.user["id"])).fetchone()[0]

    # Financial records will be connected later
    stats["monthly_income"] = db.execute("""
        SELECT COALESCE(SUM(quantity * unit_price), 0)
        FROM egg_sales
        WHERE user_id = ?
          AND substr(sale_date, 1, 7) = ?
    """, (
        g.user["id"],
        date.today().strftime("%Y-%m")
    )).fetchone()[0]
    stats["monthly_expenses"] = db.execute("""
        SELECT COALESCE(SUM(quantity_kg * unit_cost), 0)
        FROM feed_purchases
        WHERE user_id = ?
          AND substr(purchase_date, 1, 7) = ?
    """, (g.user["id"], date.today().strftime("%Y-%m"))).fetchone()[0]
    stats["net_profit"] = 0

    return render_template(
        "dashboard.html",
        user=g.user,
        stats=stats
    )
   

# Logout
@app.route("/logout", methods=["POST"])
@login_required
def logout():

    session.clear()

    flash("You have logged out successfully.", "success")

    return redirect(url_for("login"))


# Application health check
@app.route("/health")
def health():

    return {
        "application": "PoultryPro",
        "status": "running",
        "version": "2.0.0"
    }
#
# ==========================================
# POULTRYPRO FLOCK MANAGEMENT
# ==========================================


# FLOCK LIST
@app.route("/flocks")
@login_required
def flock_list():

    db = get_db()

    flocks = db.execute("""
        SELECT *
        FROM flocks
        WHERE user_id = ?
        ORDER BY created_at DESC
    """, (g.user["id"],)).fetchall()

    total_flocks = len(flocks)

    total_birds = sum(
        flock["current_quantity"] for flock in flocks
    )

    total_received = sum(
        flock["quantity_received"] for flock in flocks
    )

    return render_template(
        "flock_list.html",
        flocks=flocks,
        total_flocks=total_flocks,
        total_birds=total_birds,
        total_received=total_received
    )


# REGISTER NEW FLOCK
@app.route("/flocks/new", methods=["GET", "POST"])
@login_required
def add_flock():

    if request.method == "POST":

        batch_number = request.form.get(
            "batch_number", ""
        ).strip()

        breed = request.form.get(
            "breed", ""
        ).strip()

        quantity = request.form.get(
            "quantity_received", ""
        ).strip()

        purchase_date = request.form.get(
            "purchase_date", ""
        ).strip()

        hatch_date = request.form.get(
            "hatch_date", ""
        ).strip()

        supplier = request.form.get(
            "supplier", ""
        ).strip()

        purchase_cost = request.form.get(
            "purchase_cost", "0"
        ).strip()

        house_name = request.form.get(
            "house_name", ""
        ).strip()

        notes = request.form.get(
            "notes", ""
        ).strip()

        error = None

        try:
            quantity = int(quantity)
            purchase_cost = float(purchase_cost)

        except (ValueError, TypeError):
            error = "Enter a valid quantity and purchase cost."

        if not error:

            if not batch_number or len(batch_number) > 50:
                error = "Enter a valid batch number."

            elif not breed or len(breed) > 100:
                error = "Select a valid poultry breed."

            elif quantity <= 0:
                error = "Quantity must be greater than zero."

            elif purchase_cost < 0:
                error = "Purchase cost cannot be negative."

            elif not purchase_date:
                error = "Purchase date is required."

            else:
                try:
                    purchased = date.fromisoformat(purchase_date)

                    if purchased > date.today():
                        error = "Purchase date cannot be in the future."

                    if hatch_date:
                        hatched = date.fromisoformat(hatch_date)

                        if hatched > purchased:
                            error = "Hatch date cannot be after purchase date."

                except ValueError:
                    error = "Enter valid purchase and hatch dates."

        if error:

            flash(error, "error")

        else:

            db = get_db()

            try:

                db.execute("""
                    INSERT INTO flocks (
                        batch_number,
                        breed,
                        quantity_received,
                        current_quantity,
                        purchase_date,
                        hatch_date,
                        supplier,
                        purchase_cost,
                        house_name,
                        notes,
                        user_id
                    )

                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

                """, (
                    batch_number,
                    breed,
                    quantity,
                    quantity,
                    purchase_date,
                    hatch_date or None,
                    supplier,
                    purchase_cost,
                    house_name,
                    notes,
                    g.user["id"]
                ))

                db.commit()

                flash(
                    "New flock registered successfully!",
                    "success"
                )

                return redirect(url_for("flock_list"))

            except sqlite3.IntegrityError:

                db.rollback()

                flash(
                    "This batch number already exists.",
                    "error"
                )

    return render_template(
        "flock_form.html",
        today=date.today().isoformat()
    )


# FLOCK DETAILS
@app.route("/flocks/<int:flock_id>")
@login_required
def flock_detail(flock_id):

    db = get_db()

    flock = db.execute("""
        SELECT *
        FROM flocks
        WHERE id = ? AND user_id = ?
    """, (flock_id, g.user["id"])).fetchone()

    if flock is None:
        flash("Flock not found.", "error")
        return redirect(url_for("flock_list"))

    mortality = db.execute("""
        SELECT *
        FROM mortality_records
        WHERE flock_id = ?
        ORDER BY death_date DESC, id DESC
    """, (flock_id,)).fetchall()

    transfers = db.execute("""
        SELECT *
        FROM flock_transfers
        WHERE flock_id = ?
        ORDER BY transfer_date DESC, id DESC
    """, (flock_id,)).fetchall()

    total_mortality = db.execute("""
        SELECT COALESCE(SUM(quantity), 0) AS total
        FROM mortality_records
        WHERE flock_id = ?
    """, (flock_id,)).fetchone()["total"]

    age_days = None

    if flock["hatch_date"]:
        age_days = (
            date.today() -
            date.fromisoformat(flock["hatch_date"])
        ).days

    return render_template(
        "flock_detail.html",
        flock=flock,
        mortality=mortality,
        transfers=transfers,
        total_mortality=total_mortality,
        age_days=age_days,
        today=date.today().isoformat()
    )


# RECORD MORTALITY
@app.route(
    "/flocks/<int:flock_id>/mortality",
    methods=["POST"]
)
@login_required
def record_mortality(flock_id):

    db = get_db()

    flock = db.execute("""
        SELECT *
        FROM flocks
        WHERE id = ? AND user_id = ?
    """, (flock_id, g.user["id"])).fetchone()

    if flock is None:
        flash("Flock not found.", "error")
        return redirect(url_for("flock_list"))

    try:

        quantity = int(
            request.form.get("quantity", "")
        )

        death_date = request.form.get(
            "death_date", ""
        )

        cause = request.form.get(
            "cause", ""
        ).strip()

        notes = request.form.get(
            "notes", ""
        ).strip()

        recorded_date = date.fromisoformat(death_date)

        if quantity <= 0:
            raise ValueError

        if quantity > flock["current_quantity"]:
            flash(
                "Mortality cannot exceed the remaining flock population.",
                "error"
            )

        elif recorded_date > date.today():
            flash("Death date cannot be in the future.", "error")

        else:

            db.execute("""
                INSERT INTO mortality_records (
                    flock_id,
                    quantity,
                    death_date,
                    cause,
                    notes
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                flock_id,
                quantity,
                death_date,
                cause,
                notes
            ))

            db.execute("""
                UPDATE flocks
                SET current_quantity = current_quantity - ?
                WHERE id = ? AND user_id = ?
            """, (
                quantity,
                flock_id,
                g.user["id"]
            ))

            db.commit()

            flash(
                "Mortality record saved successfully.",
                "success"
            )

            return redirect(
                url_for("flock_detail", flock_id=flock_id)
            )

    except (ValueError, TypeError):
        flash("Enter valid mortality information.", "error")

    return redirect(
        url_for("flock_detail", flock_id=flock_id)
    )


# TRANSFER BIRDS BETWEEN HOUSES
@app.route(
    "/flocks/<int:flock_id>/transfer",
    methods=["POST"]
)
@login_required
def transfer_flock(flock_id):

    db = get_db()

    flock = db.execute("""
        SELECT *
        FROM flocks
        WHERE id = ? AND user_id = ?
    """, (flock_id, g.user["id"])).fetchone()

    if flock is None:
        flash("Flock not found.", "error")
        return redirect(url_for("flock_list"))

    try:

        quantity = int(
            request.form.get("quantity", "")
        )

        from_house = request.form.get(
            "from_house", ""
        ).strip()

        to_house = request.form.get(
            "to_house", ""
        ).strip()

        transfer_date = request.form.get(
            "transfer_date", ""
        )

        notes = request.form.get(
            "notes", ""
        ).strip()

        movement_date = date.fromisoformat(transfer_date)

        if quantity <= 0:
            raise ValueError

        if not from_house or not to_house:
            flash("Enter both poultry houses.", "error")

        elif from_house == to_house:
            flash("Choose two different poultry houses.", "error")

        elif from_house != (flock["house_name"] or ""):
            flash(
                "The source house does not match the flock's current house.",
                "error"
            )

        elif quantity > flock["current_quantity"]:
            flash("Transfer quantity exceeds available birds.", "error")
        elif quantity != flock["current_quantity"]:
            flash(
            "for now, transfer the entire batch."
            "partial batch transfers will be supported through batch splitting.", "error"
        )

        elif movement_date > date.today():
            flash("Transfer date cannot be in the future.", "error")

        else:

            db.execute("""
                INSERT INTO flock_transfers (
                    flock_id,
                    quantity,
                    from_house,
                    to_house,
                    transfer_date,
                    notes
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                flock_id,
                quantity,
                from_house,
                to_house,
                transfer_date,
                notes
            ))

            # Update the flock's current house.
            # A partial transfer is recorded in the history;
            # the flock remains assigned to the destination house.
            db.execute("""
                UPDATE flocks
                SET house_name = ?
                WHERE id = ? AND user_id = ?
            """, (
                to_house,
                flock_id,
                g.user["id"]
            ))

            db.commit()

            flash(
                "Flock transfer recorded successfully.",
                "success"
            )

            return redirect(
                url_for("flock_detail", flock_id=flock_id)
            )

    except (ValueError, TypeError):
        flash("Enter valid transfer information.", "error")

    return redirect(
        url_for("flock_detail", flock_id=flock_id)
    )
# --------------------------------
# FEED MANAGEMENT
# --------------------------------

@app.route("/feed")
@login_required
def feed_management():
    db = get_db()
    user_id = g.user["id"]

    feeds = db.execute("""
        SELECT
            p.*,
            COALESCE(purchases.total_purchased, 0) AS total_purchased,
            COALESCE(consumption.total_consumed, 0) AS total_consumed,
            COALESCE(purchases.total_purchased, 0)
              - COALESCE(consumption.total_consumed, 0) AS current_stock
        FROM feed_products p
        LEFT JOIN (
            SELECT feed_id, SUM(quantity_kg) AS total_purchased
            FROM feed_purchases
            WHERE user_id = ?
            GROUP BY feed_id
        ) purchases ON purchases.feed_id = p.id
        LEFT JOIN (
            SELECT feed_id, SUM(quantity_kg) AS total_consumed
            FROM feed_consumption
            WHERE user_id = ?
            GROUP BY feed_id
        ) consumption ON consumption.feed_id = p.id
        WHERE p.user_id = ?
        ORDER BY p.name
    """, (user_id, user_id, user_id)).fetchall()

    flocks = db.execute("""
        SELECT id, batch_number, current_quantity
        FROM flocks
        WHERE user_id = ?
        ORDER BY batch_number
    """, (user_id,)).fetchall()

    total_stock = sum(float(feed["current_stock"]) for feed in feeds)
    low_stock_count=sum(
        1 for feed in feeds if float(feed["current_stock"])
        <= float(feed["low_stock_level"])
    )

    return render_template(
        "feed_management.html",
        feeds=feeds,
        flocks=flocks,
        total_stock=total_stock,
         low_stock_count=low_stock_count,
        today=date.today().isoformat()
    )


@app.route("/feed/add", methods=["POST"])
@login_required
def add_feed_product():
    name = request.form.get("name", "").strip()
    low_stock_level = request.form.get("low_stock_level", "50").strip()

    try:
        low_stock_level = float(low_stock_level)
        if low_stock_level < 0:
            raise ValueError
    except ValueError:
        flash("Enter a valid minimum stock level.", "error")
        return redirect(url_for("feed_management"))

    if not name:
        flash("Feed name is required.", "error")
        return redirect(url_for("feed_management"))

    db = get_db()

    try:
        db.execute("""
            INSERT INTO feed_products (name, low_stock_level, user_id)
            VALUES (?, ?, ?)
        """, (name, low_stock_level, g.user["id"]))

        db.commit()
        flash("Feed product added successfully.", "success")

    except sqlite3.IntegrityError:
        flash("This feed product already exists.", "error")

    return redirect(url_for("feed_management"))


@app.route("/feed/purchase", methods=["POST"])
@login_required
def record_feed_purchase():
    feed_id = request.form.get("feed_id")
    quantity = request.form.get("quantity_kg")
    unit_cost = request.form.get("unit_cost")
    supplier = request.form.get("supplier", "").strip()
    purchase_date = request.form.get("purchase_date")

    try:
        feed_id = int(feed_id)
        quantity = float(quantity)
        unit_cost = float(unit_cost)
        date.fromisoformat(purchase_date)

        if quantity <= 0 or unit_cost < 0:
            raise ValueError

        if date.fromisoformat(purchase_date) > date.today():
            raise ValueError

    except (ValueError, TypeError):
        flash("Enter valid purchase details. Quantity must be above zero.", "error")
        return redirect(url_for("feed_management"))

    db = get_db()

    feed = db.execute("""
        SELECT id FROM feed_products
        WHERE id = ? AND user_id = ?
    """, (feed_id, g.user["id"])).fetchone()

    if not feed:
        flash("Selected feed product was not found.", "error")
        return redirect(url_for("feed_management"))

    db.execute("""
        INSERT INTO feed_purchases
        (feed_id, quantity_kg, unit_cost, supplier, purchase_date, user_id)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        feed_id, quantity, unit_cost, supplier,
        purchase_date, g.user["id"]
    ))

    db.commit()
    flash("Feed purchase recorded successfully.", "success")

    return redirect(url_for("feed_management"))


@app.route("/feed/consume", methods=["POST"])
@login_required
def record_feed_consumption():
    feed_id = request.form.get("feed_id")
    flock_id = request.form.get("flock_id")
    quantity = request.form.get("quantity_kg")
    consumption_date = request.form.get("consumption_date")
    notes = request.form.get("notes", "").strip()

    try:
        feed_id = int(feed_id)
        flock_id = int(flock_id)
        quantity = float(quantity)
        date.fromisoformat(consumption_date)

        if quantity <= 0:
            raise ValueError

        if date.fromisoformat(consumption_date) > date.today():
            raise ValueError

    except (ValueError, TypeError):
        flash("Enter valid feed consumption details.", "error")
        return redirect(url_for("feed_management"))

    db = get_db()
    user_id = g.user["id"]

    feed = db.execute("""
        SELECT id FROM feed_products
        WHERE id = ? AND user_id = ?
    """, (feed_id, user_id)).fetchone()

    flock = db.execute("""
        SELECT id FROM flocks
        WHERE id = ? AND user_id = ?
    """, (flock_id, user_id)).fetchone()

    if not feed or not flock:
        flash("The selected feed or flock was not found.", "error")
        return redirect(url_for("feed_management"))

    stock = db.execute("""
        SELECT
            COALESCE((
                SELECT SUM(quantity_kg)
                FROM feed_purchases
                WHERE feed_id = ? AND user_id = ?
            ), 0)
            -
            COALESCE((
                SELECT SUM(quantity_kg)
                FROM feed_consumption
                WHERE feed_id = ? AND user_id = ?
            ), 0) AS available
    """, (feed_id, user_id, feed_id, user_id)).fetchone()["available"]

    if quantity > stock:
        flash(
            f"Insufficient feed stock. Available: {stock:.2f} kg.",
            "error"
        )
        return redirect(url_for("feed_management"))

    db.execute("""
        INSERT INTO feed_consumption
        (feed_id, flock_id, quantity_kg, consumption_date, notes, user_id)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        feed_id, flock_id, quantity,
        consumption_date, notes, user_id
    ))

    db.commit()
    flash("Feed consumption recorded and stock updated.", "success")

    return redirect(url_for("feed_management"))
# --------------------------------
# INVENTORY MANAGEMENT
# --------------------------------

@app.route("/inventory")
@login_required
def inventory_management():
    db = get_db()
    user_id = g.user["id"]

    items = db.execute("""
        SELECT
            i.*,
            COALESCE(SUM(
                CASE
                    WHEN t.transaction_type = 'IN' THEN t.quantity
                    WHEN t.transaction_type = 'OUT' THEN -t.quantity
                    ELSE 0
                END
            ), 0) AS current_stock
        FROM inventory_items i
        LEFT JOIN inventory_transactions t
            ON t.item_id = i.id AND t.user_id = ?
        WHERE i.user_id = ?
        GROUP BY i.id
        ORDER BY i.item_name
    """, (user_id, user_id)).fetchall()

    low_stock_count = sum(
        1 for item in items
        if float(item["current_stock"]) <= float(item["low_stock_level"])
    )

    total_items = len(items)

    transactions = db.execute("""
        SELECT t.*, i.item_name, i.unit
        FROM inventory_transactions t
        JOIN inventory_items i ON i.id = t.item_id
        WHERE t.user_id = ?
        ORDER BY t.transaction_date DESC, t.id DESC
        LIMIT 20
    """, (user_id,)).fetchall()

    return render_template(
        "inventory_management.html",
        items=items,
        transactions=transactions,
        low_stock_count=low_stock_count,
        total_items=total_items,
        today=date.today().isoformat()
    )


@app.route("/inventory/add", methods=["POST"])
@login_required
def add_inventory_item():
    item_name = request.form.get("item_name", "").strip()
    category = request.form.get("category", "").strip()
    unit = request.form.get("unit", "").strip()
    low_stock = request.form.get("low_stock_level", "5").strip()

    try:
        low_stock = float(low_stock)
        if low_stock < 0:
            raise ValueError
    except ValueError:
        flash("Enter a valid low-stock level.", "error")
        return redirect(url_for("inventory_management"))

    if not item_name or not category or not unit:
        flash("Complete all required inventory item details.", "error")
        return redirect(url_for("inventory_management"))

    db = get_db()

    try:
        db.execute("""
            INSERT INTO inventory_items
            (item_name, category, unit, low_stock_level, user_id)
            VALUES (?, ?, ?, ?, ?)
        """, (
            item_name, category, unit,
            low_stock, g.user["id"]
        ))
        db.commit()
        flash("Inventory item added successfully.", "success")

    except sqlite3.IntegrityError:
        flash("This inventory item already exists.", "error")

    return redirect(url_for("inventory_management"))


@app.route("/inventory/transaction", methods=["POST"])
@login_required
def record_inventory_transaction():
    item_id = request.form.get("item_id")
    transaction_type = request.form.get("transaction_type", "").upper()
    quantity = request.form.get("quantity")
    unit_cost = request.form.get("unit_cost", "0")
    supplier = request.form.get("supplier", "").strip()
    transaction_date = request.form.get("transaction_date")
    notes = request.form.get("notes", "").strip()

    try:
        item_id = int(item_id)
        quantity = float(quantity)
        unit_cost = float(unit_cost)
        parsed_date = date.fromisoformat(transaction_date)

        if quantity <= 0 or unit_cost < 0:
            raise ValueError

        if parsed_date > date.today():
            raise ValueError

        if transaction_type not in ("IN", "OUT"):
            raise ValueError

    except (ValueError, TypeError):
        flash("Enter valid inventory transaction details.", "error")
        return redirect(url_for("inventory_management"))

    db = get_db()
    user_id = g.user["id"]

    item = db.execute("""
        SELECT id FROM inventory_items
        WHERE id = ? AND user_id = ?
    """, (item_id, user_id)).fetchone()

    if not item:
        flash("Inventory item not found.", "error")
        return redirect(url_for("inventory_management"))

    current_stock = db.execute("""
        SELECT COALESCE(SUM(
            CASE
                WHEN transaction_type = 'IN' THEN quantity
                WHEN transaction_type = 'OUT' THEN -quantity
                ELSE 0
            END
        ), 0)
        FROM inventory_transactions
        WHERE item_id = ? AND user_id = ?
    """, (item_id, user_id)).fetchone()[0]

    if transaction_type == "OUT" and quantity > current_stock:
        flash(
            f"Insufficient stock. Available: {current_stock}.",
            "error"
        )
        return redirect(url_for("inventory_management"))

    db.execute("""
        INSERT INTO inventory_transactions
        (item_id, transaction_type, quantity, unit_cost,
         supplier, transaction_date, notes, user_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        item_id, transaction_type, quantity, unit_cost,
        supplier, transaction_date, notes, user_id
    ))

    db.commit()

    if transaction_type == "IN":
        flash("Inventory stock added successfully.", "success")
    else:
        flash("Inventory stock usage recorded successfully.", "success")

    return redirect(url_for("inventory_management"))
# ==========================================
# STAGE 6: EGG PRODUCTION MANAGEMENT
# ==========================================

EGG_GRADES = ("Small", "Medium", "Large", "Extra Large")


def get_egg_stock(db, user_id):
    """Calculate available saleable eggs for each grade."""
    stock = {}

    grade_columns = {
        "Small": "small_eggs",
        "Medium": "medium_eggs",
        "Large": "large_eggs",
        "Extra Large": "extra_large_eggs"
    }

    for grade, column in grade_columns.items():
        produced = db.execute(f"""
            SELECT COALESCE(SUM({column}), 0)
            FROM egg_production
            WHERE user_id = ?
        """, (user_id,)).fetchone()[0]

        sold = db.execute("""
            SELECT COALESCE(SUM(quantity), 0)
            FROM egg_sales
            WHERE user_id = ? AND egg_grade = ?
        """, (user_id, grade)).fetchone()[0]

        stock[grade] = int(produced) - int(sold)

    return stock


@app.route("/eggs")
@login_required
def egg_production():
    db = get_db()
    user_id = g.user["id"]

    flocks = db.execute("""
        SELECT id, batch_number, current_quantity
        FROM flocks
        WHERE user_id = ?
        ORDER BY batch_number
    """, (user_id,)).fetchall()

    stock = get_egg_stock(db, user_id)

    today = date.today().isoformat()

    today_production = db.execute("""
        SELECT
            COALESCE(SUM(small_eggs), 0) AS small,
            COALESCE(SUM(medium_eggs), 0) AS medium,
            COALESCE(SUM(large_eggs), 0) AS large,
            COALESCE(SUM(extra_large_eggs), 0) AS extra_large,
            COALESCE(SUM(broken_eggs), 0) AS broken
        FROM egg_production
        WHERE user_id = ? AND production_date = ?
    """, (user_id, today)).fetchone()

    total_today = sum([
        today_production["small"],
        today_production["medium"],
        today_production["large"],
        today_production["extra_large"]
    ])

    sales_today = db.execute("""
        SELECT COALESCE(SUM(quantity * unit_price), 0)
        FROM egg_sales
        WHERE user_id = ? AND sale_date = ?
    """, (user_id, today)).fetchone()[0]

    monthly_sales = db.execute("""
        SELECT COALESCE(SUM(quantity * unit_price), 0)
        FROM egg_sales
        WHERE user_id = ?
          AND substr(sale_date, 1, 7) = ?
    """, (user_id, date.today().strftime("%Y-%m"))).fetchone()[0]

    production_history = db.execute("""
        SELECT
            p.*,
            f.batch_number,
            (
                p.small_eggs + p.medium_eggs +
                p.large_eggs + p.extra_large_eggs
            ) AS total_eggs
        FROM egg_production p
        JOIN flocks f ON f.id = p.flock_id
        WHERE p.user_id = ?
        ORDER BY p.production_date DESC, p.id DESC
        LIMIT 20
    """, (user_id,)).fetchall()

    sales_history = db.execute("""
        SELECT *
        FROM egg_sales
        WHERE user_id = ?
        ORDER BY sale_date DESC, id DESC
        LIMIT 20
    """, (user_id,)).fetchall()

    return render_template(
        "egg_production.html",
        flocks=flocks,
        stock=stock,
        today=today,
        today_production=today_production,
        total_today=total_today,
        sales_today=sales_today,
        monthly_sales=monthly_sales,
        production_history=production_history,
        sales_history=sales_history
    )


@app.route("/eggs/record", methods=["POST"])
@login_required
def record_egg_production():
    db = get_db()
    user_id = g.user["id"]

    try:
        flock_id = int(request.form.get("flock_id"))

        production_date = date.fromisoformat(
            request.form.get("production_date", "")
        )

        if production_date > date.today():
            raise ValueError

        small = int(request.form.get("small_eggs", 0))
        medium = int(request.form.get("medium_eggs", 0))
        large = int(request.form.get("large_eggs", 0))
        extra_large = int(request.form.get("extra_large_eggs", 0))
        broken = int(request.form.get("broken_eggs", 0))

        quantities = [small, medium, large, extra_large, broken]

        if any(quantity < 0 for quantity in quantities):
            raise ValueError

        total_eggs = sum(quantities)

        if total_eggs <= 0:
            raise ValueError

    except (ValueError, TypeError):
        flash("Enter valid egg collection quantities and date.", "error")
        return redirect(url_for("egg_production"))

    flock = db.execute("""
        SELECT id, current_quantity
        FROM flocks
        WHERE id = ? AND user_id = ?
    """, (flock_id, user_id)).fetchone()

    if not flock:
        flash("Selected flock was not found.", "error")
        return redirect(url_for("egg_production"))

    # Prevent recording more eggs than the flock's bird population
    # across all collection entries for the same day.
    existing = db.execute("""
        SELECT
            COALESCE(SUM(small_eggs + medium_eggs +
                         large_eggs + extra_large_eggs +
                         broken_eggs), 0)
        FROM egg_production
        WHERE flock_id = ? AND production_date = ? AND user_id = ?
    """, (flock_id, production_date.isoformat(), user_id)).fetchone()[0]

    if existing + total_eggs > flock["current_quantity"]:
        flash(
            "The total eggs recorded for this flock and date "
            "cannot exceed its current number of birds.",
            "error"
        )
        return redirect(url_for("egg_production"))

    db.execute("""
        INSERT INTO egg_production (
            flock_id, production_date,
            small_eggs, medium_eggs, large_eggs,
            extra_large_eggs, broken_eggs, notes, user_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        flock_id,
        production_date.isoformat(),
        small, medium, large, extra_large, broken,
        request.form.get("notes", "").strip(),
        user_id
    ))

    db.commit()

    flash("Daily egg production recorded successfully.", "success")
    return redirect(url_for("egg_production"))


@app.route("/eggs/sale", methods=["POST"])
@login_required
def record_egg_sale():
    db = get_db()
    user_id = g.user["id"]

    grade = request.form.get("egg_grade", "")
    customer = request.form.get("customer", "").strip()
    sale_date = request.form.get("sale_date", "")
    notes = request.form.get("notes", "").strip()

    try:
        quantity = int(request.form.get("quantity", 0))
        unit_price = float(request.form.get("unit_price", 0))
        parsed_date = date.fromisoformat(sale_date)

        if grade not in EGG_GRADES:
            raise ValueError

        if quantity <= 0 or unit_price < 0:
            raise ValueError

        if parsed_date > date.today():
            raise ValueError

    except (ValueError, TypeError):
        flash("Enter valid egg sale details.", "error")
        return redirect(url_for("egg_production"))

    stock = get_egg_stock(db, user_id)

    if quantity > stock[grade]:
        flash(
            f"Insufficient {grade} egg stock. "
            f"Available: {stock[grade]} eggs.",
            "error"
        )
        return redirect(url_for("egg_production"))

    db.execute("""
        INSERT INTO egg_sales (
            egg_grade, quantity, unit_price,
            customer, sale_date, notes, user_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        grade, quantity, unit_price,
        customer, sale_date, notes, user_id
    ))

    db.commit()

    flash("Egg sale recorded successfully.", "success")
    return redirect(url_for("egg_production"))


@app.route("/eggs/reports")
@login_required
def egg_reports():
    db = get_db()
    user_id = g.user["id"]

    daily_reports = db.execute("""
        SELECT
            production_date,
            SUM(small_eggs + medium_eggs + large_eggs +
                extra_large_eggs) AS saleable_eggs,
            SUM(broken_eggs) AS broken_eggs
        FROM egg_production
        WHERE user_id = ?
        GROUP BY production_date
        ORDER BY production_date DESC
        LIMIT 30
    """, (user_id,)).fetchall()

    grade_reports = db.execute("""
        SELECT
            egg_grade,
            SUM(quantity) AS eggs_sold,
            SUM(quantity * unit_price) AS revenue
        FROM egg_sales
        WHERE user_id = ?
        GROUP BY egg_grade
        ORDER BY egg_grade
    """, (user_id,)).fetchall()

    total_produced = db.execute("""
        SELECT COALESCE(SUM(
            small_eggs + medium_eggs + large_eggs + extra_large_eggs
        ), 0)
        FROM egg_production
        WHERE user_id = ?
    """, (user_id,)).fetchone()[0]

    total_broken = db.execute("""
        SELECT COALESCE(SUM(broken_eggs), 0)
        FROM egg_production
        WHERE user_id = ?
    """, (user_id,)).fetchone()[0]

    total_revenue = db.execute("""
        SELECT COALESCE(SUM(quantity * unit_price), 0)
        FROM egg_sales
        WHERE user_id = ?
    """, (user_id,)).fetchone()[0]

    total_sold = db.execute("""
        SELECT COALESCE(SUM(quantity), 0)
        FROM egg_sales
        WHERE user_id = ?
    """, (user_id,)).fetchone()[0]

    stock = get_egg_stock(db, user_id)

    return render_template(
        "egg_reports.html",
        daily_reports=daily_reports,
        grade_reports=grade_reports,
        total_produced=total_produced,
        total_broken=total_broken,
        total_revenue=total_revenue,
        total_sold=total_sold,
        stock=stock
    )
# ==========================================
# STAGE 7: FINANCIAL MANAGEMENT
# ==========================================

@app.route("/finance")
@login_required
def financial_management():

    db = get_db()
    user_id = session["user_id"]

    records = db.execute("""
        SELECT *
        FROM financial_records
        WHERE user_id = ?
        ORDER BY transaction_date DESC, id DESC
    """, (user_id,)).fetchall()

    # Other income
    other_income = db.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM financial_records
        WHERE user_id = ? AND record_type = 'income'
    """, (user_id,)).fetchone()[0]

    # Other expenses
    other_expenses = db.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM financial_records
        WHERE user_id = ? AND record_type = 'expense'
    """, (user_id,)).fetchone()[0]

    # Egg sales income
    egg_income = db.execute("""
        SELECT COALESCE(SUM(quantity * unit_price), 0)
        FROM egg_sales
        WHERE user_id = ?
    """, (user_id,)).fetchone()[0]

    # Feed purchase expenses
    feed_expenses = db.execute("""
        SELECT COALESCE(SUM(quantity_kg * unit_cost), 0)
        FROM feed_purchases
        WHERE user_id = ?
    """, (user_id,)).fetchone()[0]

    total_income = other_income + egg_income
    total_expenses = other_expenses + feed_expenses
    net_profit = total_income - total_expenses

    return render_template(
        "financial_management.html",
        records=records,
        total_income=total_income,
        total_expenses=total_expenses,
        net_profit=net_profit,
        today=date.today().isoformat()
    )


@app.route("/finance/add", methods=["POST"])
@login_required
def add_financial_record():

    db = get_db()
    user_id = session["user_id"]

    record_type = request.form.get("record_type", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    amount = request.form.get("amount", "").strip()
    transaction_date = request.form.get("transaction_date", "").strip()
    payment_method = request.form.get("payment_method", "").strip()
    reference_number = request.form.get("reference_number", "").strip()
    notes = request.form.get("notes", "").strip()

    if record_type not in ("income", "expense"):
        flash("Please select a valid transaction type.", "danger")
        return redirect(url_for("financial_management"))

    if not category or not amount or not transaction_date:
        flash("Please fill in all required fields.", "danger")
        return redirect(url_for("financial_management"))

    try:
        amount = float(amount)

        if amount <= 0:
            raise ValueError

    except ValueError:
        flash("Please enter a valid amount greater than zero.", "danger")
        return redirect(url_for("financial_management"))

    db.execute("""
        INSERT INTO financial_records (
            record_type,
            category,
            description,
            amount,
            transaction_date,
            payment_method,
            reference_number,
            notes,
            user_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        record_type,
        category,
        description,
        amount,
        transaction_date,
        payment_method,
        reference_number,
        notes,
        user_id
    ))

    db.commit()

    flash("Financial record saved successfully.", "success")
    return redirect(url_for("financial_management"))


@app.route("/finance/reports")
@login_required
def financial_reports():

    db = get_db()
    user_id = session["user_id"]

    # Other income
    other_income = db.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM financial_records
        WHERE user_id = ? AND record_type = 'income'
    """, (user_id,)).fetchone()[0]

    # Other expenses
    other_expenses = db.execute("""
        SELECT COALESCE(SUM(amount), 0)
        FROM financial_records
        WHERE user_id = ? AND record_type = 'expense'
    """, (user_id,)).fetchone()[0]

    # Egg sales
    egg_income = db.execute("""
        SELECT COALESCE(SUM(quantity * unit_price), 0)
        FROM egg_sales
        WHERE user_id = ?
    """, (user_id,)).fetchone()[0]

    # Feed purchases
    feed_expenses = db.execute("""
        SELECT COALESCE(SUM(quantity_kg * unit_cost), 0)
        FROM feed_purchases
        WHERE user_id = ?
    """, (user_id,)).fetchone()[0]

    total_income = other_income + egg_income
    total_expenses = other_expenses + feed_expenses

    net_profit = total_income - total_expenses

    records = db.execute("""
        SELECT *
        FROM financial_records
        WHERE user_id = ?
        ORDER BY transaction_date DESC
    """, (user_id,)).fetchall()

    return render_template(
        "financial_reports.html",
        other_income=other_income,
        other_expenses=other_expenses,
        egg_income=egg_income,
        feed_expenses=feed_expenses,
        total_income=total_income,
        total_expenses=total_expenses,
        net_profit=net_profit,
        records=records
    )
# ==========================================
# SALES AND CUSTOMERS MODULE
# ==========================================

# SALES AND CUSTOMERS DASHBOARD

@app.route("/sales-customers")
@login_required
def sales_customers():

    db = get_db()
    user_id = g.user["id"]

    customers = db.execute("""
        SELECT *
        FROM customers
        ORDER BY name ASC
    """).fetchall()

    sales = db.execute("""
        SELECT
            egg_sales.*,
            COALESCE(
                customers.name,
                egg_sales.customer,
                'Walk-in Customer'
            ) AS customer_name
        FROM egg_sales
        LEFT JOIN customers
            ON egg_sales.customer_id = customers.id
        WHERE egg_sales.user_id = ?
        ORDER BY egg_sales.sale_date DESC, egg_sales.id DESC
    """, (user_id,)).fetchall()

    summary = db.execute("""
        SELECT
            COALESCE(SUM(total_amount), 0) AS total_sales,
            COALESCE(SUM(amount_paid), 0) AS total_paid,
            COALESCE(SUM(balance), 0) AS total_balance
        FROM egg_sales
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    return render_template(
        "sales_customers.html",
        customers=customers,
        sales=sales,
        summary=summary,
        today=date.today().isoformat()
    )


# ADD CUSTOMER

@app.route("/customers/add", methods=["POST"])
@login_required
def add_customer():

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()

    if not name:

        flash("Customer name is required.", "error")

        return redirect(url_for("sales_customers"))

    db = get_db()

    db.execute("""
        INSERT INTO customers (
            name,
            phone,
            email,
            address
        )
        VALUES (?, ?, ?, ?)
    """, (
        name,
        phone,
        email,
        address
    ))

    db.commit()

    flash("Customer registered successfully!", "success")

    return redirect(url_for("sales_customers"))


# RECORD EGG SALE

@app.route("/sales/add", methods=["POST"])
@login_required
def add_egg_sale():

    db = get_db()

    try:

        customer_id = int(request.form.get("customer_id", ""))

        quantity = int(
            request.form.get("quantity_trays", "")
        )

        price = float(
            request.form.get("price_per_tray", "")
        )

        amount_paid = float(
            request.form.get("amount_paid", "0")
        )

        sale_date = request.form.get("sale_date", "")

        egg_grade = request.form.get(
            "egg_grade", "Mixed"
        ).strip() or "Mixed"

        notes = request.form.get(
            "notes", ""
        ).strip()

        # VALIDATION

        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")

        if price <= 0:
            raise ValueError("Price must be greater than zero.")

        if amount_paid < 0:
            raise ValueError("Payment cannot be negative.")

        if not sale_date:
            raise ValueError("Sale date is required.")

        recorded_date = date.fromisoformat(sale_date)

        if recorded_date > date.today():
            raise ValueError("Sale date cannot be in the future.")

        customer = db.execute("""
            SELECT id, name
            FROM customers
            WHERE id = ?
        """, (customer_id,)).fetchone()

        if customer is None:
            raise ValueError("Please select a valid customer.")

        total = quantity * price

        if amount_paid > total:
            raise ValueError(
                "Amount paid cannot exceed total sales."
            )

        balance = total - amount_paid

        # INSERT INTO EXISTING EGG SALES TABLE
        # Both old and new columns are populated.

        db.execute("""
            INSERT INTO egg_sales (
                egg_grade,
                quantity,
                unit_price,
                customer,
                sale_date,
                notes,
                user_id,
                customer_id,
                quantity_trays,
                price_per_tray,
                total_amount,
                amount_paid,
                balance
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            egg_grade,
            quantity,
            price,
            customer["name"],
            sale_date,
            notes,
            g.user["id"],
            customer_id,
            quantity,
            price,
            total,
            amount_paid,
            balance
        ))

        db.commit()

        flash("Egg sale recorded successfully!", "success")

    except (ValueError, TypeError) as error:

        db.rollback()

        flash(str(error), "error")

    return redirect(url_for("sales_customers"))


# RECORD ADDITIONAL CUSTOMER PAYMENT

@app.route(
    "/sales/<int:sale_id>/payment",
    methods=["POST"]
)
@login_required
def record_sale_payment(sale_id):

    db = get_db()

    try:

        payment = float(
            request.form.get("payment", "")
        )

        if payment <= 0:
            raise ValueError("Enter a valid payment amount.")

        sale = db.execute("""
            SELECT *
            FROM egg_sales
            WHERE id = ? AND user_id = ?
        """, (
            sale_id,
            g.user["id"]
        )).fetchone()

        if sale is None:
            raise ValueError("Sale record not found.")

        if payment > sale["balance"]:
            raise ValueError(
                "Payment cannot exceed the outstanding balance."
            )

        db.execute("""
            UPDATE egg_sales
            SET
                amount_paid = amount_paid + ?,
                balance = balance - ?
            WHERE id = ? AND user_id = ?
        """, (
            payment,
            payment,
            sale_id,
            g.user["id"]
        ))

        db.commit()

        flash("Customer payment recorded successfully!", "success")

    except (ValueError, TypeError) as error:

        db.rollback()

        flash(str(error), "error")

    return redirect(url_for("sales_customers"))
# ==========================================
# HEALTH AND VACCINATION MANAGEMENT
# ==========================================

@app.route("/health-vaccination")
@login_required
def health_vaccination():

    db = get_db()
    user_id = g.user["id"]

    flocks = db.execute("""
        SELECT id, batch_number, current_quantity
        FROM flocks
        WHERE user_id = ?
        ORDER BY batch_number
    """, (user_id,)).fetchall()

    records = db.execute("""
        SELECT
            h.*,
            f.batch_number
        FROM health_records h
        JOIN flocks f ON f.id = h.flock_id
        WHERE h.user_id = ?
        ORDER BY h.record_date DESC, h.id DESC
    """, (user_id,)).fetchall()

    vaccination_count = db.execute("""
        SELECT COUNT(*)
        FROM health_records
        WHERE user_id = ?
        AND record_type = 'Vaccination'
    """, (user_id,)).fetchone()[0]

    treatment_count = db.execute("""
        SELECT COUNT(*)
        FROM health_records
        WHERE user_id = ?
        AND record_type = 'Treatment'
    """, (user_id,)).fetchone()[0]

    disease_count = db.execute("""
        SELECT COUNT(*)
        FROM health_records
        WHERE user_id = ?
        AND record_type = 'Disease'
    """, (user_id,)).fetchone()[0]

    upcoming = db.execute("""
        SELECT h.*, f.batch_number
        FROM health_records h
        JOIN flocks f ON f.id = h.flock_id
        WHERE h.user_id = ?
        AND h.next_due_date >= ?
        ORDER BY h.next_due_date ASC
    """, (user_id, date.today().isoformat())).fetchall()

    return render_template(
        "health_vaccination.html",
        flocks=flocks,
        records=records,
        vaccination_count=vaccination_count,
        treatment_count=treatment_count,
        disease_count=disease_count,
        upcoming=upcoming,
        today=date.today().isoformat()
    )


@app.route("/health-vaccination/add", methods=["POST"])
@login_required
def add_health_record():

    db = get_db()
    user_id = g.user["id"]

    try:
        flock_id = int(request.form.get("flock_id", ""))

        record_type = request.form.get(
            "record_type", ""
        ).strip()

        record_date = date.fromisoformat(
            request.form.get("record_date", "")
        )

        product_name = request.form.get(
            "product_name", ""
        ).strip()

        dosage = request.form.get(
            "dosage", ""
        ).strip()

        affected_birds = int(
            request.form.get("affected_birds", "0")
        )

        symptoms = request.form.get(
            "symptoms", ""
        ).strip()

        action_taken = request.form.get(
            "action_taken", ""
        ).strip()

        next_due_date = request.form.get(
            "next_due_date", ""
        ).strip()

        administered_by = request.form.get(
            "administered_by", ""
        ).strip()

        notes = request.form.get(
            "notes", ""
        ).strip()

        if record_type not in (
            "Vaccination", "Treatment", "Disease"
        ):
            raise ValueError("Select a valid record type.")

        if record_date > date.today():
            raise ValueError("Record date cannot be in the future.")

        if affected_birds < 0:
            raise ValueError("Affected birds cannot be negative.")

        if next_due_date:
            due = date.fromisoformat(next_due_date)

            if due < record_date:
                raise ValueError(
                    "Next due date cannot be before the record date."
                )

    except (ValueError, TypeError) as error:
        flash(str(error) or "Enter valid health record details.", "error")
        return redirect(url_for("health_vaccination"))

    flock = db.execute("""
        SELECT id
        FROM flocks
        WHERE id = ? AND user_id = ?
    """, (flock_id, user_id)).fetchone()

    if not flock:
        flash("Selected flock was not found.", "error")
        return redirect(url_for("health_vaccination"))

    db.execute("""
        INSERT INTO health_records (
            flock_id,
            record_type,
            record_date,
            product_name,
            dosage,
            affected_birds,
            symptoms,
            action_taken,
            next_due_date,
            administered_by,
            notes,
            user_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        flock_id,
        record_type,
        record_date.isoformat(),
        product_name,
        dosage,
        affected_birds,
        symptoms,
        action_taken,
        next_due_date or None,
        administered_by,
        notes,
        user_id
    ))

    db.commit()

    flash("Health record saved successfully!", "success")

    return redirect(url_for("health_vaccination"))
if __name__ == "__main__":
    
    app.run(debug=True)