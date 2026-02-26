from pymongo import MongoClient
from datetime import datetime
from bson.objectid import ObjectId

client = MongoClient("mongodb://localhost:27017/")
db = client["agri_app"]

# Collections
users = db["users"]
products = db["products"]
orders = db["orders"]
insurance = db["insurance"]
crop_predictions = db["crop_predictions"]
disease_predictions = db["disease_predictions"]

# Create indexes for better performance
users.create_index("email", unique=True)
products.create_index("farmer_id")
orders.create_index("buyer_id")
orders.create_index("seller_id")
inventory = db["inventory"]
batches = db["batches"]
purchase_orders = db["purchase_orders"]
invoices = db["invoices"]
ratings = db["ratings"]
submissions = db["submissions"]
inventory.create_index("product_id")
purchase_orders.create_index("company_id")
invoices.create_index("company_id")
submissions.create_index("farmer_id")
insurance.create_index("farmer_id")
crop_predictions.create_index("farmer_id")
disease_predictions.create_index("farmer_id")

# Database helper functions
def create_user(name, email, password, role):
    """Create a new user"""
    user = {
        "name": name,
        "email": email,
        "password": password,  # Note: In production, hash the password
        "role": role,  # farmer, company, wholesaler, admin
        "created_at": datetime.now(),
        "is_active": True
    }
    return users.insert_one(user)

def find_user_by_email(email):
    """Find user by email"""
    return users.find_one({"email": email})

def find_user_by_id(user_id):
    """Find user by ID"""
    return users.find_one({"_id": ObjectId(user_id)})

def add_product(name, description, category, price, quantity, farmer_id, image_url=""):
    """Add a new product (seeds, fertilizers, raw materials)"""
    product = {
        "name": name,
        "description": description,
        "category": category,  # seeds, fertilizer, vegetables, fruits, grains, etc.
        "price": float(price),
        "quantity": int(quantity),
        "farmer_id": ObjectId(farmer_id),
        "image_url": image_url,
        "created_at": datetime.now(),
        "updated_at": datetime.now(),
        "is_available": True
    }
    return products.insert_one(product)

def get_products(filter_dict=None, skip=0, limit=10):
    """Get products with optional filters"""
    if filter_dict is None:
        filter_dict = {"is_available": True}
    return list(products.find(filter_dict).skip(skip).limit(limit))

def create_order(buyer_id, seller_id, product_id, quantity, total_price):
    """Create a new order"""
    order = {
        "buyer_id": ObjectId(buyer_id),
        "seller_id": ObjectId(seller_id),
        "product_id": ObjectId(product_id),
        "quantity": int(quantity),
        "total_price": float(total_price),
        "status": "pending",  # pending, confirmed, shipped, delivered, cancelled
        "created_at": datetime.now(),
        "updated_at": datetime.now()
    }
    return orders.insert_one(order)


# Inventory helper functions
def create_stock_item(name, sku, unit, min_threshold=0, metadata=None):
    item = {
        "name": name,
        "sku": sku,
        "unit": unit,
        "min_threshold": int(min_threshold),
        "metadata": metadata or {},
        "created_at": datetime.now(),
        "updated_at": datetime.now()
    }
    return inventory.insert_one(item)

def add_batch(item_id, batch_no, quantity, expiry_date=None):
    batch = {
        "item_id": ObjectId(item_id),
        "batch_no": batch_no,
        "quantity": int(quantity),
        "expiry_date": expiry_date,
        "created_at": datetime.now(),
        "updated_at": datetime.now()
    }
    return batches.insert_one(batch)

def get_stock_levels():
    # Aggregate batches by item
    pipeline = [
        {"$group": {"_id": "$item_id", "total": {"$sum": "$quantity"}}}
    ]
    totals = {str(r['_id']): r['total'] for r in batches.aggregate(pipeline)}
    # join with inventory
    items = list(inventory.find({}))
    out = []
    for it in items:
        out.append({
            "item": it,
            "total": totals.get(str(it['_id']), 0)
        })
    return out

def get_low_stock_items():
    levels = get_stock_levels()
    low = []
    for rec in levels:
        if rec['total'] <= rec['item'].get('min_threshold', 0):
            low.append(rec)
    return low


# Procurement / Purchase order helpers
def create_purchase_order(company_id, farmer_id, product_id, quantity, price_per_unit):
    po = {
        "company_id": ObjectId(company_id),
        "farmer_id": ObjectId(farmer_id),
        "product_id": ObjectId(product_id),
        "quantity": int(quantity),
        "price_per_unit": float(price_per_unit),
        "total_price": float(price_per_unit) * int(quantity),
        "status": "pending",
        "created_at": datetime.now(),
        "updated_at": datetime.now(),
        "pickup_scheduled": None
    }
    return purchase_orders.insert_one(po)

