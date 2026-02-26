# ==================== LOCATION SYSTEM FOR FERTILIZER/SEED STORES ====================

from flask import Flask, render_template, request, redirect, session, jsonify, flash
from database.db import (
    users, products, orders, insurance, crop_predictions,
    find_user_by_email, find_user_by_id, create_user, add_product,
    get_products, create_order, create_insurance_policy, save_crop_prediction,
    # inventory/procurement/helpers
    create_stock_item, add_batch, get_low_stock_items,
    create_purchase_order, schedule_pickup, rate_farmer,
    add_submission, approve_submission, create_invoice, update_stock_on_order
)
from database import db as _db_module
inventory = _db_module.inventory
batches = _db_module.batches
purchase_orders = _db_module.purchase_orders
submissions = _db_module.submissions
invoices = _db_module.invoices
from bson.objectid import ObjectId
from datetime import datetime
import pickle
import os
import smtplib
from email.message import EmailMessage

app = Flask(__name__)
app.secret_key = "your_secret_key_change_this_in_production"
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.after_request
def add_no_cache_headers(response):
    if app.debug and request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response

@app.route("/farmer/buy_fertilizer")
def farmer_buy_fertilizer():
    if "user_id" not in session or session.get("role") != "farmer":
        return redirect("/login")
    return render_template("farmer_buy_fertilizer.html")

# ==================== AUTHENTICATION ====================

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        password = request.form.get("password")
        confirm_password = request.form.get("confirm_password")
        role = request.form.get("role")

        # Validation
        if not all([name, email, password, confirm_password, role]):
            flash("All fields are required", "error")
            return redirect("/register")

        if password != confirm_password:
            flash("Passwords do not match", "error")
            return redirect("/register")

        # Check if user exists
        if find_user_by_email(email):
            flash("Email already registered", "error")
            return redirect("/register")

        # Create user
        try:
            create_user(name, email, password, role)
            flash("Registration successful! Please login.", "success")
            return redirect("/login")
        except Exception as e:
            flash("Registration failed", "error")
            return redirect("/register")

    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        user = find_user_by_email(email)
        if user and user["password"] == password:
            session["user_id"] = str(user["_id"])
            session["user_name"] = user["name"]
            session["role"] = user["role"]
            flash(f"Welcome {user['name']}", "success")
            return redirect("/dashboard")
        else:
            flash("Invalid email or password", "error")

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out", "success")
    return redirect("/")

# ==================== DASHBOARD ROUTES ====================

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    role = session.get("role")

    if role == "farmer":
        return render_template("farmer_dashboard.html", user=session)
    elif role == "company":
        return render_template("company_dashboard.html", user=session)
    elif role == "wholesaler":
        return render_template("wholesaler_dashboard.html", user=session)
    else:
        return redirect("/")

# ==================== FARMER ROUTES ====================

@app.route("/farmer/products", methods=["GET", "POST"])
def farmer_products():
    if "user_id" not in session or session.get("role") != "farmer":
        return redirect("/login")

    if request.method == "POST":
        name = request.form.get("name")
        description = request.form.get("description")
        category = request.form.get("category")
        price = request.form.get("price")
        quantity = request.form.get("quantity")

        try:
            add_product(name, description, category, price, quantity, session["user_id"])
            flash("Product added successfully", "success")
        except Exception as e:
            flash("Error adding product", "error")

        return redirect("/farmer/products")

    # Get farmer's products
    farmer_products_list = list(products.find({"farmer_id": ObjectId(session["user_id"])}))
    return render_template("farmer_products.html", products=farmer_products_list)

