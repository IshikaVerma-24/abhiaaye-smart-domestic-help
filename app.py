from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from werkzeug.security import check_password_hash
from database import init_db, get_db
from functools import wraps
from datetime import datetime
import os
import hmac
import hashlib
import requests

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "pronto-demo-secret-key-change-me")

# -----------------------------
# Razorpay configuration
# -----------------------------
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
RAZORPAY_ROUTE_ENABLED = os.getenv("RAZORPAY_ROUTE_ENABLED", "false").lower() == "true"
PLATFORM_COMMISSION_PERCENT = 10
RAZORPAY_API = "https://api.razorpay.com/v1"

# Demo service prices. Values are in INR.
TASK_PRICES = {
    "Cleaning": 500,
    "Cooking": 600,
    "Utensil cleaning": 300,
    "Full-time domestic help": 1500,
    "Other household work": 500,
}

init_db()


def login_required(role=None):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                return jsonify({"error": "Unauthorized"}), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def razorpay_ready():
    return bool(RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET)


def razorpay_request(method, path, payload=None):
    if not razorpay_ready():
        raise RuntimeError("Razorpay keys are not configured")

    response = requests.request(
        method,
        RAZORPAY_API + path,
        auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET),
        json=payload,
        timeout=20,
    )
    if not response.ok:
        try:
            detail = response.json()
        except Exception:
            detail = {"description": response.text}
        raise RuntimeError(detail.get("error", {}).get("description", "Razorpay API error"))
    return response.json()


@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = request.get_json(silent=True) or request.form
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        db.close()

        if not user or not check_password_hash(user["password"], password):
            return jsonify({"success": False, "message": "Invalid email or password"}), 401

        session["user_id"] = user["id"]
        session["name"] = user["name"]
        session["role"] = user["role"]
        return jsonify({"success": True, "role": user["role"]})

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required()
def dashboard():
    return render_template(f"{session['role']}.html", name=session["name"])


@app.route("/api/me")
@login_required()
def me():
    db = get_db()
    user = db.execute(
        "SELECT id,name,email,role,phone,is_online,latitude,longitude FROM users WHERE id=?",
        (session["user_id"],)
    ).fetchone()
    db.close()
    return jsonify(dict(user))


@app.route("/api/helpers")
@login_required("customer")
def helpers():
    db = get_db()
    rows = db.execute("""
        SELECT id,name,phone,is_online,latitude,longitude
        FROM users
        WHERE role='helper' AND is_online=1
        ORDER BY name
    """).fetchall()
    db.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/availability", methods=["POST"])
@login_required("helper")
def availability():
    data = request.get_json() or {}
    online = 1 if data.get("online") else 0
    db = get_db()
    db.execute("UPDATE users SET is_online=? WHERE id=?", (online, session["user_id"]))
    db.commit()
    db.close()
    return jsonify({"success": True, "is_online": online})


@app.route("/api/location", methods=["POST"])
@login_required()
def update_location():
    data = request.get_json() or {}
    lat = data.get("latitude")
    lng = data.get("longitude")
    if lat is None or lng is None:
        return jsonify({"success": False, "message": "Location missing"}), 400

    db = get_db()
    db.execute(
        "UPDATE users SET latitude=?, longitude=?, last_location_update=? WHERE id=?",
        (lat, lng, datetime.now().isoformat(timespec="seconds"), session["user_id"])
    )
    db.commit()
    db.close()
    return jsonify({"success": True})


@app.route("/api/bookings", methods=["POST"])
@login_required("customer")
def create_booking():
    data = request.get_json() or {}
    helper_id = data.get("helper_id")
    task = data.get("task", "Domestic help")
    address = data.get("address", "")

    if not helper_id:
        return jsonify({"success": False, "message": "Please select a helper"}), 400

    if task not in TASK_PRICES:
        return jsonify({"success": False, "message": "Invalid task"}), 400

    amount_paise = TASK_PRICES[task] * 100

    db = get_db()
    helper = db.execute(
        "SELECT id,is_online FROM users WHERE id=? AND role='helper'", (helper_id,)
    ).fetchone()

    if not helper or not helper["is_online"]:
        db.close()
        return jsonify({"success": False, "message": "Helper is not online"}), 400

    cur = db.execute("""
        INSERT INTO bookings
        (customer_id, helper_id, task, address, status, created_at,
         amount_paise, payment_status, settlement_status)
        VALUES (?, ?, ?, ?, 'Requested', ?, ?, 'UNPAID', 'NOT_STARTED')
    """, (
        session["user_id"], helper_id, task, address,
        datetime.now().isoformat(timespec="seconds"), amount_paise
    ))
    booking_id = cur.lastrowid
    db.commit()
    db.close()

    return jsonify({
        "success": True,
        "booking_id": booking_id,
        "amount": TASK_PRICES[task],
        "message": f"Booking #{booking_id} created. Pay after helper accepts."
    })


