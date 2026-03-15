import os
import math
import json
from flask import Flask, render_template, request, jsonify, redirect, url_for
import pandas as pd

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "uploads")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # 2 MB limit

REQUIRED_PERCENTAGE = 75


def analyze_subject(name, held, attended):
    percentage = (attended / held * 100) if held > 0 else 0

    if percentage >= 90:
        risk = "Safe"
        color = "green"
    elif percentage >= 75:
        risk = "Moderate"
        color = "yellow"
    elif percentage >= 60:
        risk = "At Risk"
        color = "orange"
    else:
        risk = "Critical"
        color = "red"

    if percentage >= REQUIRED_PERCENTAGE:
        can_skip = math.floor((attended - REQUIRED_PERCENTAGE / 100 * held) / (REQUIRED_PERCENTAGE / 100))
        must_attend = 0
        status_msg = f"You can safely skip {can_skip} more class(es)."
    else:
        can_skip = 0
        must_attend = math.ceil((REQUIRED_PERCENTAGE / 100 * held - attended) / (1 - REQUIRED_PERCENTAGE / 100))
        status_msg = f"You must attend {must_attend} consecutive class(es) to reach 75%."

    strategies = []
    if risk == "Critical":
        strategies.append("Attend every remaining class without exception.")
        strategies.append("Talk to your professor about extra credit or makeup options.")
        strategies.append("Set daily reminders and prioritize this subject.")
    elif risk == "At Risk":
        strategies.append("Minimize skipping — only miss for genuine emergencies.")
        strategies.append("Pair up with a classmate for accountability.")
        strategies.append("Keep a streak tracker visible on your desk.")
    elif risk == "Moderate":
        strategies.append("Maintain a steady rhythm — avoid skipping back-to-back.")
        strategies.append("You have a small buffer; use it wisely for genuine needs.")
    else:
        strategies.append("Great job! Keep up the consistency.")
        strategies.append("Help peers who may be struggling with attendance.")

    return {
        "subject": name,
        "held": held,
        "attended": attended,
        "percentage": round(percentage, 1),
        "risk": risk,
        "color": color,
        "can_skip": can_skip,
        "must_attend": must_attend,
        "status_msg": status_msg,
        "strategies": strategies,
    }


def whatif(attended, held, future_attend, future_miss):
    new_attended = attended + future_attend
    new_held = held + future_attend + future_miss
    new_pct = (new_attended / new_held * 100) if new_held > 0 else 0
    return round(new_pct, 1)


def compute_summary(subjects):
    if not subjects:
        return {}
    total_held = sum(s["held"] for s in subjects)
    total_attended = sum(s["attended"] for s in subjects)
    overall_pct = round(total_attended / total_held * 100, 1) if total_held else 0
    safe_count = sum(1 for s in subjects if s["risk"] == "Safe")
    moderate_count = sum(1 for s in subjects if s["risk"] == "Moderate")
    at_risk_count = sum(1 for s in subjects if s["risk"] == "At Risk")
    critical_count = sum(1 for s in subjects if s["risk"] == "Critical")
    best = max(subjects, key=lambda s: s["percentage"])
    worst = min(subjects, key=lambda s: s["percentage"])
    return {
        "total_subjects": len(subjects),
        "total_held": total_held,
        "total_attended": total_attended,
        "overall_pct": overall_pct,
        "safe": safe_count,
        "moderate": moderate_count,
        "at_risk": at_risk_count,
        "critical": critical_count,
        "best_subject": best["subject"],
        "best_pct": best["percentage"],
        "worst_subject": worst["subject"],
        "worst_pct": worst["percentage"],
    }


# ── Routes ──────────────────────────────────────────────────────────────────


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    subjects = []

    if "csv_file" in request.files and request.files["csv_file"].filename:
        f = request.files["csv_file"]
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], f.filename)
        f.save(filepath)
        df = pd.read_csv(filepath)
        df.columns = [c.strip() for c in df.columns]
        for _, row in df.iterrows():
            subjects.append(
                analyze_subject(
                    str(row.iloc[0]).strip(),
                    int(row.iloc[1]),
                    int(row.iloc[2]),
                )
            )
    else:
        names = request.form.getlist("subject_name[]")
        helds = request.form.getlist("classes_held[]")
        attendeds = request.form.getlist("classes_attended[]")
        for name, held, attended in zip(names, helds, attendeds):
            if name.strip() and held and attended:
                subjects.append(analyze_subject(name.strip(), int(held), int(attended)))

    summary = compute_summary(subjects)
    return render_template("dashboard.html", subjects=subjects, summary=summary)


@app.route("/api/whatif", methods=["POST"])
def api_whatif():
    data = request.get_json()
    new_pct = whatif(
        int(data["attended"]),
        int(data["held"]),
        int(data["future_attend"]),
        int(data["future_miss"]),
    )
    meets = new_pct >= REQUIRED_PERCENTAGE
    return jsonify({"new_percentage": new_pct, "meets_requirement": meets})


@app.route("/sample")
def load_sample():
    csv_path = os.path.join(os.path.dirname(__file__), "data", "sample_attendance.csv")
    df = pd.read_csv(csv_path)
    df.columns = [c.strip() for c in df.columns]
    subjects = []
    for _, row in df.iterrows():
        subjects.append(
            analyze_subject(str(row.iloc[0]).strip(), int(row.iloc[1]), int(row.iloc[2]))
        )
    summary = compute_summary(subjects)
    return render_template("dashboard.html", subjects=subjects, summary=summary)


if __name__ == "__main__":
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    app.run(debug=True, port=5000)