@app.route("/farmer/predict_crop", methods=["GET", "POST"])
def predict_crop():
    if "user_id" not in session or session.get("role") != "farmer":
        return redirect("/login")

    prediction = None
    if request.method == "POST":
        try:
            # Load model
            if os.path.exists("models/crop_model.pkl"):
                model = pickle.load(open("models/crop_model.pkl", "rb"))
                features = [float(x) for x in request.form.values()]
                prediction = model.predict([features])[0]
                
                # Save prediction to database
                save_crop_prediction(session["user_id"], features, str(prediction), "crop_yield")
                flash("Prediction saved successfully", "success")
            else:
                flash("Model not found. Please ensure crop_model.pkl exists in models folder", "error")
        except Exception as e:
            flash(f"Prediction error: {str(e)}", "error")

    return render_template("farmer_predict_crop.html", prediction=prediction)

@app.route("/farmer/disease_detection", methods=["GET", "POST"])
def disease_detection():
    if "user_id" not in session or session.get("role") != "farmer":
        return redirect("/login")

    if request.method == "POST":
        crop_type = request.form.get("crop_type")
        disease_description = request.form.get("disease_description")
        
        try:
            # Simple disease detection (can be enhanced with ML model)
            diseases = {
                "rice": ["leaf_blast", "brown_spot", "bacterial_leaf_blight"],
                "wheat": ["powdery_mildew", "rust", "septoria_nodorum_blotch"],
                "corn": ["common_rust", "northern_leaf_blight", "gray_leaf_spot"],
                "tomato": ["early_blight", "late_blight", "powdery_mildew"]
            }
            
            detected_disease = "Not detected"
            if crop_type.lower() in diseases:
                detected_disease = "Common diseases: " + ", ".join(diseases[crop_type.lower()])
            
            flash(f"Disease Detection: {detected_disease}", "info")
        except Exception as e:
            flash("Error in disease detection", "error")

    return render_template("farmer_disease_detection.html")

@app.route("/farmer/insurance", methods=["GET", "POST"])
def farmer_insurance():
    if "user_id" not in session or session.get("role") != "farmer":
        return redirect("/login")

    if request.method == "POST":
        crop_type = request.form.get("crop_type")
        coverage_amount = request.form.get("coverage_amount")
        
        # Premium calculation: 5% of coverage amount
        premium = float(coverage_amount) * 0.05
        
        try:
            create_insurance_policy(session["user_id"], crop_type, coverage_amount, premium)
            flash(f"Insurance policy created! Premium: ${premium:.2f}", "success")
        except Exception as e:
            flash("Error creating insurance policy", "error")

        return redirect("/farmer/insurance")

    # Get farmer's policies
    farmer_policies = list(insurance.find({"farmer_id": ObjectId(session["user_id"])}))
    return render_template("farmer_insurance.html", policies=farmer_policies)

@app.route("/farmer/seeds_fertilizers", methods=["GET", "POST"])
def seeds_fertilizers():
    if "user_id" not in session or session.get("role") != "farmer":
        return redirect("/login")

    if request.method == "POST":
        name = request.form.get("name")
        description = request.form.get("description")
        category = request.form.get("category")  # seeds, fertilizer
        price = request.form.get("price")
        quantity = request.form.get("quantity")

        try:
            add_product(name, description, category, price, quantity, session["user_id"])
            flash("Product added successfully", "success")
        except Exception as e:
            flash("Error adding product", "error")

        return redirect("/farmer/seeds_fertilizers")

    farmer_products_list = list(products.find({
        "farmer_id": ObjectId(session["user_id"]),
        "category": {"$in": ["seeds", "fertilizer"]}
    }))
    return render_template("farmer_seeds_fertilizers.html", products=farmer_products_list)

