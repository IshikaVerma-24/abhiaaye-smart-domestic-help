let online = false;
let currentLocation = null;
let map = null;
let marker = null;

async function getMe() {
    const res = await fetch("/api/me");
    const me = await res.json();

    online = !!me.is_online;

    document.getElementById("onlineToggle").checked = online;

    updateAvailabilityText();

    if (online) {
        startLocationSharing();
    }
}

function updateAvailabilityText() {
    const text = document.getElementById("availabilityText");
    text.textContent = online ? "You are Online — accepting requests" : "You are Offline";
    text.className = online ? "online" : "offline";
}

document.getElementById("onlineToggle").addEventListener("change", async function() {
    online = this.checked;
    await fetch("/api/availability", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({online})
    });
    updateAvailabilityText();

    if (online) startLocationSharing();
});

async function loadJobs() {
    const res = await fetch("/api/bookings");
    const jobs = await res.json();
    const box = document.getElementById("jobs");

    if (!jobs.length) {
        box.innerHTML = '<p class="muted">No job requests yet.</p>';
        return;
    }

    box.innerHTML = jobs.map(b => {

        // Handle different possible backend field names
        const customerName =
            b.customer_name ||
            b.customer ||
            b.name ||
            "Customer";

        const customerPhone =
            b.customer_phone ||
            b.phone ||
            "Not available";

        let controls = "";

        if (b.status === "Requested") {
            controls = `
                <div class="actions">
                    <button class="success"
                        onclick="decision(${b.id}, 'accept')">
                        Accept
                    </button>

                    <button class="danger"
                        onclick="decision(${b.id}, 'decline')">
                        Decline
                    </button>
                </div>`;
        }

        else if (
            b.status !== "Declined" &&
            b.status !== "Completed"
        ) {
            controls = `
                <select onchange="changeStatus(${b.id}, this.value)">
                    ${[
                        "Accepted",
                        "On the way",
                        "Arrived",
                        "Job started",
                        "Completed"
                    ].map(s =>
                        `<option value="${s}" ${s === b.status ? "selected" : ""}>
                            ${s}
                        </option>`
                    ).join("")}
                </select>`;
        }

        return `
            <div class="job">

                <b>Booking #${b.id}</b>

                <p>
                    Customer: ${customerName}
                </p>

                <p>
                    Phone: ${customerPhone}
                </p>

                <p>
                    Task: ${b.task || "Not provided"}
                </p>

                <p>
                    Address: ${b.address || "Not provided"}
                </p>

                <p>
                    Status:
                    <span class="status">${b.status}</span>
                </p>

                ${controls}

            </div>
        `;

    }).join("");
}

async function decision(id, decisionValue) {

    try {

        const res = await fetch(`/api/bookings/${id}/decision`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                decision: decisionValue
            })
        });

        const data = await res.json();

        if (data.success) {

            if (decisionValue === "accept") {
                alert("Booking accepted successfully! ✅");
            } else {
                alert("Booking declined.");
            }

        } else {

            alert(data.message || "Unable to update booking.");

        }

        loadJobs();

    } catch (error) {

        console.error(error);
        alert("Something went wrong while updating the booking.");

    }
}

async function changeStatus(id, status) {
    const res = await fetch(`/api/bookings/${id}/status`, {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({status})
    });
    const data = await res.json();
    if (!data.success) alert(data.message);
    loadJobs();
}

function startLocationSharing() {
    if (!navigator.geolocation) {
        document.getElementById("locationText").textContent = "Geolocation is not supported.";
        return;
    }

    navigator.geolocation.watchPosition(async pos => {
        if (!online) return;

        currentLocation = {
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude
        };

        await fetch("/api/location", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify(currentLocation)
        });

        document.getElementById("locationText").textContent =
            `Sharing GPS: ${pos.coords.latitude.toFixed(5)}, ${pos.coords.longitude.toFixed(5)}`;

        if (!map) {
            map = L.map("helperMap").setView(
                [pos.coords.latitude, pos.coords.longitude], 15
            );
            L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
                attribution: "&copy; OpenStreetMap contributors"
            }).addTo(map);
            marker = L.marker([pos.coords.latitude, pos.coords.longitude])
                .addTo(map)
                .bindPopup("Your current location");
        } else {
            marker.setLatLng([pos.coords.latitude, pos.coords.longitude]);
            map.setView([pos.coords.latitude, pos.coords.longitude], 15);
        }
    }, () => {
        document.getElementById("locationText").textContent =
            "GPS permission denied/unavailable.";
    }, {enableHighAccuracy:true, maximumAge:3000});
}

async function sendSOS() {
    if (!confirm("Send emergency SOS alert?")) return;

    const send = async (lat=null, lng=null) => {
        await fetch("/api/sos", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({latitude:lat, longitude:lng})
        });
        alert("SOS alert sent to the Pronto safety/admin dashboard.");
    };

    if (currentLocation) {
        send(currentLocation.latitude, currentLocation.longitude);
    } else {
        navigator.geolocation.getCurrentPosition(
            p => send(p.coords.latitude, p.coords.longitude),
            () => send()
        );
    }
}

getMe();
loadJobs();
setInterval(loadJobs, 3000);
