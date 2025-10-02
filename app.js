// --- Food Ordering App JS ---
let menuCache = [];
let cartCache = [];
let adminToken = null;
let adminMenuItems = [];

// Routing logic
function showPage(page) {
    document.getElementById('page-login').style.display = 'none';
    document.getElementById('page-menu').style.display = 'none';
    document.getElementById('page-admin').style.display = 'none';
    const pageElement = document.getElementById(page);
    if (pageElement) {
        pageElement.style.display = '';
    }
    if (page === 'page-admin' && adminToken) {
        fetchAdminMenu();
    }
}
function route() {
    const path = window.location.pathname;
    if (path === '/login') {
        showPage('page-login');
    } else if (path === '/admin') {
        showPage('page-admin');
    } else {
        showPage('page-menu');
    }
}
window.addEventListener('popstate', route);

// --- Menu ---
async function fetchMenu() {
    const res = await fetch('/menu');
    let menu = await res.json();
    menuCache = menu;
    renderMenu();
}
function renderMenu() {
    const menuDiv = document.getElementById('menu');
    menuDiv.innerHTML = '';
    menuCache.forEach(item => {
        const el = document.createElement('div');
        el.className = 'bg-white p-4 rounded shadow flex justify-between items-center';
        el.innerHTML = `<span>${item.name} - ₹${item.price.toFixed(2)}</span>
            <button class='bg-blue-500 text-white px-2 py-1 rounded' onclick='addToCart(${item.id})'>Add to Cart</button>`;
        menuDiv.appendChild(el);
    });
}

// --- Cart ---
async function addToCart(menuId) {
    const res = await fetch('/cart', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({menu_id: menuId, quantity: 1}),
        credentials: 'include' 
    });
    if (res.ok) {
        fetchCart();
    } else {
         alert("Failed to add to cart: " + (await res.json()).detail);
    }
}

// NEW FUNCTION: Update Quantity
window.updateCartQuantity = async function(cartId, inputElement) {
    const quantity = parseInt(inputElement.value);

    if (isNaN(quantity) || quantity < 0) {
        alert("Invalid quantity.");
        // Re-fetch to revert to the correct stored quantity
        fetchCart(); 
        return;
    }

    const res = await fetch('/cart/update', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({cart_id: cartId, quantity: quantity}),
        credentials: 'include' 
    });

    if (res.ok) {
        fetchCart();
    } else {
         alert("Failed to update cart: " + (await res.json()).detail);
         fetchCart(); // Re-fetch on error to ensure visual consistency
    }
}

async function fetchCart() {
    const res = await fetch('/cart', { credentials: 'include' });
    cartCache = await res.json();
    renderCart();
}

function renderCart() {
    const cartDiv = document.getElementById('cart');
    cartDiv.innerHTML = '';
    if (!cartCache.length) {
        cartDiv.innerHTML = '<div class="text-gray-500">Cart is empty.</div>';
        return;
    }
    let total = 0;
    
    let table = `<table class='min-w-full bg-white rounded shadow'><thead><tr><th class='px-4 py-2 text-left'>Item</th><th class='px-4 py-2 text-center'>Qty</th><th class='px-4 py-2 text-right'>Price</th><th class='px-4 py-2 text-right'>Total</th><th class='px-4 py-2 text-right'>Action</th></tr></thead><tbody>`;
    cartCache.forEach(item => {
        const itemTotal = item.price * item.quantity;
        total += itemTotal;
        
        // FIX: Added input element for quantity change
        table += `<tr>
            <td class='px-4 py-2'>${item.name}</td>
            <td class='px-4 py-2 text-center'>
                <input type='number' 
                       value='${item.quantity}' 
                       min='0' 
                       class='border p-1 rounded w-16 text-center' 
                       onchange='updateCartQuantity(${item.cart_id}, this)' />
            </td>
            <td class='px-4 py-2 text-right'>₹${item.price.toFixed(2)}</td>
            <td class='px-4 py-2 text-right'>₹${itemTotal.toFixed(2)}</td>
            <td class='px-4 py-2 text-right'><button class='bg-red-500 text-white px-2 py-1 rounded' onclick='removeFromCart(${item.cart_id})'>Remove</button></td>
        </tr>`;
    });
    table += `</tbody><tfoot><tr class='bg-gray-100 font-bold'><td colspan='3' class='px-4 py-2 text-right'>Total</td><td class='px-4 py-2 text-right'>₹${total.toFixed(2)}</td><td></td></tr></tfoot></table>`;
    cartDiv.innerHTML = table;
}
async function removeFromCart(cartId) {
    const res = await fetch(`/cart/${cartId}`, {
        method: 'DELETE',
        credentials: 'include'
    });
    if (res.ok) {
        fetchCart();
    } else {
        alert("Failed to remove from cart.");
    }
}

// --- Checkout ---

