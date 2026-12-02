from flask import Blueprint, render_template

website_bp = Blueprint(
    "website",
    __name__
)


# PUBLIC WEBSITE HOMEPAGE
@website_bp.route("/")
def home():
    return render_template("public_home.html")


# ABOUT POULTRYPRO
@website_bp.route("/about")
def about():
    return render_template("public_about.html")


# POULTRY PRODUCTS
@website_bp.route("/products")
def products():
    return render_template("public_products.html")


# CONTACT
@website_bp.route("/contact")
def contact():
    return render_template("public_contact.html")