@app.route("/api/bookings")
@login_required()
def bookings():
    db = get_db()
    if session["role"] == "customer":
        rows = db.execute("""
            SELECT b.*, u.name AS helper_name, u.phone AS helper_phone,
                   u.latitude AS helper_latitude, u.longitude AS helper_longitude
            FROM bookings b
            JOIN users u ON u.id=b.helper_id
            WHERE b.customer_id=?
            ORDER BY b.id DESC
        """, (session["user_id"],)).fetchall()
    else:
        rows = db.execute("""
            SELECT b.*, u.name AS customer_name, u.phone AS customer_phone,
                   u.latitude AS helper_latitude, u.longitude AS helper_longitude
            FROM bookings b
            JOIN users u ON u.id=b.customer_id
            WHERE b.helper_id=?
            ORDER BY b.id DESC
        """, (session["user_id"],)).fetchall()
    db.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/bookings/<int:booking_id>/decision", methods=["POST"])
@login_required("helper")
def booking_decision(booking_id):
    data = request.get_json() or {}
    decision = data.get("decision")

    if decision not in ("accept", "decline"):
        return jsonify({"success": False, "message": "Invalid decision"}), 400

    db = get_db()
    booking = db.execute(
        "SELECT * FROM bookings WHERE id=? AND helper_id=?",
        (booking_id, session["user_id"])
    ).fetchone()

    if not booking:
        db.close()
        return jsonify({"success": False, "message": "Booking not found"}), 404

    status = "Accepted" if decision == "accept" else "Declined"
    db.execute("UPDATE bookings SET status=?, updated_at=? WHERE id=?",
               (status, datetime.now().isoformat(timespec="seconds"), booking_id))
    db.commit()
    db.close()
    return jsonify({"success": True, "status": status, "message": f"Booking {status.lower()} successfully"})


@app.route("/api/bookings/<int:booking_id>/status", methods=["POST"])
@login_required()
def booking_status(booking_id):
    data = request.get_json() or {}
    status = data.get("status")
    allowed = ["Accepted", "On the way", "Arrived", "Job started", "Completed"]

    if status not in allowed:
        return jsonify({"success": False, "message": "Invalid status"}), 400

    db = get_db()
    booking = db.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()

    if not booking:
        db.close()
        return jsonify({"success": False, "message": "Booking not found"}), 404

    if session["role"] == "helper" and booking["helper_id"] != session["user_id"]:
        db.close()
        return jsonify({"success": False, "message": "Unauthorized"}), 403
    if session["role"] == "customer" and booking["customer_id"] != session["user_id"]:
        db.close()
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    db.execute("UPDATE bookings SET status=?, updated_at=? WHERE id=?",
               (status, datetime.now().isoformat(timespec="seconds"), booking_id))
    db.commit()
    db.close()
    return jsonify({"success": True, "status": status})


# -----------------------------
# Payment Gateway
# -----------------------------
@app.route("/api/payments/config")
@login_required("customer")
def payment_config():
    return jsonify({
        "configured": razorpay_ready(),
        "key_id": RAZORPAY_KEY_ID,
        "commission_percent": PLATFORM_COMMISSION_PERCENT,
        "upi_only": True,
    })


