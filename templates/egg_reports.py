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