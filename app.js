// --- Food Ordering App JS ---
let menuCache = [];
let cartCache = [];
let adminMenuItems = [];

// Helper to replace alert() with a custom modal
function showNotification(message) {
    document.getElementById('notification-text').innerText = message;
    document.getElementById('notification-modal').style.display = 'flex';
}

// Routing logic
function showPage(page) {
    document.getElementById('page-login').style.display = 'none';
    document.getElementById('page-menu').style.display = 'none';
    document.getElementById('page-admin').style.display = 'none';
    const pageElement = document.getElementById(page);
    if (pageElement) {
        pageElement.style.display = '';
    }
    
    // Check auth status and fetch admin data if on the admin page
    if (page === 'page-admin') { 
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

// --- Menu Rendering ---
async function fetchMenu() {
    const res = await fetch('/menu');
    let menu = await res.json();
    menuCache = menu;
    // Render the menu only if we are on the public menu page
    if (window.location.pathname !== '/admin') {
        renderMenu();
    }
}

function renderMenu() {
    const menuDiv = document.getElementById('menu');
    menuDiv.innerHTML = '';
    menuCache.forEach(item => {
        const el = document.createElement('div');
        el.className = 'bg-white p-4 rounded-xl shadow flex justify-between items-center transition duration-150 hover:shadow-lg';
        el.innerHTML = `<span class="font-semibold text-lg text-gray-700">${item.name} - <span class="text-green-600">₹${item.price.toFixed(2)}</span></span>
            <button class='bg-blue-600 text-white px-3 py-1 rounded-lg hover:bg-blue-700 transition duration-150' onclick='addToCart(${item.id})'>Add to Cart</button>`;
        menuDiv.appendChild(el);
    });
}

// --- Cart Logic ---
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
         showNotification("Failed to add to cart: " + (await res.json()).detail);
    }
}

window.updateCartQuantity = async function(cartId, inputElement) {
    const quantity = parseInt(inputElement.value);

    if (isNaN(quantity) || quantity < 0) {
        showNotification("Invalid quantity. Quantity reset.");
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
         showNotification("Failed to update cart: " + (await res.json()).detail);
         fetchCart();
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
        cartDiv.innerHTML = '<div class="text-gray-500 italic p-4 bg-white rounded-lg shadow">Your cart is empty.</div>';
        return;
    }
    let total = 0;
    
    let table = `<table class='min-w-full bg-white rounded-xl shadow-lg overflow-hidden'><thead><tr><th class='px-4 py-3 text-left bg-gray-100'>Item</th><th class='px-4 py-3 text-center bg-gray-100'>Qty</th><th class='px-4 py-3 text-right bg-gray-100'>Price</th><th class='px-4 py-3 text-right bg-gray-100'>Total</th><th class='px-4 py-3 text-right bg-gray-100'>Action</th></tr></thead><tbody>`;
    cartCache.forEach(item => {
        const itemTotal = item.price * item.quantity;
        total += itemTotal;
        
        table += `<tr class="border-t border-gray-100">
            <td class='px-4 py-3 text-gray-700'>${item.name}</td>
            <td class='px-4 py-3 text-center'>
                <input type='number' 
                       value='${item.quantity}' 
                       min='0' 
                       class='border border-gray-300 p-1 rounded w-16 text-center focus:border-blue-500' 
                       onchange='updateCartQuantity(${item.cart_id}, this)' />
            </td>
            <td class='px-4 py-3 text-right text-gray-700'>₹${item.price.toFixed(2)}</td>
            <td class='px-4 py-3 text-right font-semibold text-gray-800'>₹${itemTotal.toFixed(2)}</td>
            <td class='px-4 py-3 text-right'><button class='bg-red-500 hover:bg-red-600 text-white px-3 py-1 rounded-lg text-sm transition duration-150' onclick='removeFromCart(${item.cart_id})'>Remove</button></td>
        </tr>`;
    });
    table += `</tbody><tfoot><tr class='bg-gray-100 font-bold'><td colspan='3' class='px-4 py-3 text-right'>Cart Total</td><td class='px-4 py-3 text-right text-lg text-green-700'>₹${total.toFixed(2)}</td><td></td></tr></tfoot></table>`;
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
        showNotification("Failed to remove from cart.");
    }
}

