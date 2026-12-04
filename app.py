import tempfile
import os
import uuid
import math
                
from pathlib import Path
from datetime import date, datetime, timedelta

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash
)

from flask_sqlalchemy import SQLAlchemy

from flask_login import (
    LoginManager, UserMixin, login_user,
    login_required, logout_user, current_user
)

from werkzeug.security import (
    generate_password_hash, check_password_hash
)

from werkzeug.utils import secure_filename

from sqlalchemy import inspect, text

from services.report_scanner import scan_report
from services.thyroid_analyzer import analyze_thyroid


# =====================================================
# APP CONFIGURATION
# =====================================================

app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    "thyrocare-development-key-change-before-deployment"
)

database_url = os.environ.get(
    "DATABASE_URL",
    "sqlite:///thyrocare.db"
)

if database_url.startswith("postgres://"):
    database_url = database_url.replace(
        "postgres://",
        "postgresql://",
        1
    )

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

db = SQLAlchemy(app)


# =====================================================
# LOGIN CONFIGURATION
# =====================================================

login_manager = LoginManager()

login_manager.init_app(app)

login_manager.login_view = "login"

login_manager.login_message = "Please login to access ThyroCare."


# =====================================================
# FILE UPLOAD CONFIGURATION
# =====================================================

ALLOWED_EXTENSIONS = {
    "pdf", "png", "jpg", "jpeg", "bmp", "tiff"
}


# =====================================================
# USER MODEL
# =====================================================

class Patient(UserMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(
        db.String(100),
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(255),
        nullable=False
    )


# =====================================================
# THYROID REPORT MODEL
# =====================================================

class ThyroidReport(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("patient.id"),
        nullable=True,
        index=True
    )

    report_date = db.Column(
        db.String(20),
        nullable=False
    )

    tsh = db.Column(db.Float)
    t3 = db.Column(db.Float)
    t4 = db.Column(db.Float)

    tsh_unit = db.Column(db.String(40))
    t3_unit = db.Column(db.String(40))
    t4_unit = db.Column(db.String(40))

    tsh_range = db.Column(db.String(60))
    t3_range = db.Column(db.String(60))
    t4_range = db.Column(db.String(60))

    raw_text = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


# =====================================================
# HEALTH PROFILE MODEL
# =====================================================

class HealthProfile(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("patient.id"),
        nullable=True,
        index=True
    )

    name = db.Column(db.String(100))
    age = db.Column(db.Integer)
    gender = db.Column(db.String(30))

    diet_preference = db.Column(db.String(30))

    health_conditions = db.Column(db.Text)
    allergies = db.Column(db.Text)
    medications = db.Column(db.Text)

    activity_level = db.Column(db.String(30))

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )


# =====================================================
# DOCTOR APPOINTMENT MODEL
# =====================================================

