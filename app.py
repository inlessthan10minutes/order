import os
import sqlite3
import secrets
import csv
import io
import qrcode
import base64
import logging
from fastapi import FastAPI, HTTPException, Depends, Request, Response
from fastapi.responses import JSONResponse
from io import BytesIO
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import List, Dict, Any

# Configure logging
logging.basicConfig(level=logging.INFO)

# --- Config & Initialization ---
DB_NAME = "order.db"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "adminpass"
FAKE_TOKEN = secrets.token_hex(16)
UPI_ID = "test@okaxis" 

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")
    
    cursor.execute("CREATE TABLE IF NOT EXISTS menu (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, price REAL NOT NULL)")
    cursor.execute("CREATE TABLE IF NOT EXISTS cart (id INTEGER PRIMARY KEY AUTOINCREMENT, menu_id INTEGER, quantity INTEGER, session_id TEXT NOT NULL, FOREIGN KEY(menu_id) REFERENCES menu(id) ON DELETE CASCADE)")
    cursor.execute("CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, total REAL NOT NULL, mobile TEXT NOT NULL, address TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")

    cursor.execute("SELECT COUNT(*) FROM menu")
    if cursor.fetchone()[0] == 0:
        default_menu = [("Pizza", 200.0), ("Burger", 100.0), ("Pasta", 150.0)]
        cursor.executemany("INSERT INTO menu (name, price) VALUES (?, ?)", default_menu)
    
    conn.commit()
    conn.close()

init_db()

# --- Utility Functions ---

def generate_upi_qr(upi_id: str, amount: float) -> str:
    """Generates a base64 encoded PNG QR code for UPI payment."""
    try:
        safe_amount = float(amount)
        if safe_amount <= 0: raise ValueError("Cannot generate QR code for zero or negative amount.")
        amount_str = f"{safe_amount:.2f}" 
        upi_url = f"upi://pay?pa={upi_id}&am={amount_str}&cu=INR" 
        img = qrcode.make(upi_url)
        buf = BytesIO()
        img.save(buf, format='PNG')
        return base64.b64encode(buf.getvalue()).decode('utf-8')
    except Exception as e:
        logging.error(f"QR code generation failed: {e}", exc_info=True)
        raise RuntimeError("QR_CODE_GENERATION_FAILED")

def get_menu() -> List[Dict[str, Any]]:
    """Fetches all items from the menu database table."""
    conn = get_db()
    items = [dict(row) for row in conn.execute("SELECT * FROM menu").fetchall()]
    conn.close()
    return items

def clear_cart(session_id: str):
    """Removes all items from a user's cart based on session_id."""
    conn = get_db()
    conn.execute("DELETE FROM cart WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()

def create_order(total: float, mobile: str, address: str):
    """Inserts a new order record into the database."""
    conn = get_db()
    conn.execute("INSERT INTO orders (total, mobile, address) VALUES (?, ?, ?)", (total, mobile, address))
    conn.commit()
    conn.close()

def get_cart(session_id: str) -> List[Dict[str, Any]]:
    """Retrieves all cart items for a given session, joining with menu details."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.id as cart_id, c.quantity, m.id as menu_id, m.name, m.price 
        FROM cart c JOIN menu m ON c.menu_id = m.id 
        WHERE c.session_id = ?
    """, (session_id,))
    cart_items = cursor.fetchall()
    conn.close()
    return [dict(item) for item in cart_items]

def get_or_create_session_id(request: Request, response: Response) -> str:
    """Gets existing session ID from cookies or creates a new one."""
    session_id = request.cookies.get('session_id')
    if not session_id:
        session_id = secrets.token_hex(16)
        response.set_cookie(key='session_id', value=session_id, httponly=True, samesite="Lax")
    return session_id


# --- FastAPI App Setup & Models ---
app = FastAPI()
static_dir = os.path.dirname(os.path.abspath(__file__))
app.mount("/static", StaticFiles(directory=static_dir), name="static")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class MenuItem(BaseModel): id: int | None = None; name: str; price: float
class CartItemIn(BaseModel): menu_id: int; quantity: int
class CartItemUpdate(BaseModel): cart_id: int; quantity: int
# FIX: CartItemOut model definition added
class CartItemOut(BaseModel): cart_id: int; menu_id: int; quantity: int; name: str; price: float
class CheckoutData(BaseModel): mobile: str; address: str
class AdminMenuUpdate(BaseModel): items: List[MenuItem]
class NewMenuItem(BaseModel): name: str; price: float
class Token(BaseModel): access_token: str; token_type: str

# --- Security Dependency ---

def get_current_admin_cookie_only(request: Request):
    """Dependency that checks for the 'access_token' cookie for admin auth."""
    cookie_token = request.cookies.get('access_token')
    
    if cookie_token == FAKE_TOKEN:
        return ADMIN_USERNAME
        
    # If the cookie is not present or invalid, raise 401
    raise HTTPException(status_code=401, detail="Not authenticated: Admin privileges required.")


@app.post("/token", response_model=Token)
def login(response: Response, form_data: OAuth2PasswordRequestForm = Depends()):
    """Handles admin and dummy user login, setting the secure cookie for admin."""
    if form_data.username == ADMIN_USERNAME and form_data.password == ADMIN_PASSWORD:
        res = JSONResponse(content={"access_token": FAKE_TOKEN, "token_type": "bearer"}) 
        # Set cookie on successful admin login
        res.set_cookie(key='access_token', value=FAKE_TOKEN, httponly=True, samesite="Lax")
        return res
    if form_data.username == "user" and form_data.password == "userpass":
         # Dummy token for non-admin users
         return {"access_token": "user-token", "token_type": "bearer"} 
         
    raise HTTPException(status_code=401, detail="Invalid credentials")

