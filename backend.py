from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import sqlite3
import hashlib
from datetime import datetime

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")

# ---------------- STATIC ROUTES ----------------
@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse("static/favicon.ico")


@app.get("/")
def home():
    return FileResponse("login.html")


@app.get("/login.html")
def login_page():
    return FileResponse("login.html")


@app.get("/index.html")
def dashboard():
    return FileResponse("index.html")


@app.get("/history.html")
def history_page():
    return FileResponse("history.html")


@app.get("/reports.html")
def reports_page():
    return FileResponse("reports.html")


@app.get("/settings.html")
def settings_page():
    return FileResponse("settings.html")


# ---------------- DATABASE ----------------
def get_db():
    conn = sqlite3.connect("financebackend.db")
    conn.row_factory = sqlite3.Row
    return conn


def hash_password(password: str):
    return hashlib.sha256(password.encode()).hexdigest()


def create_table():
    conn = get_db()
    cursor = conn.cursor()

    # Users table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    # Transactions table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            type TEXT,
            description TEXT,
            date TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()


create_table()

# ---------------- MODELS ----------------
class RegisterUser(BaseModel):
    name: str
    email: str
    password: str


class LoginUser(BaseModel):
    email: str
    password: str


class Transaction(BaseModel):
    user_id: int
    amount: float
    type: str
    description: str
    date: str


class ChartRequest(BaseModel):
    user_id: int
    month: int
    year: int


# ---------------- AUTH ----------------
@app.post("/register")
def register(user: RegisterUser):
    conn = get_db()
    cursor = conn.cursor()

    # Check if email exists
    cursor.execute("SELECT * FROM users WHERE email=?", (user.email,))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed = hash_password(user.password)

    cursor.execute(
        "INSERT INTO users(name, email, password) VALUES(?, ?, ?)",
        (user.name, user.email, hashed)
    )

    conn.commit()
    conn.close()

    return {"message": "User registered successfully"}


@app.post("/login")
def login(user: LoginUser):
    conn = get_db()
    cursor = conn.cursor()

    hashed = hash_password(user.password)

    cursor.execute(
        "SELECT * FROM users WHERE email=? AND password=?",
        (user.email, hashed)
    )
    result = cursor.fetchone()
    conn.close()

    if result:
        return {
            "message": "Login successful",
            "user_id": result["id"],
            "name": result["name"]
        }
    else:
        raise HTTPException(status_code=401, detail="Invalid credentials")


# ---------------- TRANSACTIONS ----------------
@app.post("/add_transaction")
def add_transaction(txn: Transaction):
    if txn.type not in ["income", "expense"]:
        raise HTTPException(status_code=400, detail="Type must be income or expense")

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO transactions(user_id, amount, type, description, date)
        VALUES (?, ?, ?, ?, ?)
    """, (txn.user_id, txn.amount, txn.type, txn.description, txn.date))

    conn.commit()
    conn.close()

    return {"message": "Transaction added successfully"}


@app.get("/transactions/{user_id}")
def get_transactions(user_id: int):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC",
        (user_id,)
    )
    rows = cursor.fetchall()
    conn.close()

    return [dict(row) for row in rows]


# ---------------- SUMMARY ----------------
@app.get("/summary/{user_id}")
def get_summary(user_id: int):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT SUM(amount) FROM transactions WHERE user_id=? AND type='income'",
        (user_id,)
    )
    income = cursor.fetchone()[0] or 0

    cursor.execute(
        "SELECT SUM(amount) FROM transactions WHERE user_id=? AND type='expense'",
        (user_id,)
    )
    expenses = cursor.fetchone()[0] or 0

    balance = income - expenses
    conn.close()

    return {
        "income": income,
        "expenses": expenses,
        "balance": balance
    }


# ---------------- PIE CHART ----------------
@app.post("/pie_chart")
def pie_chart(req: ChartRequest):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT description, SUM(amount) as total
        FROM transactions
        WHERE user_id=?
        AND type='expense'
        AND strftime('%m', date)=?
        AND strftime('%Y', date)=?
        GROUP BY description
    """, (
        req.user_id,
        f"{req.month:02d}",
        str(req.year)
    ))

    rows = cursor.fetchall()
    conn.close()

    if not rows:
        raise HTTPException(status_code=404, detail="No data")

    categories = [row["description"] for row in rows]
    amounts = [row["total"] for row in rows]

    highest_index = amounts.index(max(amounts))
    insight = f"Your highest spending is on {categories[highest_index]} (₹{amounts[highest_index]})."

    return {
        "categories": categories,
        "amounts": amounts,
        "insight": insight
    }


