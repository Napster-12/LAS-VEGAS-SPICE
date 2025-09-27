import hashlib
import urllib.parse
from flask import Flask, render_template, request, flash, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_mail import Mail, Message
import os, json

app = Flask(__name__)

# ---------------- CONFIG ----------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, 'instance')
if not os.path.exists(INSTANCE_DIR):
    os.makedirs(INSTANCE_DIR)

app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{os.path.join(INSTANCE_DIR, "shop.db")}'
app.config['SECRET_KEY'] = 'change-me'
db = SQLAlchemy(app)

# Mail setup
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'codnellsmall@gmail.com'
app.config['MAIL_PASSWORD'] = 'mrmxmmomvhvfqoee'  # Gmail App Password
app.config['MAIL_DEFAULT_SENDER'] = ("Las Vegas Store", 'codnellsmall@gmail.com')
mail = Mail(app)

# ---------------- PAYFAST CONFIG ----------------
PAYFAST_MERCHANT_ID = "31846975"
PAYFAST_MERCHANT_KEY = "tnp7pzlffjoaf"
PAYFAST_PASSPHRASE = ""  # optional
PAYFAST_URL = "https://www.payfast.co.za/eng/process"  # Live

RETURN_URL = "http://127.0.0.1:5000/payfast/return"
CANCEL_URL = "http://127.0.0.1:5000/payfast/cancel"
NOTIFY_URL = "http://127.0.0.1:5000/payfast/notify"

# ---------------- MODELS ----------------
class MenuItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255))
    price = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, default=100)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    items_json = db.Column(db.Text, nullable=False)
    total = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='pending')
    customer_json = db.Column(db.Text)

# ---------------- PAYFAST UTILS ----------------
def generate_signature(data: dict) -> str:
    """Generate PayFast signature with passphrase."""
    sorted_items = sorted((k, v) for k, v in data.items() if v != "")
    query_string = urllib.parse.urlencode(sorted_items)
    if PAYFAST_PASSPHRASE:
        query_string += f"&passphrase={PAYFAST_PASSPHRASE}"
    return hashlib.md5(query_string.encode("utf-8")).hexdigest()

# ---------------- ROUTES ----------------
@app.route('/')
def home():
    return render_template('home.html')

@app.route('/menu')
def menu():
    items = MenuItem.query.all()
    return render_template('menu.html', items=items)

@app.route('/cart')
def cart():
    return render_template('cart.html')

@app.route('/checkout', methods=['GET','POST'])
def checkout():
    if request.method == 'POST':
        items = request.form.get('cart_data')
        total = request.form.get('total')
        client_name = request.form.get('client_name')
        client_email = request.form.get('client_email')
        client_phone = request.form.get('client_phone')
        client_address = request.form.get('client_address')

        if not items or not total or not client_name or not client_email or not client_address:
            flash("⚠️ All required fields must be filled in.")
            return redirect(url_for('checkout'))

        # Save order
        order = Order(
            items_json=items,
            total=float(total),
            customer_json=json.dumps({
                "name": client_name,
                "email": client_email,
                "phone": client_phone,
                "address": client_address
            })
        )
        db.session.add(order)
        db.session.commit()

        # Build PayFast form data
        payfast_data = {
            "merchant_id": PAYFAST_MERCHANT_ID,
            "merchant_key": PAYFAST_MERCHANT_KEY,
            "return_url": RETURN_URL,
            "cancel_url": CANCEL_URL,
            "notify_url": NOTIFY_URL,
            "m_payment_id": str(order.id),
            "amount": f"{float(total):.2f}",
            "item_name": f"Order {order.id}",
            "email_address": client_email,
            "name_first": client_name.split(" ")[0],
            "name_last": client_name.split(" ")[-1],
        }

        payfast_data["signature"] = generate_signature(payfast_data)

        # Auto-submit form to PayFast
        form_html = f"""
        <html><body onload="document.forms[0].submit()">
        <form action="{PAYFAST_URL}" method="post">
        {''.join([f'<input type="hidden" name="{k}" value="{v}">' for k,v in payfast_data.items()])}
        </form>
        <p>Redirecting to PayFast for secure payment...</p>
        </body></html>
        """
        return form_html

    return render_template('checkout.html')

# PayFast callbacks
@app.route('/payfast/return')
def payfast_return():
    flash("✅ Payment successful! Thank you for your order.")
    return redirect(url_for('home'))

@app.route('/payfast/cancel')
def payfast_cancel():
    flash("❌ Payment cancelled.")
    return redirect(url_for('checkout'))

@app.route('/payfast/notify', methods=['POST'])
def payfast_notify():
    data = request.form.to_dict()
    order_id = data.get("m_payment_id")
    payment_status = data.get("payment_status")

    order = Order.query.get(order_id)
    if order:
        order.status = payment_status
        db.session.commit()

    return "OK", 200

# API routes (optional)
@app.route('/api/menu')
def api_menu():
    items = MenuItem.query.all()
    return json.dumps([{
        'id': i.id, 'name': i.name, 'description': i.description, 'price': i.price, 'stock': i.stock
    } for i in items])

@app.route('/api/orders', methods=['POST'])
def api_create_order():
    data = request.json
    order = Order(
        items_json=json.dumps(data.get('items', [])),
        total=data.get('total', 0),
        customer_json=json.dumps(data.get('customer', {}))
    )
    db.session.add(order)
    db.session.commit()
    return json.dumps({'id': order.id, 'status': 'created'})

# ---------------- START ----------------
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
