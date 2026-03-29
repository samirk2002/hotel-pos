# Hotel POS System
### Hotel Aaradhya Pure Veg — Point of Sale System

A full-stack web-based POS system for restaurant management. Customers scan a QR code at their table to order food, kitchen staff manage preparation, billing staff process payments, and admin manages the entire system.

---

## Prerequisites

Make sure the following are installed on your system before starting:

| Software | Version | Download |
|---|---|---|
| Python | 3.10 or above | https://www.python.org/downloads/ |
| Node.js | 18 or above | https://nodejs.org/ |
| PostgreSQL | 14 or above | https://www.postgresql.org/download/ |
| Git (optional) | Latest | https://git-scm.com/ |

To verify installations, run in terminal:
```cmd
python --version
node --version
npm --version
psql --version
```

---

## Step 1 — Setup PostgreSQL Database

Open **pgAdmin** or **psql** terminal and create the database:

```sql
CREATE DATABASE hotel_pos;
```

Or via command line:
```cmd
psql -U postgres -c "CREATE DATABASE hotel_pos;"
```

> Default PostgreSQL username is `postgres` and password is `postgres`.
> If yours is different, update `DATABASE_URL` in `backend/.env` accordingly.

---

## Step 2 — Configure Backend Environment

Navigate to the backend folder and create a `.env` file:

```cmd
cd hotel-pos\backend
```

Create a file named `.env` with the following content:

```env
FLASK_ENV=development
SECRET_KEY=any-random-secret-string
JWT_SECRET_KEY=another-random-secret-string

# Database — update username/password if different
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/hotel_pos

# Razorpay — get keys from https://dashboard.razorpay.com/app/keys
RAZORPAY_KEY_ID=your-razorpay-key-id
RAZORPAY_KEY_SECRET=your-razorpay-key-secret

# Frontend URL — replace with your machine's IP address
FRONTEND_URL=http://YOUR_IP_ADDRESS:3001

# Hotel Details
HOTEL_NAME=Hotel Aaradhya Pure Veg
HOTEL_ADDRESS=S corner, Newasa-Shrirampur Road, Newasa BK, 414603
HOTEL_PHONE=+91 8087343453
HOTEL_EMAIL=info@hotelaaradhyapureveg.com
HOTEL_GSTIN=27AABCU9603R1ZX
```

> To find your machine's IP address, run `ipconfig` in terminal and look for **IPv4 Address**.

---

## Step 3 — Setup & Run Backend

Open a terminal and run the following commands one by one:

```cmd
cd hotel-pos\backend
```

```cmd
python -m venv venv
```

```cmd
venv\Scripts\activate
```

```cmd
pip install --upgrade pip setuptools wheel
```

```cmd
pip install -r requirements.txt
```

```cmd
flask db upgrade
```

```cmd
python seed.py
```

```cmd
python run.py
```

✅ Backend is running when you see:
```
Server initialized for threading.
* Running on http://0.0.0.0:5000
```

> If `flask db upgrade` fails with "no such table", run these first:
> ```cmd
> flask db init
> flask db migrate -m "initial migration"
> flask db upgrade
> ```

---

## Step 4 — Configure Frontend Environment

Navigate to the frontend folder and create a `.env` file:

```cmd
cd hotel-pos\frontend
```

Create a file named `.env` with the following content:

```env
PORT=3001
REACT_APP_API_URL=http://YOUR_IP_ADDRESS:5000/api
REACT_APP_SOCKET_URL=http://YOUR_IP_ADDRESS:5000
```

> Replace `YOUR_IP_ADDRESS` with your machine's actual IP (e.g. `192.168.1.10`).
> This is required so customers on their phones can reach the backend after scanning QR codes.

---

## Step 5 — Setup & Run Frontend

Open a **new terminal** (keep backend terminal open) and run:

```cmd
cd hotel-pos\frontend
```

```cmd
npm install --legacy-peer-deps
```

```cmd
npm start
```

✅ Frontend is running when you see:
```
Compiled successfully!
Local: http://localhost:3001
```

---

## Step 6 — Access the System

Open your browser and go to:

| Role | URL | Default Login |
|---|---|---|
| Admin | `http://localhost:3001/admin` | admin@hotel.com / admin123 |
| Kitchen Staff | `http://localhost:3001/kitchen` | kitchen@hotel.com / kitchen123 |
| Billing Staff | `http://localhost:3001/billing` | billing@hotel.com / billing123 |
| Waiter | `http://localhost:3001/waiter` | waiter@hotel.com / waiter123 |
| Login Page | `http://localhost:3001/login` | — |
| Customer QR | `http://localhost:3001/table/1` | No login needed |

> Default credentials are created by `seed.py`. Change passwords after first login from Admin panel.

---

## Razorpay Setup (Online Payments)

1. Go to https://dashboard.razorpay.com and create a free account
2. Navigate to **Settings → API Keys → Generate Test Key**
3. Copy the **Key ID** (starts with `rzp_test_`) and **Key Secret**
4. Paste them in `backend/.env`:
   ```env
   RAZORPAY_KEY_ID=rzp_test_xxxxxxxxxxxx
   RAZORPAY_KEY_SECRET=xxxxxxxxxxxxxxxxxxxx
   ```
5. Restart the backend

> Use `rzp_test_` keys for testing. Switch to `rzp_live_` keys when going live.

---

## Quick Restart (After First Setup)

Every time you want to run the project, open **two terminals**:

**Terminal 1 — Backend:**
```cmd
cd hotel-pos\backend
venv\Scripts\activate
python run.py
```

**Terminal 2 — Frontend:**
```cmd
cd hotel-pos\frontend
npm start
```

---

## Project Structure

```
hotel-pos/
├── backend/
│   ├── app/
│   │   ├── models/         # Database models (User, Table, Order, Payment, etc.)
│   │   ├── routes/         # API blueprints
│   │   │   ├── auth.py     # Login / JWT
│   │   │   ├── menu.py     # Menu items & categories
│   │   │   ├── tables.py   # Tables & QR codes
│   │   │   ├── orders.py   # Order management
│   │   │   ├── kitchen.py  # Kitchen display
│   │   │   ├── billing.py  # Billing & Razorpay
│   │   │   └── admin.py    # Admin dashboard
│   │   └── __init__.py     # App factory & Socket.IO
│   ├── migrations/         # Database migrations
│   ├── config.py           # App configuration
│   ├── run.py              # Entry point
│   ├── seed.py             # Sample data seeder
│   └── requirements.txt    # Python dependencies
│
└── frontend/
    └── src/
        ├── api/            # Axios HTTP client
        ├── components/     # Shared UI components
        ├── hooks/          # Custom React hooks
        ├── i18n/           # Language translations
        ├── pages/
        │   ├── customer/   # QR menu, cart, order status
        │   ├── kitchen/    # Kitchen display board
        │   ├── billing/    # Billing & payment
        │   ├── waiter/     # Counter order placement
        │   └── admin/      # Dashboard, menu, tables, users
        ├── store/          # Redux state management
        └── utils/          # Socket.IO client config
```

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, Redux Toolkit, React Router v7 |
| Backend | Python 3, Flask 3.1 |
| Database | PostgreSQL 15 |
| Real-time | Socket.IO (Flask-SocketIO) |
| Auth | JWT (Flask-JWT-Extended) |
| Payments | Razorpay |
| PDF Receipts | ReportLab |
| QR Codes | qrcode[pil] |

---

## Common Issues & Fixes

| Error | Fix |
|---|---|
| `No module named 'pkg_resources'` | Run `pip install --upgrade setuptools` |
| `npm install` fails with ERESOLVE | Run `npm install --legacy-peer-deps` |
| `flask db upgrade` fails | Run `flask db init` then `flask db migrate` first |
| Customer sees "Failed to load menu" | Make sure `REACT_APP_API_URL` uses your machine's IP, not `localhost` |
| WebSocket connection failed | Restart backend; frontend will fall back to polling automatically |
| Razorpay "Payment gateway error" | Add real Razorpay keys in `backend/.env` and restart backend |
| `psycopg` connection error | Make sure PostgreSQL service is running and credentials in `.env` are correct |

---

## Notes

- Both backend and frontend terminals must stay open while using the system
- PostgreSQL must be running before starting the backend
- All devices (staff tablets, customer phones) must be on the **same Wi-Fi network**
- QR codes are auto-generated when tables are created from the Admin panel
- Receipts are generated as PDF and can be downloaded by customers after payment