function showCheckoutForm() {
    const cartTotal = cartCache.reduce((sum, item) => sum + item.price * item.quantity, 0);
    
    // Check if cart is empty before rendering form
    if (cartTotal <= 0) {
        document.getElementById('checkout').innerHTML = '<div class="text-red-500">Your cart is empty. Please add items to checkout.</div>';
        return;
    }
    
    document.getElementById('checkout').innerHTML = `
        <form id='checkoutForm' class='bg-white p-4 rounded shadow max-w-md mx-auto mt-4'>
            <div class='mb-2 text-lg font-bold'>Total: ₹${cartTotal.toFixed(2)}</div>
            <input name='mobile' type='tel' pattern='[0-9]{10}' required class='border p-2 rounded w-full mb-2' placeholder='Mobile Number (10 digits)' />
            <input name='address' type='text' required class='border p-2 rounded w-full mb-2' placeholder='Delivery Address' />
            <button type='submit' class='bg-blue-500 text-white px-4 py-2 rounded w-full'>Proceed to Pay</button>
        </form>
        <div id='checkoutResult'></div>
    `;
    document.getElementById('checkoutForm').onsubmit = async function(e) {
        e.preventDefault();
        const mobile = e.target.mobile.value;
        const address = e.target.address.value;

        const res = await fetch('/checkout', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({mobile, address}),
            credentials: 'include' 
        });
        
        const data = await res.json();
        
        if (res.ok) {
            let qrHtml = '';
            if (data.qr_code) {
                qrHtml = `<img src='${data.qr_code}' alt='UPI QR' class='mt-4 mb-2 w-48 h-48 mx-auto' />`;
            }
            document.getElementById('checkoutResult').innerHTML = `<div class='text-xl'>Total: ₹${data.total.toFixed(2)}</div>${qrHtml}<div>${data.message}</div>`;
            fetchCart(); // Clear the local cart view
        } else {
             // Handle 400 or other errors from the server
             document.getElementById('checkoutResult').innerHTML = `<div class='text-red-500'>Checkout Error: ${data.detail || 'An unknown error occurred.'}</div>`;
        }
    };
}
const checkoutBtn = document.getElementById('checkoutBtn');
if (checkoutBtn) {
    checkoutBtn.onclick = showCheckoutForm;
}

// --- Admin Menu Management ---
async function fetchAdminMenu() {
    const menuRes = await fetch('/menu');
    adminMenuItems = await menuRes.json();
    menuCache = adminMenuItems; 
    renderMenu(); 
    renderAdminMenu(); 
}

function renderAdminMenu() {
    const adminForm = document.getElementById('adminForm');
    if (!adminForm) return;

    let html = '';
    adminMenuItems.forEach((item, idx) => {
        html += `<div class='flex gap-2 items-center mb-2'>
            <input type='text' value='${item.name}' class='border p-1 rounded w-32' onchange='updateAdminItemName(${idx}, this.value)' />
            <input type='number' value='${item.price.toFixed(2)}' class='border p-1 rounded w-20' onchange='updateAdminItemPrice(${idx}, this.value)' />
            <button type='button' class='bg-red-500 text-white px-2 py-1 rounded' onclick='removeAdminItemAPI(${item.id})'>Remove</button>
        </div>`;
    });
    
    html += `<button type='button' class='bg-blue-500 text-white px-2 py-1 rounded' onclick='addAdminItemAPI()'>Add New Item (via Prompt)</button>`;
    html += `<button type='button' class='bg-green-500 text-white px-2 py-1 rounded ml-2' onclick='saveAdminMenuAPI()'>Save All Changes</button>`;
    html += `<a href='/admin/orders/csv' target='_blank' class='ml-4 bg-gray-500 text-white px-2 py-1 rounded'>Export Orders CSV</a>`;
    html += `<a href='/' class='ml-4 bg-yellow-500 text-white px-2 py-1 rounded'>Go to Menu</a>`;
    
    adminForm.innerHTML = html;
}
window.updateAdminItemName = function(idx, val) {
    adminMenuItems[idx].name = val;
}
window.updateAdminItemPrice = function(idx, val) {
    adminMenuItems[idx].price = Number(val);
}

window.removeAdminItemAPI = async function(id) {
    const res = await fetch(`/admin/menu/remove/${id}`, {
        method: 'DELETE',
        headers: {
            'Authorization': `Bearer ${adminToken}`
        }
    });
    if (res.ok) {
        document.getElementById('adminMsg').innerText = 'Item removed!';
        await fetchAdminMenu(); 
    } else {
        const data = await res.json().catch(() => ({}));
        document.getElementById('adminMsg').innerText = data.detail || 'Failed to remove item.';
    }
}

window.addAdminItemAPI = async function() {
    const name = prompt('Enter item name:');
    if (!name) return;
    const price = parseFloat(prompt('Enter item price:'));
    if (isNaN(price)) return;
    const res = await fetch('/admin/menu/add', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${adminToken}`
        },
        body: JSON.stringify({name, price})
    });
    if (res.ok) {
        document.getElementById('adminMsg').innerText = 'Item added!';
        await fetchAdminMenu(); 
    } else {
        const data = await res.json().catch(() => ({}));
        document.getElementById('adminMsg').innerText = data.detail || 'Failed to add item.';
    }
}

window.saveAdminMenuAPI = async function() {
    const res = await fetch('/admin/menu', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${adminToken}`
        },
        body: JSON.stringify({items: adminMenuItems})
    });
    if (res.ok) {
        document.getElementById('adminMsg').innerText = 'All changes saved!';
        await fetchAdminMenu();
    } else {
        const data = await res.json().catch(() => ({}));
        document.getElementById('adminMsg').innerText = data.detail || 'Failed to save changes.';
    }
}

// --- Admin Login ---
document.getElementById('loginForm').onsubmit = async function(e) {
    e.preventDefault();
    const username = document.getElementById('loginUser').value;
    const password = document.getElementById('loginPass').value;
    const res = await fetch('/token', {
        method: 'POST',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: `username=${encodeURIComponent(username)}&password=${encodeURIComponent(password)}`,
        credentials: 'include'
    });
    if (res.ok) {
        const data = await res.json();
        document.getElementById('loginMsg').innerText = 'Login successful!';
        if (username === 'admin') {
            adminToken = data.access_token;
            await fetchAdminMenu(); 
            window.history.pushState({}, '', '/admin');
            route();
        } else {
             window.history.pushState({}, '', '/');
             route();
        }
    } else {
        document.getElementById('loginMsg').innerText = 'Login failed!';
    }
};

// --- Initial Load ---
route();
fetchMenu();
fetchCart();