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
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import List, Dict, Any

# Configure logging
logging.basicConfig(level=logging.INFO)

# --- Config ---
DB_NAME = "order.db"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "adminpass"
USER_PASSWORD = "userpass"
FAKE_TOKEN = secrets.token_hex(16)
UPI_ID = "test@okaxis" 

# --- QR code generation utility for UPI payments ---
def generate_upi_qr(upi_id: str, amount: float) -> str:
    """Generates a Base64 encoded PNG QR code for a UPI payment link."""
    # FIX: Ensure amount is explicitly formatted as a string for safety
    try:
        safe_amount = float(amount)
        if safe_amount <= 0:
            raise ValueError("Cannot generate QR code for zero or negative amount.")
            
        # Explicitly format the amount to a string with two decimal places
        amount_str = f"{safe_amount:.2f}" 
        
        # Use the strictly formatted string in the URL
        upi_url = f"upi://pay?pa={upi_id}&am={amount_str}&cu=INR" 
        
        img = qrcode.make(upi_url)
        buf = BytesIO()
        img.save(buf, format='PNG')
        img_bytes = buf.getvalue()
        base64_img = base64.b64encode(img_bytes).decode('utf-8')
        return f"data:image/png;base64,{base64_img}"
    except Exception as e:
        logging.error(f"Error generating UPI QR code with amount {amount}: {e}", exc_info=True)
        # Re-raise as a custom error that the calling function can catch
        raise RuntimeError("QR_CODE_GENERATION_FAILED")

# --- DB Utility Functions ---

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn

def get_menu() -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM menu")
    items = cursor.fetchall()
    conn.close()
    return [dict(item) for item in items]

def add_menu_item(name: str, price: float):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO menu (name, price) VALUES (?, ?)", (name, price))
    conn.commit()
    conn.close()

def update_menu(items: List[Dict[str, Any]]):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM menu")
    cursor.execute("DELETE FROM sqlite_sequence WHERE name='menu';")
    for item in items:
        if item.get('id'):
            cursor.execute("INSERT INTO menu (id, name, price) VALUES (?, ?, ?)", (item['id'], item['name'], item['price']))
        else:
            cursor.execute("INSERT INTO menu (name, price) VALUES (?, ?)", (item['name'], item['price']))
    conn.commit()
    conn.close()

def get_or_create_session_id(request: Request, response: Response) -> str:
    session_id = request.cookies.get('session_id')
    if not session_id:
        session_id = secrets.token_hex(16)
        response.set_cookie(
            key='session_id', 
            value=session_id, 
            httponly=True, 
            samesite="Lax"
        )
    return session_id

def add_to_cart(session_id: str, menu_id: int, quantity: int):
    conn = get_db()
    cursor = conn.cursor()
    
    if quantity <= 0:
        conn.close()
        raise HTTPException(status_code=400, detail="Quantity must be positive.")
    
    cursor.execute("SELECT id FROM menu WHERE id = ?", (menu_id,))
    if cursor.fetchone() is None:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Menu item with ID {menu_id} not found.")

    cursor.execute(
        "SELECT id, quantity FROM cart WHERE session_id = ? AND menu_id = ?",
        (session_id, menu_id)
    )
    existing_item = cursor.fetchone()
    
    if existing_item:
        new_quantity = existing_item['quantity'] + quantity
        cursor.execute(
            "UPDATE cart SET quantity = ? WHERE id = ?",
            (new_quantity, existing_item['id'])
        )
    else:
        cursor.execute(
            "INSERT INTO cart (session_id, menu_id, quantity) VALUES (?, ?, ?)",
            (session_id, menu_id, quantity)
        )
        
    conn.commit()
    conn.close()

def update_cart_quantity(session_id: str, cart_id: int, quantity: int):
    conn = get_db()
    cursor = conn.cursor()

    if quantity <= 0:
        cursor.execute(
            "DELETE FROM cart WHERE id = ? AND session_id = ?",
            (cart_id, session_id)
        )
    else:
        cursor.execute(
            "SELECT id FROM cart WHERE id = ? AND session_id = ?",
            (cart_id, session_id)
        )
        if cursor.fetchone() is None:
            conn.close()
            raise HTTPException(status_code=404, detail="Cart item not found or does not belong to session.")

        cursor.execute(
            "UPDATE cart SET quantity = ? WHERE id = ?",
            (quantity, cart_id)
        )
        
    conn.commit()
    conn.close()