# ---------------- AI INSIGHTS ----------------
@app.get("/ai_insights/{user_id}")
def ai_insights(user_id: int):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT description, SUM(amount) as total
        FROM transactions
        WHERE user_id=? AND type='expense'
        GROUP BY description
    """, (user_id,))
    rows = cursor.fetchall()

    cursor.execute(
        "SELECT SUM(amount) FROM transactions WHERE user_id=? AND type='income'",
        (user_id,)
    )
    income = cursor.fetchone()[0] or 0

    cursor.execute(
        "SELECT SUM(amount) FROM transactions WHERE user_id=? AND type='expense'",
        (user_id,)
    )
    expenses = cursor.fetchone()[0] or 0

    conn.close()

    if not rows:
        return {"insights": ["No spending data available."]}

    highest = max(rows, key=lambda r: r["total"])
    highest_cat = highest["description"]
    highest_amt = highest["total"]

    insights = [
        f"Your highest spending is on {highest_cat} (₹{highest_amt})."
    ]

    if income > 0:
        savings = income - expenses
        rate = int((savings / income) * 100)

        if rate > 40:
            insights.append(f"Great! You saved {rate}% of your income.")
        elif rate > 20:
            insights.append(f"Decent savings rate: {rate}%.")
        else:
            insights.append(f"Warning: You only saved {rate}% this month.")

    return {"insights": insights}


# ---------------- RESET ----------------
@app.post("/reset/{user_id}")
def reset_data(user_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM transactions WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()
    return {"status": "reset"}
# ---------------- COMPARE ----------------
@app.get("/compare/{user_id}")
def compare(user_id: int):
    conn = get_db()
    cursor = conn.cursor()

    today = datetime.today()
    current_month = today.month
    current_year = today.year

    if current_month == 1:
        prev_month = 12
        prev_year = current_year - 1
    else:
        prev_month = current_month - 1
        prev_year = current_year

    # Current month totals
    cursor.execute("""
        SELECT
            SUM(CASE WHEN type='income' THEN amount ELSE 0 END),
            SUM(CASE WHEN type='expense' THEN amount ELSE 0 END)
        FROM transactions
        WHERE user_id=? 
        AND strftime('%m', date)=?
        AND strftime('%Y', date)=?
    """, (user_id, f"{current_month:02d}", str(current_year)))

    curr_income, curr_expense = cursor.fetchone()
    curr_income = curr_income or 0
    curr_expense = curr_expense or 0
    curr_savings = curr_income - curr_expense

    # Previous month totals
    cursor.execute("""
        SELECT
            SUM(CASE WHEN type='income' THEN amount ELSE 0 END),
            SUM(CASE WHEN type='expense' THEN amount ELSE 0 END)
        FROM transactions
        WHERE user_id=? 
        AND strftime('%m', date)=?
        AND strftime('%Y', date)=?
    """, (user_id, f"{prev_month:02d}", str(prev_year)))

    prev_income, prev_expense = cursor.fetchone()
    prev_income = prev_income or 0
    prev_expense = prev_expense or 0
    prev_savings = prev_income - prev_expense

    conn.close()

    def percent_change(current, previous):
        if previous == 0:
            return "0%"
        change = ((current - previous) / previous) * 100
        sign = "+" if change >= 0 else ""
        return f"{sign}{int(change)}%"

    return {
        "income_change": percent_change(curr_income, prev_income),
        "expense_change": percent_change(curr_expense, prev_expense),
        "savings_change": percent_change(curr_savings, prev_savings)
    }