@app.route("/farmer/orders", methods=["GET"])
def farmer_orders():
    if "user_id" not in session or session.get("role") != "farmer":
        return redirect("/login")
    # Get orders where current user is the seller and enrich with buyer and product info
    raw_orders = list(orders.find({"seller_id": ObjectId(session["user_id"])}))
    enriched = []
    for o in raw_orders:
        try:
            buyer = find_user_by_id(str(o["buyer_id"]))
        except Exception:
            buyer = None
        try:
            product = products.find_one({"_id": ObjectId(o["product_id"])})
        except Exception:
            product = None

        enriched.append({
            "_id": str(o["_id"]),
            "buyer": {
                "id": str(buyer["_id"]) if buyer else None,
                "name": buyer.get("name") if buyer else "Unknown",
                "email": buyer.get("email") if buyer else "",
                "phone": buyer.get("phone") if buyer else "",
                "address": buyer.get("address") if buyer else "",
                "role": buyer.get("role") if buyer else ""
            },
            "product": {
                "id": str(product["_id"]) if product else None,
                "name": product.get("name") if product else "(deleted)",
            },
            "quantity": o.get("quantity"),
            "total_price": o.get("total_price"),
            "status": o.get("status"),
            "created_at": o.get("created_at")
        })

    return render_template("farmer_orders.html", orders=enriched)


@app.route('/farmer/order/<order_id>/accept', methods=['POST'])
def farmer_accept_order(order_id):
    if 'user_id' not in session or session.get('role') != 'farmer':
        return redirect('/login')
    try:
        order = orders.find_one({'_id': ObjectId(order_id)})
        if not order or str(order['seller_id']) != session['user_id']:
            flash('Order not found or unauthorized', 'error')
            return redirect('/farmer/orders')

        orders.update_one({'_id': ObjectId(order_id)}, {'$set': {'status': 'confirmed', 'updated_at': datetime.now()}})
        flash('Order accepted', 'success')
        # send notification to buyer if configured
        try:
            buyer = find_user_by_id(str(order['buyer_id']))
            if buyer and buyer.get('email'):
                send_order_email(buyer['email'], 'Order Accepted', f"Your order {order_id} has been accepted by the farmer.")
        except Exception:
            pass
    except Exception as e:
        flash(f'Error accepting order: {str(e)}', 'error')
    return redirect('/farmer/orders')



def send_order_email(to_email, subject, body):
    """Send a simple email if SMTP env vars are set. Non-blocking best-effort."""
    smtp_host = os.environ.get('SMTP_HOST')
    smtp_port = os.environ.get('SMTP_PORT')
    smtp_user = os.environ.get('SMTP_USER')
    smtp_pass = os.environ.get('SMTP_PASS')
    email_from = os.environ.get('EMAIL_FROM') or smtp_user
    if not smtp_host or not smtp_port or not smtp_user or not smtp_pass or not to_email:
        return False
    try:
        msg = EmailMessage()
        msg['Subject'] = subject
        msg['From'] = email_from
        msg['To'] = to_email
        msg.set_content(body)

        with smtplib.SMTP_SSL(smtp_host, int(smtp_port)) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True
    except Exception as e:
        print('Email send failed:', e)
        return False


@app.route('/farmer/order/<order_id>/decline', methods=['POST'])
def farmer_decline_order(order_id):
    if 'user_id' not in session or session.get('role') != 'farmer':
        return redirect('/login')
    reason = request.form.get('reason') or request.json and request.json.get('reason')
    try:
        order = orders.find_one({'_id': ObjectId(order_id)})
        if not order or str(order['seller_id']) != session['user_id']:
            flash('Order not found or unauthorized', 'error')
            return redirect('/farmer/orders')

        update = {'status': 'cancelled', 'updated_at': datetime.now()}
        if reason:
            update['decline_reason'] = reason
        orders.update_one({'_id': ObjectId(order_id)}, {'$set': update})
        flash('Order declined', 'info')
        # notify buyer
        try:
            buyer = find_user_by_id(str(order['buyer_id']))
            if buyer and buyer.get('email'):
                body = f"Your order {order_id} was declined by the farmer."
                if reason:
                    body += f"\nReason: {reason}"
                send_order_email(buyer['email'], 'Order Declined', body)
        except Exception:
            pass
    except Exception as e:
        flash(f'Error declining order: {str(e)}', 'error')
    return redirect('/farmer/orders')


