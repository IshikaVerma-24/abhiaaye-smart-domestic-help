# Abhiaaye – Smart Domestic Help Management System

## About the Project

Abhiaaye is a Smart Domestic Help Management System designed to connect customers with domestic helpers for reliable and organized household services.

The platform aims to simplify the process of finding and managing domestic helpers while improving communication, booking management, and service coordination between customers and helpers.

## Technologies Used

- **Backend:** Python, Flask
- **Database:** SQLite
- **Frontend:** HTML, CSS, JavaScript

## Key Features

- **Customer Interface:** Allows customers to access the platform and manage service bookings.
- **Helper Interface:** Allows helpers to manage their availability and booking requests.
- **Admin Interface:** Provides an interface for administrative operations.
- **Helper Availability:** Helpers can switch between online and offline status.
- **Booking Management:** Customers can create bookings, and helpers can accept and manage them.
- **Booking Status Tracking:** Tracks the service journey through different stages:
  - Requested
  - Accepted
  - On the way
  - Arrived
  - Job started
  - Completed
- **SOS Functionality:** Includes an SOS feature for customer and helper safety.
- **UPI Payment Option:** A UPI payment button is available in the customer interface. Actual payment gateway integration is not yet implemented.

## Project Structure

```text
Abhiaaye/
│
├── app.py
├── database.py
├── pronto.db
├── README.md
├── requirements.txt
│
├── static/
│   ├── css/
│   │   └── style.css
│   │
│   └── js/
│       ├── admin.js
│       ├── customer.js
│       └── helper.js
│
├── templates/
│   ├── admin.html
│   ├── base.html
│   ├── customer.html
│   ├── helper.html
│   └── login.html
│
└── venv/ (excluded from GitHub)
```

## Installation and Setup

### 1. Clone the Repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
```

### 2. Navigate to the Project Directory

```bash
cd abhiaaye-smart-domestic-help
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

### 4. Activate the Virtual Environment

For macOS/Linux:

```bash
source venv/bin/activate
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Run the Application

```bash
python app.py
```

### 7. Open in Browser

Visit:

http://127.0.0.1:5000

## Future Improvements

- Razorpay integration for secure online UPI payments.
- Automated platform commission calculation.
- Helper payout integration.
- Further improvements to customer and helper safety.
- Additional booking and service management features.

## Project Purpose

Abhiaaye was developed as a college live project to gain practical experience in web application development, backend programming, database management, and frontend integration.

The project focuses on building a structured platform for managing domestic help services.