@app.route("/api/payments/order/<int:booking_id>", methods=["POST"])
@login_required("customer")
def create_payment_order(booking_id):
    if not razorpay_ready():
        return jsonify({
            "success": False,
            "message": "Razorpay Test Keys are not configured yet. Add them to your terminal environment."
        }), 503

    db = get_db()
    booking = db.execute("""
        SELECT b.*, c.name AS customer_name, c.email AS customer_email, c.phone AS customer_phone,
               h.name AS helper_name
        FROM bookings b
        JOIN users c ON c.id=b.customer_id
        JOIN users h ON h.id=b.helper_id
        WHERE b.id=? AND b.customer_id=?
    """, (booking_id, session["user_id"])).fetchone()

    if not booking:
        db.close()
        return jsonify({"success": False, "message": "Booking not found"}), 404

    if booking["status"] != "Accepted":
        db.close()
        return jsonify({"success": False, "message": "Payment becomes available after the helper accepts the booking."}), 400

    if booking["payment_status"] == "PAID":
        db.close()
        return jsonify({"success": False, "message": "This booking is already paid."}), 400

    try:
        order = razorpay_request("POST", "/orders", {
            "amount": int(booking["amount_paise"]),
            "currency": "INR",
            "receipt": f"PRONTO-{booking_id}",
            "notes": {
                "booking_id": str(booking_id),
                "helper": booking["helper_name"],
                "platform": "Pronto Smart Domestic Help",
            },
        })
    except Exception as exc:
        db.close()
        return jsonify({"success": False, "message": str(exc)}), 502

    db.execute("UPDATE bookings SET razorpay_order_id=? WHERE id=?", (order["id"], booking_id))
    db.commit()
    db.close()

    total = int(booking["amount_paise"])
    commission = round(total * PLATFORM_COMMISSION_PERCENT / 100)
    helper_amount = total - commission

    return jsonify({
        "success": True,
        "key_id": RAZORPAY_KEY_ID,
        "order_id": order["id"],
        "amount": total,
        "currency": "INR",
        "booking_id": booking_id,
        "customer_name": booking["customer_name"],
        "customer_email": booking["customer_email"],
        "customer_phone": booking["customer_phone"],
        "commission": commission,
        "helper_amount": helper_amount,
    })


@app.route("/api/payments/verify", methods=["POST"])
@login_required("customer")
def verify_payment():
    data = request.get_json() or {}
    booking_id = data.get("booking_id")
    payment_id = data.get("razorpay_payment_id")
    received_order_id = data.get("razorpay_order_id")
    received_signature = data.get("razorpay_signature")

    if not all([booking_id, payment_id, received_order_id, received_signature]):
        return jsonify({"success": False, "message": "Incomplete payment response"}), 400

    db = get_db()
    booking = db.execute("""
        SELECT b.*, h.razorpay_account_id, h.name AS helper_name
        FROM bookings b
        JOIN users h ON h.id=b.helper_id
        WHERE b.id=? AND b.customer_id=?
    """, (booking_id, session["user_id"])).fetchone()

    if not booking:
        db.close()
        return jsonify({"success": False, "message": "Booking not found"}), 404

    # Important: use our stored order id, not a browser-supplied order id.
    stored_order_id = booking["razorpay_order_id"]
    if not stored_order_id or received_order_id != stored_order_id:
        db.close()
        return jsonify({"success": False, "message": "Payment order mismatch"}), 400

    body = f"{stored_order_id}|{payment_id}".encode()
    expected_signature = hmac.new(
        RAZORPAY_KEY_SECRET.encode(), body, hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_signature, received_signature):
        db.close()
        return jsonify({"success": False, "message": "Payment signature verification failed"}), 400

    # Confirm the payment server-to-server before marking the booking paid.
    try:
        payment = razorpay_request("GET", f"/payments/{payment_id}")
    except Exception as exc:
        db.close()
        return jsonify({"success": False, "message": f"Could not verify payment with Razorpay: {exc}"}), 502

    if payment.get("status") != "captured":
        db.close()
        return jsonify({"success": False, "message": f"Payment is not captured yet ({payment.get('status', 'unknown')})."}), 400

    if int(payment.get("amount", 0)) != int(booking["amount_paise"]):
        db.close()
        return jsonify({"success": False, "message": "Payment amount does not match the booking."}), 400

    total = int(booking["amount_paise"])
    commission = round(total * PLATFORM_COMMISSION_PERCENT / 100)
    helper_amount = total - commission

    # Idempotency: don't create a second transfer if this callback is repeated.
    if booking["payment_status"] == "PAID":
        db.close()
        return jsonify({"success": True, "message": "Payment already verified", "already_paid": True})

    settlement_status = "DEMO_PENDING"
    transfer_id = None
    transfer_message = "Demo split recorded. Enable Razorpay Route and add the helper's Linked Account to perform the real transfer."

    # Optional real marketplace settlement.
    if RAZORPAY_ROUTE_ENABLED and booking["razorpay_account_id"]:
        try:
            transfer_response = razorpay_request("POST", f"/payments/{payment_id}/transfers", {
                "transfers": [{
                    "account": booking["razorpay_account_id"],
                    "amount": helper_amount,
                    "currency": "INR",
                    "notes": {
                        "booking_id": str(booking_id),
                        "helper": booking["helper_name"],
                        "commission_percent": str(PLATFORM_COMMISSION_PERCENT),
                    },
                }]
            })
            transfers = transfer_response.get("items", [])
            if transfers:
                transfer_id = transfers[0].get("id")
                settlement_status = transfers[0].get("status", "CREATED").upper()
                transfer_message = "Payment received and helper transfer created through Razorpay Route."
            else:
                settlement_status = "ROUTE_PENDING"
                transfer_message = "Payment received; Route returned no transfer item. Check Razorpay Dashboard."
        except Exception as exc:
            settlement_status = "ROUTE_FAILED"
            transfer_message = f"Payment succeeded, but the helper transfer could not be created: {exc}"

    db.execute("""
        UPDATE bookings
        SET payment_status='PAID',
            platform_commission_paise=?,
            helper_payout_paise=?,
            razorpay_payment_id=?,
            razorpay_signature=?,
            transfer_id=?,
            settlement_status=?,
            updated_at=?
        WHERE id=?
    """, (
        commission, helper_amount, payment_id, received_signature,
        transfer_id, settlement_status,
        datetime.now().isoformat(timespec="seconds"), booking_id
    ))
    db.commit()
    db.close()

    return jsonify({
        "success": True,
        "message": "Payment verified successfully.",
        "total": total,
        "commission": commission,
        "helper_amount": helper_amount,
        "settlement_status": settlement_status,
        "transfer_id": transfer_id,
        "transfer_message": transfer_message,
    })


