let selectedHelper = null;
let map = null;
let helperMarker = null;

const taskPrices = {
    "Cleaning": 500,
    "Cooking": 600,
    "Utensil cleaning": 300,
    "Full-time domestic help": 1500,
    "Other household work": 500,
};

function money(paise) {
    return `₹${(Number(paise || 0) / 100).toFixed(0)}`;
}

function selectedTaskPrice() {
    return taskPrices[document.getElementById("task").value] || 500;
}

function renderPrice() {
    const amount = selectedTaskPrice();
    const el = document.getElementById("taskPrice");
    if (el) el.textContent = `Service price: ₹${amount} • UPI only`;
}

async function loadHelpers() {
    const res = await fetch("/api/helpers");
    const helpers = await res.json();
    const box = document.getElementById("helpers");

    if (!helpers.length) {
        box.innerHTML = '<p class="muted">No helpers are online right now.</p>';
        return;
    }

    box.innerHTML = helpers.map(h => `
        <div class="helper">
            <label>
                <input type="radio" name="helper" value="${h.id}" onchange="selectedHelper=${h.id}">
                <b>${h.name}</b>
                <span class="online">● Online</span><br>
                📞 ${h.phone}
            </label>
        </div>
    `).join("");
}

async function createBooking() {
    if (!selectedHelper) {
        document.getElementById("bookingMsg").textContent = "Please select a helper.";
        return;
    }

    const res = await fetch("/api/bookings", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({
            helper_id: selectedHelper,
            task: document.getElementById("task").value,
            address: document.getElementById("address").value
        })
    });

    const data = await res.json();
    document.getElementById("bookingMsg").textContent =
        data.success ? `Booking #${data.booking_id} created for ₹${data.amount}. Pay after helper accepts.` : data.message;

    loadBookings();
}

async function payForBooking(bookingId) {
    const configRes = await fetch("/api/payments/config");
    const config = await configRes.json();

    if (!config.configured) {
        alert("Razorpay is not configured yet. Add the Test Key ID and Secret in the terminal environment.");
        return;
    }

    const orderRes = await fetch(`/api/payments/order/${bookingId}`, {method: "POST"});
    const order = await orderRes.json();

    if (!order.success) {
        alert(order.message || "Could not create payment order.");
        return;
    }

    const options = {
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        name: "Pronto",
        description: `Domestic help booking #${bookingId}`,
        order_id: order.order_id,
        method: "upi",
        prefill: {
            name: order.customer_name || "Pronto Customer",
            email: order.customer_email || "",
            contact: order.customer_phone || ""
        },
        notes: {
            booking_id: String(bookingId)
        },
        config: {
            display: {
                blocks: {
                    upi_only: {
                        name: "Pay via UPI",
                        instruments: [{method: "upi"}]
                    }
                },
                sequence: ["block.upi_only"],
                preferences: {show_default_blocks: false}
            }
        },
        handler: async function (response) {
            const verifyRes = await fetch("/api/payments/verify", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({
                    booking_id: bookingId,
                    razorpay_payment_id: response.razorpay_payment_id,
                    razorpay_order_id: response.razorpay_order_id,
                    razorpay_signature: response.razorpay_signature
                })
            });

            const result = await verifyRes.json();

            if (result.success) {
                alert(
                    `Payment successful!\n\n` +
                    `Customer paid: ${money(result.total)}\n` +
                    `Pronto commission (10%): ${money(result.commission)}\n` +
                    `Helper share: ${money(result.helper_amount)}\n\n` +
                    `${result.transfer_message}`
                );
                loadBookings();
            } else {
                alert(result.message || "Payment verification failed.");
            }
        },
        modal: {
            ondismiss: function() {
                console.log("Razorpay checkout closed");
            }
        },
        theme: {color: "#1f6feb"}
    };

    const rzp = new Razorpay(options);
    rzp.on("payment.failed", function(response) {
        alert(`Payment failed: ${response.error.description || "Please try again."}`);
    });
    rzp.open();
}

async function loadBookings() {
    const res = await fetch("/api/bookings");
    const bookings = await res.json();
    const box = document.getElementById("bookings");

    if (!bookings.length) {
        box.innerHTML = '<p class="muted">No bookings yet.</p>';
        return;
    }

    box.innerHTML = bookings.map(b => `
        <div class="job">
            <b>Booking #${b.id}</b>
            <p>Helper: ${b.helper_name}</p>
            <p>Task: ${b.task}</p>
            <p>Amount: <b>${money(b.amount_paise)}</b></p>
            <p>Status: <span class="status">${b.status}</span></p>
            <p>Payment: <span class="status ${b.payment_status === 'PAID' ? 'paid' : ''}">${b.payment_status || 'UNPAID'}</span></p>
            <p>📍 ${b.address || "Address not provided"}</p>
            ${b.status === "Accepted" && b.payment_status !== "PAID"
                ? `<button class="payment-btn" onclick="payForBooking(${b.id})">💳 Pay ${money(b.amount_paise)} via UPI</button>`
                : ""}
            ${b.payment_status === "PAID"
                ? `<div class="payment-summary"><b>Payment verified ✅</b><br>Pronto: ${money(b.platform_commission_paise)} • Helper: ${money(b.helper_payout_paise)}<br>Settlement: ${b.settlement_status || "PENDING"}</div>`
                : ""}
        </div>
    `).join("");

    const active = bookings.find(b =>
        ["Accepted","On the way","Arrived","Job started"].includes(b.status)
    );

    if (active && active.helper_latitude && active.helper_longitude) {
        updateMap(active.helper_latitude, active.helper_longitude, active.helper_name);
    }
}

function updateMap(lat, lng, name) {
    if (!map) {
        map = L.map("map").setView([lat, lng], 15);
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
            attribution: "&copy; OpenStreetMap contributors"
        }).addTo(map);
    } else {
        map.setView([lat, lng], 15);
    }

    if (!helperMarker) {
        helperMarker = L.marker([lat, lng]).addTo(map);
    } else {
        helperMarker.setLatLng([lat, lng]);
    }

    helperMarker.bindPopup("Helper: " + name).openPopup();
}

async function sendSOS() {
    if (!confirm("Send emergency SOS alert?")) return;

    navigator.geolocation.getCurrentPosition(async pos => {
        await fetch("/api/sos", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({
                latitude: pos.coords.latitude,
                longitude: pos.coords.longitude
            })
        });
        alert("SOS alert sent.");
    }, async () => {
        await fetch("/api/sos", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({})
        });
        alert("SOS alert created, but GPS permission was unavailable.");
    });
}

document.getElementById("task").addEventListener("change", renderPrice);
renderPrice();
loadHelpers();
loadBookings();
setInterval(loadBookings, 3000);