@app.route('/farmer/save_store', methods=['POST'])
def farmer_save_store():
    if 'user_id' not in session or session.get('role') != 'farmer':
        return jsonify({'error': 'unauthorized'}), 403
    try:
        data = request.get_json(force=True)
        # basic validation
        store = {
            'name': data.get('name'),
            'lat': data.get('lat'),
            'lon': data.get('lon'),
            'phone': data.get('phone'),
            'address': data.get('address')
        }
        # save into user's profile
        users.update_one({'_id': ObjectId(session['user_id'])}, {'$set': {'selected_store': store}})
        return jsonify({'ok': True, 'store': store})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

# ==================== COMPANY/INDUSTRY ROUTES ====================

@app.route("/company/marketplace", methods=["GET"])
def company_marketplace():
    if "user_id" not in session or session.get("role") != "company":
        return redirect("/login")

    # Get all products from farmers
    all_products = list(products.find({"is_available": True}))
    return render_template("company_marketplace.html", products=all_products)


@app.route('/company/inventory')
def company_inventory():
    if "user_id" not in session or session.get("role") != "company":
        return redirect('/login')
    items = list(inventory.find({}))
    raw_batches = list(batches.find({}).sort('created_at', -1))
    batch_list = []
    for b in raw_batches:
        b['_id'] = str(b['_id'])
        b['item_id'] = str(b['item_id']) if b.get('item_id') else None
        batch_list.append(b)
    low = get_low_stock_items()
    # build item map for template display
    item_map = {str(it['_id']): it.get('name') for it in items}
    return render_template('company_inventory.html', items=items, batches=batch_list, low=low, item_map=item_map)


@app.route('/company/api/inventory/add_item', methods=['POST'])
def api_inventory_add_item():
    if 'user_id' not in session or session.get('role') != 'company':
        return jsonify({'error':'unauthorized'}), 403
    name = request.form.get('name')
    sku = request.form.get('sku')
    unit = request.form.get('unit')
    min_threshold = request.form.get('min_threshold') or 0
    if not name or not sku:
        return jsonify({'error':'name and sku required'}), 400
    res = create_stock_item(name, sku, unit or 'unit', min_threshold)
    return redirect('/company/inventory')


@app.route('/company/api/inventory/add_batch', methods=['POST'])
def api_inventory_add_batch():
    if 'user_id' not in session or session.get('role') != 'company':
        return jsonify({'error':'unauthorized'}), 403
    item_id = request.form.get('item_id')
    batch_no = request.form.get('batch_no')
    qty = request.form.get('quantity')
    expiry = request.form.get('expiry')
    if not item_id or not batch_no or not qty:
        return jsonify({'error':'missing fields'}), 400
    add_batch(item_id, batch_no, qty, expiry)
    return redirect('/company/inventory')


@app.route('/company/api/inventory/low_stock')
def api_inventory_low_stock():
    if 'user_id' not in session or session.get('role') != 'company':
        return jsonify({'error':'unauthorized'}), 403
    low = get_low_stock_items()
    # return JSON summary
    out = []
    for r in low:
        out.append({
            'item_id': str(r['item']['_id']),
            'name': r['item']['name'],
            'total': r['total'],
            'min_threshold': r['item'].get('min_threshold', 0)
        })
    return jsonify({'low_stock': out})


@app.route('/company/procurement/create_po', methods=['POST'])
def api_create_po():
    if 'user_id' not in session or session.get('role') != 'company':
        return jsonify({'error':'unauthorized'}), 403
    farmer_id = request.form.get('farmer_id')
    product_id = request.form.get('product_id')
    qty = request.form.get('quantity')
    price = request.form.get('price')
    if not all([farmer_id, product_id, qty, price]):
        return jsonify({'error':'missing fields'}), 400
    po = create_purchase_order(session['user_id'], farmer_id, product_id, qty, price)
    return redirect('/company/procurement')