class DoctorAppointment(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("patient.id"),
        nullable=False,
        index=True
    )

    doctor_name = db.Column(db.String(120))

    last_visit_date = db.Column(
        db.Date,
        nullable=False
    )

    followup_interval_days = db.Column(
        db.Integer,
        nullable=False
    )

    next_visit_date = db.Column(
        db.Date,
        nullable=False
    )

    notes = db.Column(db.Text)

    status = db.Column(
        db.String(20),
        default="Upcoming"
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


# =====================================================
# USER LOADER
# =====================================================

@login_manager.user_loader
def load_user(user_id):

    try:
        return db.session.get(
            Patient,
            int(user_id)
        )

    except (ValueError, TypeError):
        return None


# =====================================================
# DATABASE INITIALIZATION
# =====================================================

def initialize_database():

    db.create_all()

    migrations = {
        "thyroid_report": """
            ALTER TABLE thyroid_report
            ADD COLUMN user_id INTEGER REFERENCES patient(id)
        """,

        "health_profile": """
            ALTER TABLE health_profile
            ADD COLUMN user_id INTEGER REFERENCES patient(id)
        """
    }

    inspector = inspect(db.engine)

    existing_tables = inspector.get_table_names()

    for table_name, migration_sql in migrations.items():

        if table_name not in existing_tables:
            continue

        columns = [
            column["name"]
            for column in inspect(db.engine).get_columns(table_name)
        ]

        if "user_id" not in columns:

            db.session.execute(
                text(migration_sql)
            )

            db.session.commit()

    # Existing unassigned records are intentionally
    # NOT assigned to any user automatically.


# =====================================================
# HELPER FUNCTIONS
# =====================================================

def allowed_file(filename):

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


def get_user_profile():

    return HealthProfile.query.filter_by(
        user_id=current_user.id
    ).order_by(
        HealthProfile.id.desc()
    ).first()


def get_user_reports():

    return ThyroidReport.query.filter_by(
        user_id=current_user.id
    )


def get_user_appointments():

    return DoctorAppointment.query.filter_by(
        user_id=current_user.id
    )


def get_report_trends():

    reports = get_user_reports().order_by(
        ThyroidReport.report_date.asc(),
        ThyroidReport.id.asc()
    ).all()

    trends = {}

    for test in ["tsh", "t3", "t4"]:

        values = []

        for report in reports:

            value = getattr(report, test)

            if value is not None:
                values.append(float(value))

        if len(values) >= 2:

            first_value = values[0]
            latest_value = values[-1]

            difference = latest_value - first_value

            if difference > 0:
                direction = "Increased"

            elif difference < 0:
                direction = "Decreased"

            else:
                direction = "Unchanged"

            trends[test] = {
                "first": round(first_value, 2),
                "latest": round(latest_value, 2),
                "difference": round(difference, 2),
                "direction": direction
            }

        else:
            trends[test] = None

    return reports, trends


def safe_float(value):

    try:

        if value is None:
            return None

        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (ValueError, TypeError):
        return None


# =====================================================
# REGISTER
# =====================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":

        name = request.form.get(
            "name", ""
        ).strip()

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get(
            "password", ""
        )

        if not name or not email or not password:

            flash(
                "Please fill all fields.",
                "error"
            )

            return redirect(url_for("register"))

        if len(password) < 8:

            flash(
                "Password must contain at least 8 characters.",
                "error"
            )

            return redirect(url_for("register"))

        if Patient.query.filter_by(email=email).first():

            flash(
                "This email is already registered. Please login.",
                "error"
            )

            return redirect(url_for("login"))

        try:

            user = Patient(
                name=name,
                email=email,
                password=generate_password_hash(password)
            )

            db.session.add(user)

            db.session.commit()

            login_user(user)

            flash(
                "Account created successfully!",
                "success"
            )

            return redirect(url_for("home"))

        except Exception as e:

    db.session.rollback()

    app.logger.exception("REGISTRATION ERROR")

    flash(
        f"Registration failed: {str(e)}",
        "error"
    )

    return render_template("register.html")


# =====================================================
# LOGIN
# =====================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get(
            "password", ""
        )

        user = Patient.query.filter_by(
            email=email
        ).first()

        password_valid = False

        if user:

            try:

                password_valid = check_password_hash(
                    user.password,
                    password
                )

            except (ValueError, TypeError):

                password_valid = (
                    user.password == password
                )

            if password_valid and not user.password.startswith(
                ("pbkdf2:", "scrypt:")
            ):

                user.password = generate_password_hash(
                    password
                )

                db.session.commit()

        if not user or not password_valid:

            flash(
                "Invalid email or password.",
                "error"
            )

            return redirect(url_for("login"))

        login_user(user)

        flash(
            "Welcome back to ThyroCare!",
            "success"
        )

        return redirect(url_for("home"))

    return render_template("login.html")


# =====================================================
# LOGOUT
# =====================================================

@app.route("/logout")
@login_required
def logout():

    logout_user()

    flash(
        "You have been logged out.",
        "success"
    )

    return redirect(url_for("login"))


# =====================================================
# DASHBOARD
# =====================================================

