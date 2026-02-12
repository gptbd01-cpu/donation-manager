from flask import Flask, render_template, request, redirect, url_for
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
import uuid
import requests
import os

app = Flask(__name__)

# Scheduler
scheduler = BackgroundScheduler()
scheduler.start()

# 🔗 Your Google Apps Script URL
GOOGLE_SCRIPT_URL = "https://script.google.com/macros/s/AKfycbyL7lJ_7Go6VILhjgkRKUpW-oWmeanVCnNapSPnn5NFevotCzNr2bFkKM871lUydN_heg/exec"

# In-memory storage (next step we upgrade to database)
donors = {}

# Send data to Google Sheet
def send_to_google_sheet(data):
    try:
        requests.post(GOOGLE_SCRIPT_URL, json=data)
    except Exception as e:
        print("Sheet sync error:", e)

# 24-hour reminder function
def send_reminder(customer_name, donor_name):
    print(f"🚨 Donation Ready: Send pass to {customer_name} from {donor_name}")

@app.route("/")
def index():
    return render_template("index.html", donors=donors)

@app.route("/add_donor", methods=["POST"])
def add_donor():
    donor_name = request.form["donor_name"]
    donor_id = str(uuid.uuid4())

    donors[donor_id] = {
        "name": donor_name,
        "customers": [],
        "minimized": False
    }

    return redirect(url_for("index"))

@app.route("/edit_donor/<donor_id>", methods=["POST"])
def edit_donor(donor_id):
    new_name = request.form["new_name"]
    old_name = donors[donor_id]["name"]

    donors[donor_id]["name"] = new_name

    send_to_google_sheet({
        "action": "rename_donor",
        "old_name": old_name,
        "new_name": new_name
    })

    return redirect(url_for("index"))

@app.route("/delete_donor/<donor_id>")
def delete_donor(donor_id):
    donor_name = donors[donor_id]["name"]

    send_to_google_sheet({
        "action": "delete_donor",
        "donor": donor_name
    })

    donors.pop(donor_id)

    return redirect(url_for("index"))

@app.route("/add_customer/<donor_id>", methods=["POST"])
def add_customer(donor_id):

    if len(donors[donor_id]["customers"]) >= 8:
        return redirect(url_for("index"))

    customer_name = request.form["customer_name"]

    # Prevent duplicates
    for c in donors[donor_id]["customers"]:
        if c["name"].lower() == customer_name.lower():
            return redirect(url_for("index"))

    time_added = datetime.now()
    formatted_time = time_added.strftime("%Y-%m-%d %H:%M:%S")

    # 24 hour timer
    notify_time = time_added + timedelta(hours=24)

    scheduler.add_job(
        send_reminder,
        'date',
        run_date=notify_time,
        args=[customer_name, donors[donor_id]["name"]]
    )

    donors[donor_id]["customers"].append({
        "id": str(uuid.uuid4()),
        "name": customer_name,
        "time": formatted_time,
        "status": "Pending"
    })

    send_to_google_sheet({
        "action": "add",
        "donor": donors[donor_id]["name"],
        "customer": customer_name,
        "time": formatted_time,
        "status": "Pending"
    })

    return redirect(url_for("index"))

@app.route("/complete_customer/<donor_id>/<customer_id>")
def complete_customer(donor_id, customer_id):
    for c in donors[donor_id]["customers"]:
        if c["id"] == customer_id:
            c["status"] = "Completed"

            send_to_google_sheet({
                "action": "update",
                "customer": c["name"],
                "status": "Completed"
            })

    return redirect(url_for("index"))

@app.route("/delete_customer/<donor_id>/<customer_id>")
def delete_customer(donor_id, customer_id):
    customer_name = ""

    for c in donors[donor_id]["customers"]:
        if c["id"] == customer_id:
            customer_name = c["name"]

    donors[donor_id]["customers"] = [
        c for c in donors[donor_id]["customers"]
        if c["id"] != customer_id
    ]

    send_to_google_sheet({
        "action": "delete",
        "customer": customer_name
    })

    return redirect(url_for("index"))

# Important for Render hosting
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