@app.route('/company/procurement/schedule_pickup', methods=['POST'])
def api_schedule_pickup():
    if 'user_id' not in session or session.get('role') != 'company':
        return jsonify({'error':'unauthorized'}), 403
    po_id = request.form.get('po_id')
    when = request.form.get('when')
    notes = request.form.get('notes')
    schedule_pickup(po_id, when, notes)
    return redirect('/company/procurement')


@app.route('/company/submissions/approve', methods=['POST'])
def api_approve_submission():
    if 'user_id' not in session or session.get('role') != 'company':
        return jsonify({'error':'unauthorized'}), 403
    sub_id = request.form.get('submission_id')
    approve_submission(sub_id, session['user_id'], approve=True)
    return redirect('/company/submissions')


@app.route('/company/submissions/reject', methods=['POST'])
def api_reject_submission():
    if 'user_id' not in session or session.get('role') != 'company':
        return jsonify({'error':'unauthorized'}), 403
    sub_id = request.form.get('submission_id')
    notes = request.form.get('notes')
    approve_submission(sub_id, session['user_id'], approve=False, notes=notes)
    return redirect('/company/submissions')


@app.route('/company/finance/create_invoice', methods=['POST'])
def api_create_invoice():
    if 'user_id' not in session or session.get('role') != 'company':
        return jsonify({'error':'unauthorized'}), 403
    order_ref = request.form.get('order_ref')
    amount = request.form.get('amount')
    due = request.form.get('due_date')
    create_invoice(session['user_id'], order_ref, amount, due)
    return redirect('/company/finance')


@app.route('/company/finance')
def company_finance():
    if "user_id" not in session or session.get("role") != "company":
        return redirect('/login')
    invs = list(invoices.find({'company_id': ObjectId(session['user_id'])}))
    return render_template('company_finance.html', invoices=invs)


@app.route('/company/reports')
def company_reports():
    if "user_id" not in session or session.get("role") != "company":
        return redirect('/login')
    # placeholder: reports will be generated via aggregations
    return render_template('company_reports.html')


@app.route('/company/procurement')
def company_procurement():
    if "user_id" not in session or session.get("role") != "company":
        return redirect('/login')
    raw_pos = list(purchase_orders.find({'company_id': ObjectId(session['user_id'])}))
    pos = []
    for p in raw_pos:
        pos.append({
            '_id': str(p.get('_id')),
            'farmer_id': str(p.get('farmer_id')) if p.get('farmer_id') else None,
            'product_id': str(p.get('product_id')) if p.get('product_id') else None,
            'quantity': p.get('quantity'),
            'price_per_unit': p.get('price_per_unit'),
            'total_price': p.get('total_price'),
            'status': p.get('status'),
            'pickup_scheduled': p.get('pickup_scheduled')
        })
    return render_template('company_procurement.html', purchase_orders=pos)


@app.route('/company/submissions')
def company_submissions():
    if "user_id" not in session or session.get("role") != "company":
        return redirect('/login')
    subs = list(submissions.find({'status': 'pending'}))
    return render_template('company_submissions.html', submissions=subs)

@app.route("/company/purchase", methods=["POST"])
def company_purchase():
    if "user_id" not in session or session.get("role") != "company":
        return jsonify({"error": "Unauthorized"}), 403

    product_id = request.form.get("product_id")
    quantity = request.form.get("quantity")

    try:
        product = products.find_one({"_id": ObjectId(product_id)})
        if not product:
            return jsonify({"error": "Product not found"}), 404

        seller_id = product["farmer_id"]
        total_price = float(product["price"]) * int(quantity)

        order_id = create_order(session["user_id"], str(seller_id), product_id, quantity, total_price)
        
        # Update product quantity
        products.update_one(
            {"_id": ObjectId(product_id)},
            {"$inc": {"quantity": -int(quantity)}}
        )

        flash("Order placed successfully", "success")
        return redirect("/company/orders")
    except Exception as e:
        flash(f"Error placing order: {str(e)}", "error")
        return redirect("/company/marketplace")