@app.route("/")
@login_required
def home():

    report_count = get_user_reports().count()

    latest_report = get_user_reports().order_by(
        ThyroidReport.report_date.desc(),
        ThyroidReport.id.desc()
    ).first()

    health_profile = get_user_profile()

    profile_fields = [

        health_profile.name if health_profile else None,
        health_profile.age if health_profile else None,
        health_profile.gender if health_profile else None,
        health_profile.diet_preference if health_profile else None,
        health_profile.activity_level if health_profile else None

    ]

    completed_fields = sum(
        1 for field in profile_fields
        if field is not None and str(field).strip() != ""
    )

    profile_completion = round(
        completed_fields / len(profile_fields) * 100
    )

    profile_status = (

        "Complete" if profile_completion == 100

        else "In Progress" if profile_completion > 0

        else "Not Started"

    )

    next_appointment = get_user_appointments().filter(
        DoctorAppointment.status == "Upcoming",
        DoctorAppointment.next_visit_date >= date.today()
    ).order_by(
        DoctorAppointment.next_visit_date.asc()
    ).first()

    return render_template(
        "index.html",
        report_count=report_count,
        latest_report=latest_report,
        health_profile=health_profile,
        profile_completion=profile_completion,
        profile_status=profile_status,
        next_appointment=next_appointment
    )


# =====================================================
# HEALTH CHECK
# =====================================================

@app.route("/health")
def health():

    return {
        "status": "ThyroCare AI is running"
    }


# =====================================================
# REPORT SCANNER
# =====================================================

@app.route("/scanner", methods=["GET", "POST"])
@login_required
def scanner():

    result = None
    analysis = None
    error = None

    if request.method == "POST":

        uploaded_file = request.files.get("report")

        if not uploaded_file or uploaded_file.filename == "":

            error = "Please select a report first."

        elif not allowed_file(uploaded_file.filename):

            error = "Please upload a PDF or supported image file."

        else:

            original_name = secure_filename(
                uploaded_file.filename
            )

            extension = Path(original_name).suffix.lower()

            try:

                # Vercel writable temporary storage
                with tempfile.TemporaryDirectory() as temp_dir:

                    file_path = Path(temp_dir) / (
                        f"{uuid.uuid4().hex}{extension}"
                    )

                    uploaded_file.save(str(file_path))

                    result = scan_report(
                        str(file_path)
                    )

                    analysis = analyze_thyroid(
                        result["extracted_values"],
                        result["raw_text"]
                    )

            except Exception as error_exception:

                app.logger.exception(
                    "Thyroid report scanning failed"
                )

                error = (
                    f"Could not read report: {error_exception}"
                )

    return render_template(
        "scanner.html",
        result=result,
        analysis=analysis,
        error=error,
        today=date.today().isoformat()
    )


# =====================================================
# SAVE REPORT
# =====================================================

@app.route("/save-report", methods=["POST"])
@login_required
def save_report():

    try:

        report_date = request.form.get(
            "report_date", ""
        ).strip()

        if not report_date:
            report_date = date.today().isoformat()

        parsed_date = date.fromisoformat(report_date)

        if parsed_date > date.today():
            raise ValueError("Report date cannot be in the future.")

        report = ThyroidReport(

            user_id=current_user.id,

            report_date=report_date,

            tsh=safe_float(
                request.form.get("tsh")
            ),

            t3=safe_float(
                request.form.get("t3")
            ),

            t4=safe_float(
                request.form.get("t4")
            ),

            tsh_unit=request.form.get(
                "tsh_unit", ""
            ).strip(),

            t3_unit=request.form.get(
                "t3_unit", ""
            ).strip(),

            t4_unit=request.form.get(
                "t4_unit", ""
            ).strip(),

            tsh_range=request.form.get(
                "tsh_range", ""
            ).strip(),

            t3_range=request.form.get(
                "t3_range", ""
            ).strip(),

            t4_range=request.form.get(
                "t4_range", ""
            ).strip(),

            raw_text=request.form.get(
                "raw_text", ""
            )

        )

        if (
            report.tsh is None
            and report.t3 is None
            and report.t4 is None
        ):

            flash(
                "No valid thyroid values were entered. Please verify the report.",
                "error"
            )

            return redirect(url_for("scanner"))

        db.session.add(report)

        db.session.commit()

        flash(
            "Your verified report has been saved successfully!",
            "success"
        )

        return redirect(url_for("history"))

    except (ValueError, TypeError) as error:

        db.session.rollback()

        flash(
            str(error) or "Please enter valid numeric values and report date.",
            "error"
        )

        return redirect(url_for("scanner"))

    except Exception:

        db.session.rollback()

        flash(
            "Report could not be saved. Please try again.",
            "error"
        )

        return redirect(url_for("scanner"))