// --- Checkout Logic ---

function showCheckoutForm() {
    const cartTotal = cartCache.reduce((sum, item) => sum + item.price * item.quantity, 0);
    
    if (cartTotal <= 0) {
        document.getElementById('checkout').innerHTML = '<div class="text-red-500 font-semibold p-4 bg-red-100 rounded-lg">Your cart is empty. Please add items to checkout.</div>';
        return;
    }
    
    document.getElementById('checkout').innerHTML = `
        <form id='checkoutForm' class='bg-white p-6 rounded-xl shadow-lg max-w-md mx-auto mt-6'>
            <div class='mb-4 text-xl font-bold text-gray-800'>Total: <span class="text-green-600">₹${cartTotal.toFixed(2)}</span></div>
            <input name='mobile' type='tel' pattern='[0-9]{10}' required class='border border-gray-300 p-3 rounded-lg w-full mb-3 focus:border-blue-500' placeholder='Mobile Number (10 digits)' />
            <input name='address' type='text' required class='border border-gray-300 p-3 rounded-lg w-full mb-4 focus:border-blue-500' placeholder='Delivery Address' />
            <button type='submit' class='bg-blue-600 hover:bg-blue-700 text-white font-semibold px-4 py-3 rounded-lg w-full transition duration-150'>Proceed to Pay</button>
        </form>
        <div id='checkoutResult' class="mt-6 p-4 text-center bg-yellow-50 rounded-lg shadow"></div>
    `;
    document.getElementById('checkoutForm').onsubmit = async function(e) {
        e.preventDefault();
        const mobile = e.target.mobile.value;
        const address = e.target.address.value;

        const resultDiv = document.getElementById('checkoutResult');
        resultDiv.innerHTML = '<div class="text-gray-600">Processing order...</div>';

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
                qrHtml = `<img src='${data.qr_code}' alt='UPI QR' class='mt-4 mb-4 w-52 h-52 mx-auto border-4 border-gray-200 rounded-lg p-2' />`;
            }
            resultDiv.innerHTML = `<div class='text-xl font-bold text-green-700'>Order Confirmed!</div>
                                   <div class='text-2xl font-extrabold text-blue-600 mt-2'>Total: ₹${data.total.toFixed(2)}</div>
                                   ${qrHtml}
                                   <div class='font-medium text-gray-700'>${data.message}</div>`;
            fetchCart(); // Clear the local cart view
        } else {
             resultDiv.innerHTML = `<div class='text-red-600 font-bold'>Checkout Error:</div><div class="text-red-500">${data.detail || 'An unknown server error occurred.'}</div>`;
             showNotification(`Checkout Error: ${data.detail || 'An unknown server error occurred.'}`);
        }
    };
}
const checkoutBtn = document.getElementById('checkoutBtn');
if (checkoutBtn) {
    checkoutBtn.onclick = showCheckoutForm;
}

