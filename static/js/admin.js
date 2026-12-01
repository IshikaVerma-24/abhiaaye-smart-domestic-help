async function loadAdmin() {
    const res = await fetch("/api/admin/overview");
    const data = await res.json();

    const onlineHelpers = data.users.filter(u => u.role === "helper" && u.is_online).length;
    const activeBookings = data.bookings.filter(b =>
        !["Completed","Declined"].includes(b.status)
    ).length;
    const activeSOS = data.sos.filter(s => s.status === "ACTIVE").length;

    document.getElementById("stats").innerHTML = `
        <div class="stat"><b>${onlineHelpers}</b>Online Helpers</div>
        <div class="stat"><b>${activeBookings}</b>Active Bookings</div>
        <div class="stat"><b>${activeSOS}</b>Active SOS</div>
    `;

    document.getElementById("users").innerHTML = `
        <table>
            <tr><th>Name</th><th>Role</th><th>Phone/Email</th><th>Status</th></tr>
            ${data.users.map(u => `
                <tr>
                    <td>${u.name}</td>
                    <td>${u.role}</td>
                    <td>${u.email}</td>
                    <td>${u.role === "helper" ? (u.is_online ? "🟢 Online" : "⚪ Offline") : "-"}</td>
                </tr>
            `).join("")}
        </table>`;

    document.getElementById("adminBookings").innerHTML = data.bookings.length
        ? data.bookings.map(b => `
            <div class="job">
                <b>#${b.id}</b> — ${b.task}
                <br>Customer: ${b.customer_name}
                <br>Helper: ${b.helper_name}
                <br>Status: <span class="status">${b.status}</span>
            </div>`).join("")
        : '<p class="muted">No bookings.</p>';

    document.getElementById("payments").innerHTML = data.bookings.length
        ? data.bookings.map(b => `
            <div class="job">
                <b>Booking #${b.id}</b> — ${b.task}
                <p>Customer: ${b.customer_name} | Helper: ${b.helper_name}</p>
                <p>Total: ₹${((b.amount_paise || 0) / 100).toFixed(0)} | Pronto (10%): ₹${((b.platform_commission_paise || 0) / 100).toFixed(0)} | Helper: ₹${((b.helper_payout_paise || 0) / 100).toFixed(0)}</p>
                <p>Payment: <span class="status">${b.payment_status || "UNPAID"}</span> | Settlement: ${b.settlement_status || "NOT_STARTED"}</p>
                ${b.transfer_id ? `<p>Route Transfer: ${b.transfer_id}</p>` : ""}
            </div>`).join("")
        : '<p class="muted">No payments yet.</p>';

    document.getElementById("sos").innerHTML = data.sos.length
        ? data.sos.map(s => `
            <div class="job">
                <b>🚨 SOS #${s.id}</b>
                <p>User: ${s.name} (${s.phone})</p>
                <p>Location: ${s.latitude ?? "N/A"}, ${s.longitude ?? "N/A"}</p>
                <p>Status: ${s.status}</p>
                ${s.status === "ACTIVE" ? `<button class="success" onclick="resolveSOS(${s.id})">Resolve</button>` : ""}
            </div>`).join("")
        : '<p class="muted">No SOS alerts.</p>';
}

async function resolveSOS(id) {
    await fetch(`/api/admin/sos/${id}/resolve`, {method:"POST"});
    loadAdmin();
}

loadAdmin();
setInterval(loadAdmin, 3000);