# --- Frontend Routes (SPA) ---
@app.get("/")
@app.get("/index.html")
@app.get("/login")
@app.get("/admin")
def serve_frontend_files():
    """Serves the main single-page application file."""
    return FileResponse(os.path.join(static_dir, "index.html"))

@app.get("/app.js")
def serve_app_js():
    """Serves the application JavaScript file."""
    return FileResponse(os.path.join(static_dir, "app.js"))

# --- Public API Routes (Menu & Cart) ---

@app.get("/menu", response_model=List[MenuItem])
def read_menu():
    return get_menu()

@app.post("/cart", response_model=List[CartItemOut])
def add_to_cart(
    response: Response, 
    item: CartItemIn, 
    request: Request
):
    session_id = get_or_create_session_id(request, response)
    
    # Check if item is already in cart
    conn = get_db()
    cursor = conn.execute("SELECT id, quantity FROM cart WHERE session_id = ? AND menu_id = ?", (session_id, item.menu_id))
    existing_item = cursor.fetchone()
    
    if existing_item:
        new_quantity = existing_item['quantity'] + item.quantity
        conn.execute("UPDATE cart SET quantity = ? WHERE id = ?", (new_quantity, existing_item['id']))
    else:
        conn.execute("INSERT INTO cart (menu_id, quantity, session_id) VALUES (?, ?, ?)", (item.menu_id, item.quantity, session_id))
        
    conn.commit()
    conn.close()
    return get_cart(session_id)

@app.get("/cart", response_model=List[CartItemOut])
def read_cart(request: Request, response: Response):
    session_id = get_or_create_session_id(request, response)
    return get_cart(session_id)

@app.post("/cart/update")
def update_cart_item(
    item_update: CartItemUpdate, 
    request: Request,
    response: Response
):
    session_id = get_or_create_session_id(request, response)
    conn = get_db()
    
    if item_update.quantity <= 0:
        # If quantity is zero or less, delete the item
        conn.execute("DELETE FROM cart WHERE id = ? AND session_id = ?", (item_update.cart_id, session_id))
    else:
        conn.execute("UPDATE cart SET quantity = ? WHERE id = ? AND session_id = ?", (item_update.quantity, item_update.cart_id, session_id))
    
    conn.commit()
    conn.close()
    return {"message": "Cart item updated"}

@app.delete("/cart/{cart_id}")
def remove_from_cart(cart_id: int, request: Request, response: Response):
    session_id = get_or_create_session_id(request, response)
    conn = get_db()
    cursor = conn.execute("DELETE FROM cart WHERE id = ? AND session_id = ?", (cart_id, session_id))
    conn.commit()
    conn.close()
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Cart item not found or session mismatch")
    return {"message": "Cart item removed"}

@app.post("/checkout")
def checkout(
    checkout_data: CheckoutData, 
    request: Request, 
    response: Response
):
    session_id = get_or_create_session_id(request, response)
    cart_items = get_cart(session_id)
    
    if not cart_items:
        raise HTTPException(status_code=400, detail="Cart is empty.")
    
    total = sum(item['price'] * item['quantity'] for item in cart_items)
    
    try:
        qr_base64 = generate_upi_qr(UPI_ID, total)
        qr_code_url = f"data:image/png;base64,{qr_base64}"
    except RuntimeError as e:
        logging.error(f"Checkout QR error: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate payment QR code.")
    
    create_order(total, checkout_data.mobile, checkout_data.address)
    clear_cart(session_id)
    
    return {
        "message": f"Order for ₹{total:.2f} confirmed! Please scan the QR code to complete payment.",
        "total": total,
        "qr_code": qr_code_url
    }

# --- Admin API Routes ---

@app.get("/admin/auth_check")
def admin_auth_check(admin: str = Depends(get_current_admin_cookie_only)):
    """Used by frontend to check if a user is authenticated and prevent direct /admin access."""
    return {"message": f"Welcome, {admin}. Authentication successful."}


@app.post("/admin/menu/add")
def admin_add_menu_item(item: NewMenuItem, admin: str = Depends(get_current_admin_cookie_only)):
    conn = get_db()
    conn.execute("INSERT INTO menu (name, price) VALUES (?, ?)", (item.name, item.price))
    conn.commit(); conn.close()
    return {"message": "Menu item added"}

@app.delete("/admin/menu/remove/{item_id}")
def admin_remove_menu_item(item_id: int, admin: str = Depends(get_current_admin_cookie_only)):
    conn = get_db()
    cursor = conn.execute("DELETE FROM menu WHERE id = ?", (item_id,))
    if cursor.rowcount == 0: raise HTTPException(status_code=404, detail="Menu item not found")
    conn.commit(); conn.close()
    return {"message": "Menu item removed"}

@app.post("/admin/menu")
def admin_update_menu(update: AdminMenuUpdate, admin: str = Depends(get_current_admin_cookie_only)):
    conn = get_db()
    conn.execute("DELETE FROM menu")
    conn.execute("DELETE FROM sqlite_sequence WHERE name='menu';")
    for item in update.items:
        conn.execute("INSERT INTO menu (id, name, price) VALUES (?, ?, ?)", (item.id, item.name, item.price))
    conn.commit(); conn.close()
    return {"message": "Menu updated"}

@app.get("/admin/orders/csv")
def export_orders_csv(admin: str = Depends(get_current_admin_cookie_only)):
    conn = get_db()
    orders = conn.execute("SELECT id, total, mobile, address, created_at FROM orders").fetchall()
    conn.close()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "total", "mobile", "address", "created_at"])
    
    for order_row in orders: 
        writer.writerow([order_row["id"], order_row["total"], order_row["mobile"], order_row["address"], order_row["created_at"]])
        
    output.seek(0)
    return StreamingResponse(output, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=orders.csv"})