@app.route("/api/payments/<int:booking_id>")
@login_required()
def payment_details(booking_id):
    db = get_db()
    booking = db.execute("""
        SELECT b.id, b.amount_paise, b.payment_status, b.platform_commission_paise,
               b.helper_payout_paise, b.razorpay_order_id, b.razorpay_payment_id,
               b.transfer_id, b.settlement_status, b.status,
               h.name AS helper_name
        FROM bookings b
        JOIN users h ON h.id=b.helper_id
        WHERE b.id=?
    """, (booking_id,)).fetchone()

    if not booking:
        db.close()
        return jsonify({"success": False, "message": "Booking not found"}), 404

    if session["role"] == "customer":
        owner = db.execute("SELECT customer_id FROM bookings WHERE id=?", (booking_id,)).fetchone()
        if not owner or owner["customer_id"] != session["user_id"]:
            db.close()
            return jsonify({"success": False, "message": "Unauthorized"}), 403
    elif session["role"] == "helper":
        owner = db.execute("SELECT helper_id FROM bookings WHERE id=?", (booking_id,)).fetchone()
        if not owner or owner["helper_id"] != session["user_id"]:
            db.close()
            return jsonify({"success": False, "message": "Unauthorized"}), 403

    db.close()
    return jsonify({"success": True, "payment": dict(booking)})


@app.route("/api/sos", methods=["POST"])
@login_required()
def sos():
    data = request.get_json() or {}
    lat = data.get("latitude")
    lng = data.get("longitude")
    booking_id = data.get("booking_id")

    db = get_db()
    db.execute("""
        INSERT INTO sos_alerts
        (user_id, booking_id, latitude, longitude, created_at, status)
        VALUES (?, ?, ?, ?, ?, 'ACTIVE')
    """, (session["user_id"], booking_id, lat, lng, datetime.now().isoformat(timespec="seconds")))
    db.commit()
    db.close()

    return jsonify({"success": True, "message": "SOS alert created. Emergency contact flow can be connected here."})


@app.route("/admin")
@login_required("admin")
def admin():
    return render_template("admin.html", name=session["name"])


@app.route("/api/admin/overview")
@login_required("admin")
def admin_overview():
    db = get_db()
    users = db.execute("SELECT id,name,email,role,is_online,latitude,longitude,razorpay_account_id FROM users ORDER BY role,name").fetchall()
    bookings = db.execute("""
        SELECT b.*, c.name AS customer_name, h.name AS helper_name
        FROM bookings b
        JOIN users c ON c.id=b.customer_id
        JOIN users h ON h.id=b.helper_id
        ORDER BY b.id DESC
    """).fetchall()
    sos = db.execute("""
        SELECT s.*, u.name, u.phone
        FROM sos_alerts s JOIN users u ON u.id=s.user_id
        ORDER BY s.id DESC
    """).fetchall()
    db.close()
    return jsonify({
        "users": [dict(x) for x in users],
        "bookings": [dict(x) for x in bookings],
        "sos": [dict(x) for x in sos],
        "commission_percent": PLATFORM_COMMISSION_PERCENT,
    })


@app.route("/api/admin/sos/<int:sos_id>/resolve", methods=["POST"])
@login_required("admin")
def resolve_sos(sos_id):
    db = get_db()
    db.execute("UPDATE sos_alerts SET status='RESOLVED' WHERE id=?", (sos_id,))
    db.commit()
    db.close()
    return jsonify({"success": True})


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