def get_cart(session_id: str) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            c.id as cart_id, 
            c.quantity, 
            m.id as menu_id, 
            m.name, 
            m.price 
        FROM cart c 
        JOIN menu m ON c.menu_id = m.id 
        WHERE c.session_id = ?
    """, (session_id,))
    cart_items = cursor.fetchall()
    conn.close()
    return [dict(item) for item in cart_items]

def remove_from_cart(session_id: str, cart_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM cart WHERE id = ? AND session_id = ?",
        (cart_id, session_id)
    )
    conn.commit()
    conn.close()

def clear_cart(session_id: str):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM cart WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()

def create_order(total: float, mobile: str, address: str):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO orders (total, mobile, address) VALUES (?, ?, ?)", 
        (total, mobile, address)
    )
    conn.commit()
    conn.close()

# --- DB Initialization (Schema and Seeding) ---
def init_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")
    
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS menu (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price REAL NOT NULL
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cart (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        menu_id INTEGER,
        quantity INTEGER,
        session_id TEXT NOT NULL,
        FOREIGN KEY(menu_id) REFERENCES menu(id) ON DELETE CASCADE
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        total REAL NOT NULL,
        mobile TEXT NOT NULL,
        address TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("SELECT COUNT(*) FROM menu")
    if cursor.fetchone()[0] == 0:
        default_menu = [
            ("Pizza", 200.0),
            ("Burger", 100.0),
            ("Pasta", 150.0)
        ]
        cursor.executemany(
            "INSERT INTO menu (name, price) VALUES (?, ?)", 
            default_menu
        )
    
    conn.commit()
    conn.close()

init_db()

# --- FastAPI App Setup ---
app = FastAPI()
static_dir = os.path.dirname(os.path.abspath(__file__))
app.mount("/static", StaticFiles(directory=static_dir), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Models (No Change) ---
class MenuItem(BaseModel):
    id: int | None = None
    name: str
    price: float

class CartItemIn(BaseModel):
    menu_id: int
    quantity: int

class CartItemUpdate(BaseModel):
    cart_id: int
    quantity: int

class CartItemOut(BaseModel):
    cart_id: int
    menu_id: int
    quantity: int
    name: str
    price: float

class CheckoutData(BaseModel):
    mobile: str
    address: str

class AdminMenuUpdate(BaseModel):
    items: List[MenuItem]

class NewMenuItem(BaseModel):
    name: str
    price: float

class Token(BaseModel):
    access_token: str
    token_type: str

# --- Security ---
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/token")

@app.post("/token", response_model=Token)
def login(response: Response, form_data: OAuth2PasswordRequestForm = Depends()):
    if form_data.username == ADMIN_USERNAME and form_data.password == ADMIN_PASSWORD:
        token_data = {"access_token": FAKE_TOKEN, "token_type": "bearer"}
        res = JSONResponse(content=token_data) 
        # Set cookie on successful admin login
        res.set_cookie(key='access_token', value=FAKE_TOKEN, httponly=True, samesite="Lax")
        return res
    elif form_data.username == "user" and form_data.password == USER_PASSWORD:
        return {"access_token": "user-token", "token_type": "bearer"}
    else:
        raise HTTPException(status_code=401, detail="Invalid credentials")

# FIX: Check cookie for admin token persistence on refresh
def get_current_admin(request: Request, token: str = Depends(oauth2_scheme)):
    # 1. Check Authorization header (standard OAuth2, used immediately after login)
    if token == FAKE_TOKEN:
        return ADMIN_USERNAME
    
    # 2. Check cookies (used after refresh)
    cookie_token = request.cookies.get('access_token')
    if cookie_token == FAKE_TOKEN:
        return ADMIN_USERNAME
        
    raise HTTPException(status_code=401, detail="Not authenticated")

# --- Frontend Routes (SPA) (No Change) ---

@app.get("/")
@app.get("/index.html")
@app.get("/login")
def serve_frontend_files():
    return FileResponse(os.path.join(static_dir, "index.html"))

@app.get("/admin")
def serve_admin(request: Request):
    # This route correctly checks the cookie, but the API endpoints need the dependency fix
    token = request.cookies.get('access_token')
    if token == FAKE_TOKEN:
        return FileResponse(os.path.join(static_dir, "index.html"))
    else:
        return Response("<h2>Not authorized. Please log in as admin.</h2>", media_type="text/html", status_code=401)

@app.get("/app.js")
def serve_app_js():
    return FileResponse(os.path.join(static_dir, "app.js"))

# --- Public API Routes (Menu & Cart) ---

@app.get("/menu", response_model=List[MenuItem])
def read_menu():
    return get_menu()

@app.post("/cart")
def add_item_to_cart_endpoint(
    item: CartItemIn, 
    request: Request, 
    response: Response
):
    session_id = get_or_create_session_id(request, response)
    add_to_cart(session_id, item.menu_id, item.quantity) 
    return {"message": "Item added to cart"}

@app.post("/cart/update")
def update_item_in_cart(
    update: CartItemUpdate, 
    request: Request, 
    response: Response
):
    session_id = get_or_create_session_id(request, response)
    update_cart_quantity(session_id, update.cart_id, update.quantity)
    return {"message": "Cart item updated"}

@app.get("/cart", response_model=List[CartItemOut])
def view_cart(request: Request, response: Response):
    session_id = get_or_create_session_id(request, response)
    return get_cart(session_id)

@app.delete("/cart/{cart_id}")
def delete_cart_item(cart_id: int, request: Request, response: Response):
    session_id = get_or_create_session_id(request, response)
    remove_from_cart(session_id, cart_id)
    return {"message": "Item removed from cart"}

@app.post("/checkout")
def checkout(data: CheckoutData, request: Request, response: Response):
    session_id = get_or_create_session_id(request, response)
    
    try:
        cart = get_cart(session_id)
        
        # Recalculate total accurately and ensure it's a float
        total = float(round(sum([item['price'] * item['quantity'] for item in cart]), 2))

        if not cart or total <= 0:
            raise HTTPException(status_code=400, detail="Cart is empty or total is zero. Cannot checkout.")

        # 1. Create Order and Clear Cart
        create_order(total, data.mobile, data.address)
        clear_cart(session_id) 

        # 2. Generate the QR code 
        qr_img = generate_upi_qr(UPI_ID, total)
        
        return {
            "total": total, 
            "qr_code": qr_img, 
            "message": f"Order placed successfully! Scan QR to complete payment of ₹{total:.2f} to {UPI_ID}."
        }
        
    except HTTPException as e:
        raise e
    except RuntimeError as e:
        # Catch custom QR generation failure
        if str(e) == "QR_CODE_GENERATION_FAILED":
            # This is the exact error message the client is getting
            raise HTTPException(status_code=500, detail="Failed to generate payment QR code.")
        raise HTTPException(status_code=500, detail="An unknown error occurred during processing.")
    except Exception as e:
        # Catch all other exceptions 
        logging.error(f"Critical error during checkout (session_id: {session_id}, Error: {e})", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Checkout failed due to a server error. See server logs for details.")

# --- Admin API Routes ---

@app.post("/admin/menu/add")
def admin_add_menu_item(item: NewMenuItem, admin: str = Depends(get_current_admin)):
    add_menu_item(item.name, item.price)
    return {"message": "Menu item added"}

@app.delete("/admin/menu/remove/{item_id}")
def admin_remove_menu_item(item_id: int, admin: str = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM menu WHERE id = ?", (item_id,))
    if cursor.fetchone() is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Menu item not found")

    cursor.execute("DELETE FROM menu WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    return {"message": "Menu item removed"}

@app.post("/admin/menu")
def admin_update_menu(update: AdminMenuUpdate, admin: str = Depends(get_current_admin)):
    items = [item.dict() for item in update.items]
    update_menu(items)
    return {"message": "Menu updated"}

@app.get("/admin/orders/csv")
def export_orders_csv(admin: str = Depends(get_current_admin)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, total, mobile, address, created_at FROM orders")
    orders = cursor.fetchall()
    conn.close()
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow(["id", "total", "mobile", "address", "created_at"])
    
    # FIX: Ensure the loop variable is correct (order_row)
    for order_row in orders: 
        writer.writerow([order_row["id"], order_row["total"], order_row["mobile"], order_row["address"], order_row["created_at"]])
        
    output.seek(0)
    return StreamingResponse(
        output, 
        media_type="text/csv", 
        headers={"Content-Disposition": "attachment; filename=orders.csv"}
    )