@app.route("/company/sell_to_wholesaler", methods=["GET", "POST"])
def company_sell_to_wholesaler():
    if "user_id" not in session or session.get("role") != "company":
        return redirect("/login")

    if request.method == "POST":
        name = request.form.get("name")
        description = request.form.get("description")
        price = request.form.get("price")
        quantity = request.form.get("quantity")

        try:
            add_product(name, description, "processed_goods", price, quantity, session["user_id"])
            flash("Product listed for wholesalers", "success")
        except Exception as e:
            flash("Error listing product", "error")

        return redirect("/company/sell_to_wholesaler")

    company_products = list(products.find({
        "farmer_id": ObjectId(session["user_id"]),
        "category": "processed_goods"
    }))
    return render_template("company_sell_wholesaler.html", products=company_products)

@app.route("/company/orders", methods=["GET"])
def company_orders():
    if "user_id" not in session or session.get("role") != "company":
        return redirect("/login")

    company_orders_list = list(orders.find({"buyer_id": ObjectId(session["user_id"])}))
    return render_template("company_orders.html", orders=company_orders_list)

# ==================== WHOLESALER ROUTES ====================

@app.route("/wholesaler/marketplace", methods=["GET"])
def wholesaler_marketplace():
    if "user_id" not in session or session.get("role") != "wholesaler":
        return redirect("/login")

    all_products = list(products.find({
        "is_available": True,
        "category": "processed_goods"
    }))
    return render_template("wholesaler_marketplace.html", products=all_products)

@app.route("/wholesaler/purchase", methods=["POST"])
def wholesaler_purchase():
    if "user_id" not in session or session.get("role") != "wholesaler":
        return jsonify({"error": "Unauthorized"}), 403

    product_id = request.form.get("product_id")
    quantity = request.form.get("quantity")

    try:
        product = products.find_one({"_id": ObjectId(product_id)})
        if not product:
            return jsonify({"error": "Product not found"}), 404

        seller_id = product["farmer_id"]
        total_price = float(product["price"]) * int(quantity)

        order_id = create_order(session["user_id"], str(seller_id), product_id, quantity, total_price)

        products.update_one(
            {"_id": ObjectId(product_id)},
            {"$inc": {"quantity": -int(quantity)}}
        )

        flash("Order placed successfully", "success")
        return redirect("/wholesaler/orders")
    except Exception as e:
        flash(f"Error placing order: {str(e)}", "error")
        return redirect("/wholesaler/marketplace")

@app.route("/wholesaler/orders", methods=["GET"])
def wholesaler_orders():
    if "user_id" not in session or session.get("role") != "wholesaler":
        return redirect("/login")

    wholesaler_orders_list = list(orders.find({"buyer_id": ObjectId(session["user_id"])}))
    return render_template("wholesaler_orders.html", orders=wholesaler_orders_list)

# ==================== API ROUTES ====================

@app.route("/api/products/<product_id>")
def get_product(product_id):
    try:
        product = products.find_one({"_id": ObjectId(product_id)})
        if product:
            product["_id"] = str(product["_id"])
            product["farmer_id"] = str(product["farmer_id"])
            return jsonify(product)
        return jsonify({"error": "Product not found"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/user/<user_id>")
def get_user_info(user_id):
    try:
        user = find_user_by_id(user_id)
        if user:
            user["_id"] = str(user["_id"])
            del user["password"]  # Don't send password
            return jsonify(user)
        return jsonify({"error": "User not found"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 400

# ==================== ERROR HANDLERS ====================

@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404

@app.errorhandler(500)
def internal_error(error):
    return render_template("500.html"), 500

if __name__ == "__main__":
    app.run(debug=True, host="localhost", port=5000)