def schedule_pickup(po_id, datetime_str, notes=None):
    return purchase_orders.update_one({"_id": ObjectId(po_id)}, {"$set": {"pickup_scheduled": datetime_str, "notes": notes, "updated_at": datetime.now()}})


# Ratings and submissions
def rate_farmer(rater_company_id, farmer_id, rating, comment=None):
    rec = {
        "company_id": ObjectId(rater_company_id),
        "farmer_id": ObjectId(farmer_id),
        "rating": int(rating),
        "comment": comment or "",
        "created_at": datetime.now()
    }
    return ratings.insert_one(rec)

def add_submission(farmer_id, data):
    rec = {
        "farmer_id": ObjectId(farmer_id),
        "data": data,
        "status": "pending",
        "created_at": datetime.now()
    }
    return submissions.insert_one(rec)

def approve_submission(submission_id, approver_id, approve=True, notes=None):
    status = 'approved' if approve else 'rejected'
    return submissions.update_one({"_id": ObjectId(submission_id)}, {"$set": {"status": status, "approver_id": ObjectId(approver_id), "notes": notes, "updated_at": datetime.now()}})


# Finance helpers
def create_invoice(company_id, order_ref, amount, due_date=None):
    inv = {
        "company_id": ObjectId(company_id),
        "order_ref": order_ref,
        "amount": float(amount),
        "due_date": due_date,
        "status": "unpaid",
        "created_at": datetime.now(),
        "updated_at": datetime.now()
    }
    return invoices.insert_one(inv)

def update_stock_on_order(product_id, qty):
    # Reduce available quantity for product in products collection
    return products.update_one({"_id": ObjectId(product_id)}, {"$inc": {"quantity": -int(qty)}})

def create_insurance_policy(farmer_id, crop_type, coverage_amount, premium):
    """Create an insurance policy for a farmer"""
    policy = {
        "farmer_id": ObjectId(farmer_id),
        "crop_type": crop_type,
        "coverage_amount": float(coverage_amount),
        "premium": float(premium),
        "status": "active",  # active, expired, claimed
        "created_at": datetime.now(),
        "expiry_date": None,  # To be set by calculation
        "claims": []
    }
    return insurance.insert_one(policy)

def save_crop_prediction(farmer_id, features, prediction, model_type):
    """Save crop prediction results"""
    prediction_record = {
        "farmer_id": ObjectId(farmer_id),
        "features": features,
        "prediction": prediction,
        "model_type": model_type,  # yield, disease, best_crop, etc.
        "created_at": datetime.now()
    }
    return crop_predictions.insert_one(prediction_record)


# ==================== ORDER TRACKING / DELIVERY SIMULATION ====================

ORDER_STATUS_FLOW = ["pending", "confirmed", "shipped", "nearest_hub", "out_for_delivery", "delivered"]

def update_order_status(order_id, new_status):
    """Update an order's status and append to its tracking history."""
    now = datetime.now()
    orders.update_one(
        {"_id": ObjectId(order_id)},
        {
            "$set": {"status": new_status, "updated_at": now},
            "$push": {"tracking": {"status": new_status, "timestamp": now}}
        }
    )

def advance_order_status(order_id):
    """Advance an order to the next status in the delivery flow. Returns new status or None."""
    order = orders.find_one({"_id": ObjectId(order_id)})
    if not order:
        return None
    current = order.get("status", "pending")
    if current not in ORDER_STATUS_FLOW:
        return None
    idx = ORDER_STATUS_FLOW.index(current)
    if idx >= len(ORDER_STATUS_FLOW) - 1:
        return None  # already delivered
    new_status = ORDER_STATUS_FLOW[idx + 1]
    update_order_status(order_id, new_status)
    return new_status

def get_order_tracking(order_id):
    """Return the tracking history for an order."""
    order = orders.find_one({"_id": ObjectId(order_id)})
    if not order:
        return None
    return {
        "order_id": str(order["_id"]),
        "status": order.get("status", "pending"),
        "tracking": order.get("tracking", []),
        "flow": ORDER_STATUS_FLOW
    }

def save_disease_prediction(farmer_id, crop_type, image_url, prediction):
    """Save disease prediction results"""
    prediction_record = {
        "farmer_id": ObjectId(farmer_id),
        "crop_type": crop_type,
        "image_url": image_url,
        "disease": prediction,
        "severity": "unknown",  # mild, moderate, severe
        "remedy": "",
        "created_at": datetime.now()
    }
    return disease_predictions.insert_one(prediction_record)