# =====================================================
# HEALTH PROFILE
# =====================================================

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():

    health_profile = get_user_profile()

    if request.method == "POST":

        try:

            name = request.form.get(
                "name", ""
            ).strip()

            age_text = request.form.get(
                "age", ""
            ).strip()

            age = int(age_text) if age_text else None

            if age is not None and not 1 <= age <= 120:

                raise ValueError(
                    "Please enter a valid age."
                )

            if not name:

                raise ValueError(
                    "Please enter your name."
                )

            if health_profile is None:

                health_profile = HealthProfile(
                    user_id=current_user.id
                )

            health_profile.name = name
            health_profile.age = age

            health_profile.gender = request.form.get(
                "gender", ""
            )

            health_profile.diet_preference = request.form.get(
                "diet_preference", ""
            )

            health_profile.health_conditions = request.form.get(
                "health_conditions", ""
            ).strip()

            health_profile.allergies = request.form.get(
                "allergies", ""
            ).strip()

            health_profile.medications = request.form.get(
                "medications", ""
            ).strip()

            health_profile.activity_level = request.form.get(
                "activity_level", ""
            )

            db.session.add(health_profile)

            db.session.commit()

            flash(
                "Health profile saved successfully!",
                "success"
            )

            return redirect(url_for("profile"))

        except (ValueError, TypeError) as error:

            db.session.rollback()

            flash(str(error), "error")

        except Exception:

            db.session.rollback()

            flash(
                "Profile could not be saved. Please try again.",
                "error"
            )

    return render_template(
        "profile.html",
        profile=health_profile
    )


# =====================================================
# DIET PLANNER
# =====================================================

@app.route("/diet")
@login_required
def diet():

    health_profile = get_user_profile()

    return render_template(
        "diet.html",
        profile=health_profile
    )


# =====================================================
# WELLNESS STUDIO
# =====================================================

@app.route("/wellness")
@login_required
def wellness():

    health_profile = get_user_profile()

    activities = [

        {
            "name": "Gentle Morning Stretch",
            "category": "Exercise",
            "level": "Beginner",
            "duration": "5-10 minutes",
            "description": "Gentle movements to improve everyday mobility.",
            "steps": [
                "Stand or sit comfortably.",
                "Gently roll your shoulders.",
                "Stretch your arms without forcing the movement.",
                "Move slowly and breathe normally."
            ],
            "precautions": "Stop if you feel pain, dizziness or unusual discomfort.",
            "video_url": None
        },

        {
            "name": "Comfortable Walking",
            "category": "Exercise",
            "level": "Beginner",
            "duration": "10-20 minutes",
            "description": "A simple low-impact activity for general fitness.",
            "steps": [
                "Choose a safe, comfortable walking area.",
                "Start at a relaxed pace.",
                "Keep a comfortable posture.",
                "Slow down before stopping."
            ],
            "precautions": "Adjust duration to your fitness and medical limitations.",
            "video_url": None
        },

        {
            "name": "Seated Breathing Practice",
            "category": "Yoga",
            "level": "Beginner",
            "duration": "3-5 minutes",
            "description": "A gentle breathing and relaxation activity.",
            "steps": [
                "Sit comfortably with back supported.",
                "Breathe gently and naturally.",
                "Relax your shoulders.",
                "Continue without holding your breath."
            ],
            "precautions": "Do not force deep breathing or hold your breath.",
            "video_url": None
        },

        {
            "name": "Cat-Cow Stretch",
            "category": "Yoga",
            "level": "Beginner",
            "duration": "3-5 minutes",
            "description": "A gentle movement for spinal mobility.",
            "steps": [
                "Begin on your hands and knees, if comfortable.",
                "Gently round your back.",
                "Return to a neutral position.",
                "Move slowly within a comfortable range."
            ],
            "precautions": "Avoid if this position causes wrist, knee or back pain.",
            "video_url": None
        },

        {
            "name": "Gentle Seated Yoga",
            "category": "Yoga",
            "level": "Beginner",
            "duration": "5-10 minutes",
            "description": "Simple seated movements for people who prefer supported activity.",
            "steps": [
                "Sit on a stable chair.",
                "Keep both feet supported.",
                "Gently stretch your arms.",
                "Relax and return to a comfortable position."
            ],
            "precautions": "Use a stable chair and avoid movements that cause pain.",
            "video_url": None
        }

    ]

    activity_level = (

        health_profile.activity_level.lower()

        if health_profile and health_profile.activity_level

        else "not specified"

    )

    return render_template(
        "wellness.html",
        profile=health_profile,
        activities=activities,
        activity_level=activity_level
    )