// --- Admin Menu Management ---
async function fetchAdminMenu() {
    // FIX: Check authentication status first for redirection
    const authRes = await fetch('/admin/auth_check', { credentials: 'include' });
    
    if (authRes.status === 401) {
        const data = await authRes.json().catch(() => ({}));
        showNotification(data.detail || "Access denied. Please log in as Admin.");
        // Redirect to login page
        window.history.pushState({}, '', '/login');
        route();
        return;
    }

    // If authenticated, fetch the public menu data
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
        html += `<div class='flex flex-wrap items-center gap-3 p-2 border-b last:border-b-0'>
            <span class="w-12 text-gray-500 text-sm">ID: ${item.id}</span>
            <input type='text' value='${item.name}' placeholder='Item Name' class='border p-2 rounded w-48 focus:border-blue-500' onchange='updateAdminItemName(${idx}, this.value)' />
            <input type='number' value='${item.price.toFixed(2)}' placeholder='Price' class='border p-2 rounded w-24 focus:border-blue-500' onchange='updateAdminItemPrice(${idx}, this.value)' />
            <button type='button' class='bg-red-500 hover:bg-red-600 text-white px-3 py-2 rounded-lg transition duration-150 text-sm ml-auto' onclick='removeAdminItemAPI(${item.id})'>Remove</button>
        </div>`;
    });
    
    html += `<div class="flex gap-4 p-2 pt-4 border-t mt-4">
        <button type='button' class='bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-semibold transition duration-150' onclick='addAdminItemAPI()'>Add New Item</button>
        <button type='button' class='bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg font-semibold transition duration-150' onclick='saveAdminMenuAPI()'>Save All Changes</button>
        <a href='/admin/orders/csv' target='_blank' class='bg-gray-600 hover:bg-gray-700 text-white px-4 py-2 rounded-lg font-semibold transition duration-150'>Export Orders CSV</a>
        <a href='/' class='bg-yellow-500 hover:bg-yellow-600 text-white px-4 py-2 rounded-lg font-semibold transition duration-150 ml-auto'>Go to Menu</a>
    </div>`;
    
    adminForm.innerHTML = html;
}
window.updateAdminItemName = function(idx, val) {
    adminMenuItems[idx].name = val;
}
window.updateAdminItemPrice = function(idx, val) {
    adminMenuItems[idx].price = Number(val);
}

// Admin API calls now use the secure cookie via credentials: 'include'
window.removeAdminItemAPI = async function(id) {
    const res = await fetch(`/admin/menu/remove/${id}`, {
        method: 'DELETE',
        credentials: 'include' 
    });
    const msg = document.getElementById('adminMsg');
    const data = await res.json().catch(() => ({}));
    if (res.ok) {
        msg.innerText = 'Item removed successfully!';
        await fetchAdminMenu(); 
    } else {
        showNotification(data.detail || 'Failed to remove item. Authentication failed.');
        msg.innerText = `Error: ${data.detail || 'Failed to remove item.'}`;
    }
}

window.addAdminItemAPI = async function() {
    const name = prompt('Enter item name:');
    if (!name) return;
    const price = parseFloat(prompt('Enter item price:'));
    if (isNaN(price) || price < 0) { showNotification("Invalid price entered."); return; }
    
    const res = await fetch('/admin/menu/add', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name, price}),
        credentials: 'include'
    });
    const msg = document.getElementById('adminMsg');
    const data = await res.json().catch(() => ({}));
    if (res.ok) {
        msg.innerText = 'Item added successfully!';
        await fetchAdminMenu(); 
    } else {
        showNotification(data.detail || 'Failed to add item. Authentication failed.');
        msg.innerText = `Error: ${data.detail || 'Failed to add item.'}`;
    }
}

window.saveAdminMenuAPI = async function() {
    const res = await fetch('/admin/menu', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({items: adminMenuItems}),
        credentials: 'include'
    });
    const msg = document.getElementById('adminMsg');
    const data = await res.json().catch(() => ({}));
    if (res.ok) {
        msg.innerText = 'All changes saved successfully!';
        await fetchAdminMenu();
    } else {
        showNotification(data.detail || 'Failed to save changes. Authentication failed.');
        msg.innerText = `Error: ${data.detail || 'Failed to save changes.'}`;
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
        credentials: 'include' // Essential to receive and send the security cookie
    });
    const loginMsg = document.getElementById('loginMsg');
    if (res.ok) {
        loginMsg.innerText = 'Login successful!';
        if (username === 'admin') {
            window.history.pushState({}, '', '/admin');
            route();
        } else {
             window.history.pushState({}, '', '/');
             route();
        }
    } else {
        loginMsg.innerText = 'Login failed! Check credentials.';
        showNotification("Login failed. Please check the username and password.");
    }
};

// --- Initial Load ---
route();
fetchMenu();
fetchCart();