# =====================================================
# HEALTH HISTORY
# =====================================================

@app.route("/history")
@login_required
def history():

    reports = get_user_reports().order_by(
        ThyroidReport.report_date.desc(),
        ThyroidReport.id.desc()
    ).all()

    chronological_reports = get_user_reports().order_by(
        ThyroidReport.report_date.asc(),
        ThyroidReport.id.asc()
    ).all()

    latest_report = (
        chronological_reports[-1]
        if chronological_reports
        else None
    )

    previous_report = (
        chronological_reports[-2]
        if len(chronological_reports) >= 2
        else None
    )

    comparison = {}

    if latest_report and previous_report:

        for test in ["tsh", "t3", "t4"]:

            current_value = getattr(
                latest_report, test
            )

            previous_value = getattr(
                previous_report, test
            )

            if (
                current_value is not None
                and previous_value is not None
            ):

                difference = round(
                    current_value - previous_value,
                    4
                )

                comparison[test] = {
                    "current": current_value,
                    "previous": previous_value,
                    "difference": difference,
                    "change": (
                        "Increased" if difference > 0
                        else "Decreased" if difference < 0
                        else "Unchanged"
                    ),
                    "available": True
                }

            else:

                comparison[test] = {
                    "current": current_value,
                    "previous": previous_value,
                    "available": False
                }

    chart_labels = [
        report.report_date
        for report in chronological_reports
    ]

    chart_data = {

        "tsh": [
            report.tsh
            for report in chronological_reports
        ],

        "t3": [
            report.t3
            for report in chronological_reports
        ],

        "t4": [
            report.t4
            for report in chronological_reports
        ]

    }

    return render_template(
        "history.html",
        reports=reports,
        latest_report=latest_report,
        previous_report=previous_report,
        comparison=comparison,
        chart_labels=chart_labels,
        chart_data=chart_data
    )


# =====================================================
# DOCTOR APPOINTMENTS
# =====================================================

@app.route("/appointments", methods=["GET", "POST"])
@login_required
def appointments():

    if request.method == "POST":

        try:

            doctor_name = request.form.get(
                "doctor_name", ""
            ).strip()

            last_visit_text = request.form.get(
                "last_visit_date", ""
            ).strip()

            interval_text = request.form.get(
                "followup_interval_days", ""
            ).strip()

            notes = request.form.get(
                "notes", ""
            ).strip()

            if not last_visit_text or not interval_text:

                raise ValueError(
                    "Enter last visit date and follow-up interval."
                )

            last_visit = date.fromisoformat(
                last_visit_text
            )

            interval = int(interval_text)

            if interval < 1 or interval > 3650:

                raise ValueError(
                    "Enter a valid follow-up interval between 1 and 3650 days."
                )

            if last_visit > date.today():

                raise ValueError(
                    "Last visit date cannot be in the future."
                )

            next_visit = last_visit + timedelta(
                days=interval
            )

            appointment = DoctorAppointment(

                user_id=current_user.id,

                doctor_name=doctor_name,

                last_visit_date=last_visit,

                followup_interval_days=interval,

                next_visit_date=next_visit,

                notes=notes,

                status="Upcoming"

            )

            db.session.add(appointment)

            db.session.commit()

            flash(
                "Appointment schedule saved successfully!",
                "success"
            )

            return redirect(
                url_for("appointments")
            )

        except (ValueError, TypeError) as error:

            db.session.rollback()

            flash(str(error), "error")

            return redirect(
                url_for("appointments")
            )

        except Exception:

            db.session.rollback()

            flash(
                "Appointment could not be saved. Please try again.",
                "error"
            )

            return redirect(
                url_for("appointments")
            )

    appointment_list = get_user_appointments().order_by(
        DoctorAppointment.next_visit_date.asc()
    ).all()

    upcoming = [
        item for item in appointment_list
        if item.status == "Upcoming"
        and item.next_visit_date >= date.today()
    ]

    overdue = [
        item for item in appointment_list
        if item.status == "Upcoming"
        and item.next_visit_date < date.today()
    ]

    completed = [
        item for item in appointment_list
        if item.status == "Completed"
    ]

    return render_template(
        "appointment.html",
        appointments=appointment_list,
        upcoming=upcoming,
        overdue=overdue,
        completed=completed,
        today=date.today().isoformat()
    )


# =====================================================
# COMPLETE APPOINTMENT
# =====================================================

@app.route(
    "/appointment/complete/<int:appointment_id>",
    methods=["POST"]
)
@login_required
def complete_appointment(appointment_id):

    appointment = DoctorAppointment.query.filter_by(
        id=appointment_id,
        user_id=current_user.id
    ).first_or_404()

    appointment.status = "Completed"

    db.session.commit()

    flash(
        "Appointment marked as completed.",
        "success"
    )

    return redirect(
        url_for("appointments")
    )


# =====================================================
# DELETE APPOINTMENT
# =====================================================

@app.route(
    "/appointment/delete/<int:appointment_id>",
    methods=["POST"]
)
@login_required
def delete_appointment(appointment_id):

    appointment = DoctorAppointment.query.filter_by(
        id=appointment_id,
        user_id=current_user.id
    ).first_or_404()

    db.session.delete(appointment)

    db.session.commit()

    flash(
        "Appointment deleted.",
        "success"
    )

    return redirect(
        url_for("appointments")
    )


# =====================================================
# HEALTH ANALYTICS
# =====================================================

@app.route("/analytics")
@login_required
def analytics():

    reports, trends = get_report_trends()

    chart_labels = [
        report.report_date
        for report in reports
    ]

    chart_data = {

        "tsh": [
            safe_float(report.tsh)
            for report in reports
        ],

        "t3": [
            safe_float(report.t3)
            for report in reports
        ],

        "t4": [
            safe_float(report.t4)
            for report in reports
        ]

    }

    latest_report = (
        reports[-1]
        if reports
        else None
    )

    previous_report = (
        reports[-2]
        if len(reports) >= 2
        else None
    )

    appointment_list = get_user_appointments().order_by(
        DoctorAppointment.next_visit_date.asc()
    ).all()

    return render_template(
        "analytics.html",
        reports=reports,
        trends=trends,
        chart_labels=chart_labels,
        chart_data=chart_data,
        latest_report=latest_report,
        previous_report=previous_report,
        appointments=appointment_list
    )


# =====================================================
# FILE SIZE ERROR
# =====================================================

@app.errorhandler(413)
def file_too_large(error):

    flash(
        "File is too large. Maximum upload size is 10 MB.",
        "error"
    )

    return redirect(
        url_for("scanner")
    )


# =====================================================
# DATABASE STARTUP
# =====================================================

with app.app_context():

    initialize_database()


# =====================================================
# RUN APPLICATION
# =====================================================

if __name__ == "__main__":

    app.run(debug=True)
