"""LabDrop - English Laboratory Submission Management System."""

import hashlib
import io
import os
import re
import uuid
import zipfile
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import Flask, abort, current_app, flash, redirect, render_template, request, send_file, session, url_for
from flask_migrate import Migrate
from flask_wtf import CSRFProtect
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import Config
from models import (
    ActivityLog,
    Admin,
    AdminAnnouncements,
    AppSettings,
    Faculty,
    FacultyNotes,
    Group,
    GroupMembers,
    Student,
    Submissions,
    db,
    utcnow,
)

ALLOWED_EXTENSIONS = {"pdf", "doc", "docx", "zip", "txt"}
MAX_FILE_SIZE = 20 * 1024 * 1024
SHARED_PASSWORD_KEY = "shared_admin_password_hash"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def hash_dob(dob: str) -> str:
    """Hash the date of birth before storing / comparing."""
    return hashlib.sha256((dob or "").strip().lower().encode("utf-8")).hexdigest()


def sanitize_name(name: str) -> str:
    """Convert a display name into a safe folder segment."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (name or "").strip())
    cleaned = cleaned.strip("_")
    return cleaned[:40]


def get_shared_password_hash() -> str:
    setting = AppSettings.query.filter_by(setting_key=SHARED_PASSWORD_KEY).first()
    return setting.setting_value if setting else None


def set_shared_password_hash(password_hash: str) -> None:
    setting = AppSettings.query.filter_by(setting_key=SHARED_PASSWORD_KEY).first()
    if setting:
        setting.setting_value = password_hash
        setting.updated_at = utcnow()
    else:
        db.session.add(
            AppSettings(
                setting_key=SHARED_PASSWORD_KEY,
                setting_value=password_hash,
                updated_at=utcnow(),
            )
        )
    db.session.commit()


def log_activity(action: str, details: str = "", user_id=None, user_role=None) -> None:
    db.session.add(
        ActivityLog(actor_id=user_id, actor_role=user_role, action=action, details=details)
    )
    db.session.commit()


def current_user():
    """Return the logged in user model instance or None."""
    user_type = session.get("user_type")
    user_id = session.get("user_id")
    if not user_type or not user_id:
        return None
    if user_type == "student":
        return db.session.get(Student, int(user_id))
    if user_type == "faculty":
        return db.session.get(Faculty, int(user_id))
    if user_type == "admin":
        return db.session.get(Admin, int(user_id))
    return None


def current_student():
    user = current_user()
    if user is None or user.is_active is not True:
        return None
    return user


def current_faculty():
    user = current_user()
    if user is None or user.is_active is not True:
        return None
    return user


def current_admin():
    user = current_user()
    if user is None or user.is_active is not True:
        return None
    return user


def login_user(user_type: str, user_id: int) -> None:
    session.clear()
    session["user_type"] = user_type
    session["user_id"] = str(user_id)
    session["login_at"] = utcnow().isoformat()


def logout_user() -> None:
    session.clear()
    session.pop("user_type", None)
    session.pop("user_id", None)


def home_for(user_type: str) -> str:
    if user_type == "student":
        return "student_dashboard"
    if user_type == "faculty":
        return "faculty_dashboard"
    if user_type == "admin":
        return "admin_dashboard"
    return "login"


def role_required(role: str):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None:
                flash("Please log in to continue.", "error")
                return redirect("/login")
            if session.get("user_type") != role or user.is_active is not True:
                flash("You do not have permission to access this page.", "error")
                return redirect(url_for("home"))
            return f(*args, **kwargs)

        return wrapper

    return decorator


def get_stats() -> dict:
    return {
        "students": Student.query.count(),
        "faculty": Faculty.query.count(),
        "groups": Group.query.count(),
        "submissions": Submissions.query.count(),
        "admins": Admin.query.count(),
    }


def safe_upload_path(relative_path: str):
    base = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    full = (base / (relative_path or "")).resolve()
    try:
        full.relative_to(base)
    except ValueError:
        return None
    if not full.is_file():
        return None
    return full


# --------------------------------------------------------------------------- #
# Application factory
# --------------------------------------------------------------------------- #
def create_app(config_overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    db.init_app(app)
    Migrate(app, db, directory=os.path.join(app.root_path, "migrations"))
    CSRFProtect(app)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    @app.context_processor
    def inject_user():
        user = current_user()
        return {
            "current_user": user,
            "current_user_type": session.get("user_type"),
        }

    @app.before_request
    def clear_invalid_session():
        """Drop sessions whose user was deleted or deactivated."""
        if request.endpoint == "static" or not session.get("user_type"):
            return
        user = current_user()
        if user is None or user.is_active is not True:
            session.clear()
            flash("Your session is no longer valid. Please sign in again.", "error")

    @app.errorhandler(404)
    def not_found(e):
        return render_template("404.html", message="The page you are looking for does not exist."), 404

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("403.html", message="You do not have permission to access this page."), 403

    @app.errorhandler(413)
    def payload_too_large(e):
        return (
            render_template(
                "413.html",
                message="The uploaded file is too large. The maximum allowed size is 20 MB.",
            ),
            413,
        )

    @app.route("/")
    def home():
        user = current_user()
        if user is None:
            return redirect("/login")
        if session.get("user_type") == "student":
            return redirect(url_for("student_dashboard"))
        if session.get("user_type") == "faculty":
            return redirect(url_for("faculty_dashboard"))
        if session.get("user_type") == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect("/login")

    # ------------------------------------------------------------------ #
    # Authentication
    # ------------------------------------------------------------------ #
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if session.get("user_type") is not None:
            return redirect(url_for(home_for(session["user_type"])))

        if request.method == "POST":
            role = (request.form.get("role") or "student").strip().lower()
            identifier = (request.form.get("identifier") or "").strip()
            password = request.form.get("password") or ""
            error = None

            if role == "student":
                student = Student.query.filter_by(roll_number=identifier.upper()).first()
                if student is None or student.is_active is not True:
                    error = "Invalid roll number or inactive student account."
                elif student.date_of_birth_hash != hash_dob(password):
                    error = "Invalid roll number or date of birth."
                else:
                    login_user("student", student.id)
                    log_activity("student_login", f"Student {student.roll_number} logged in.", student.id, "student")
                    flash("Welcome back!", "success")
                    return redirect(url_for("student_dashboard"))

            elif role == "faculty":
                faculty = Faculty.query.filter_by(faculty_name=identifier).first()
                shared_hash = get_shared_password_hash()
                if faculty is None or faculty.is_active is not True:
                    error = "Invalid faculty name or inactive faculty account."
                elif shared_hash is None or not check_password_hash(shared_hash, password):
                    error = "Invalid shared admin password."
                else:
                    login_user("faculty", faculty.id)
                    log_activity("faculty_login", f"Faculty {faculty.faculty_name} logged in.", faculty.id, "faculty")
                    flash("Welcome back!", "success")
                    return redirect(url_for("faculty_dashboard"))

            elif role == "admin":
                admin_user = Admin.query.filter_by(email=identifier.lower()).first()
                if admin_user is None or admin_user.is_active is not True:
                    error = "Invalid admin email or inactive account."
                elif not check_password_hash(admin_user.password_hash, password):
                    error = "Invalid admin password."
                else:
                    login_user("admin", admin_user.id)
                    log_activity("admin_login", f"Admin {admin_user.email} logged in.", admin_user.id, "admin")
                    flash("Welcome back!", "success")
                    return redirect(url_for("admin_dashboard"))

            if error:
                flash(error, "error")

        return render_template("login.html")

    @app.route("/logout")
    def logout():
        user = current_user()
        if user is not None:
            log_activity("logout", f"User {user.id} logged out.", user.id, session.get("user_type"))
        logout_user()
        flash("You have been logged out successfully.", "success")
        return redirect("/login")

    # ------------------------------------------------------------------ #
    # Student registration
    # ------------------------------------------------------------------ #
    @app.route("/register/student", methods=["GET", "POST"])
    def register_student():
        error = None
        if request.method == "POST":
            roll_number = (request.form.get("roll_number") or "").strip().upper()
            full_name = (request.form.get("full_name") or "").strip()
            dob = (request.form.get("dob") or "").strip()

            if not roll_number or not re.fullmatch(r"[A-Z0-9_-]{3,20}", roll_number):
                error = "Please enter a valid roll number (3-20 characters: letters, numbers, dash or underscore)."
            elif not full_name or len(full_name) < 2 or len(full_name) > 120:
                error = "Please enter the full name (2-120 characters)."
            elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dob):
                error = "Date of birth must be in YYYY-MM-DD format."
            else:
                try:
                    datetime.strptime(dob, "%Y-%m-%d")
                except ValueError:
                    error = "Date of birth is not a valid date."

            if error is None:
                dob_hash = hash_dob(dob)
                student = Student(
                    roll_number=roll_number,
                    full_name=full_name,
                    date_of_birth_hash=dob_hash,
                    is_active=True,
                )
                db.session.add(student)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    error = "This roll number is already registered."
                else:
                    log_activity("student_registered", f"Student {roll_number} registered.", student.id, "student")
                    login_user("student", student.id)
                    flash("Registration successful. Welcome to LabDrop!", "success")
                    return redirect(url_for("student_dashboard"))

        return render_template("register_student.html", error=error)

    # ------------------------------------------------------------------ #
    # Faculty registration
    # ------------------------------------------------------------------ #
    @app.route("/register/faculty", methods=["GET", "POST"])
    def register_faculty():
        error = None
        if request.method == "POST":
            faculty_name = (request.form.get("faculty_name") or "").strip()
            branch = (request.form.get("branch") or "Computer Science").strip()
            shared_password = request.form.get("shared_password") or ""

            if not faculty_name or len(faculty_name) < 3 or len(faculty_name) > 120:
                error = "Please enter a valid faculty name (3-120 characters)."
            elif not branch or len(branch) > 80:
                error = "Please enter a valid branch."
            elif not shared_password:
                error = "Please enter the shared admin password."
            elif Faculty.query.filter_by(faculty_name=faculty_name).first() is not None:
                error = "This faculty name is already registered."

            shared_hash = get_shared_password_hash()
            if error is None and (shared_hash is None or not check_password_hash(shared_hash, shared_password)):
                error = "Invalid shared admin password."

            if error is None:
                faculty = Faculty(faculty_name=faculty_name, branch=branch, is_active=True)
                db.session.add(faculty)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    error = "This faculty name is already registered."
                else:
                    log_activity("faculty_registered", f"Faculty {faculty_name} registered.", faculty.id, "faculty")
                    flash("Faculty account created successfully. Please log in.", "success")
                    return redirect("/login")

        return render_template("register_faculty.html", error=error)

    # ------------------------------------------------------------------ #
    # Admin registration
    # ------------------------------------------------------------------ #
    @app.route("/register/admin", methods=["GET", "POST"])
    def register_admin():
        error = None
        if request.method == "POST":
            full_name = (request.form.get("full_name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            shared_password = request.form.get("shared_password") or ""

            if not full_name or len(full_name) < 2 or len(full_name) > 120:
                error = "Please enter the admin full name."
            elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                error = "Please enter a valid Gmail address."
            elif not password:
                error = "Please create an admin password."
            elif Admin.query.filter_by(email=email).first() is not None:
                error = "This admin email is already registered."
            elif Admin.query.count() >= 3:
                error = "Maximum of 3 admin accounts are allowed."
            elif not shared_password:
                error = "Please create the initial shared admin password."

            if error is None and Admin.query.count() == 0:
                # First ever admin creates the initial shared admin password.
                admin_user = Admin(
                    full_name=full_name,
                    email=email,
                    password_hash=generate_password_hash(password),
                    is_active=True,
                )
                db.session.add(admin_user)
                db.session.commit()
                set_shared_password_hash(generate_password_hash(shared_password))
                log_activity(
                    "admin_created",
                    f"Admin {email} created the initial shared admin password.",
                    admin_user.id,
                    "admin",
                )
                login_user("admin", admin_user.id)
                flash("Admin account created. Welcome to LabDrop!", "success")
                return redirect(url_for("admin_dashboard"))

            if error is None:
                error = "Admin registration is closed. Only the first admin can create the system."

        return render_template("register_admin.html", error=error)

    # ------------------------------------------------------------------ #
    # Student dashboard
    # ------------------------------------------------------------------ #
    @app.route("/student/dashboard")
    @role_required("student")
    def student_dashboard():
        student = current_student()
        groups = []
        for membership in student.group_memberships:
            groups.append(membership.group)
        submissions = (
            Submissions.query.filter_by(student_id=student.id)
            .order_by(Submissions.uploaded_at.desc())
            .all()
        )
        notes = FacultyNotes.query.filter_by(student_id=student.id).order_by(FacultyNotes.created_at.desc()).all()
        unread_notes = [n for n in notes if n.is_read is not True]

        return render_template(
            "student_dashboard.html",
            student=student,
            groups=groups,
            submissions=submissions,
            notes=notes,
            unread_notes=unread_notes,
        )

    @app.route("/student/upload", methods=["GET", "POST"])
    @role_required("student")
    def student_upload():
        student = current_student()
        groups = [membership.group for membership in student.group_memberships]

        error = None
        original_name = None
        ext = None
        file_size = None
        destination = None

        if request.method == "POST":
            file = request.files.get("file")
            group_id = request.form.get("group_id", type=int)

            if file is None or file.filename == "":
                error = "Please choose a file to upload."
            elif file.content_length and file.content_length > MAX_FILE_SIZE:
                error = "File is too large. Maximum size is 20 MB."
            else:
                original_name = secure_filename(file.filename)
                if not original_name or "." not in original_name:
                    error = "Invalid file name."
                else:
                    base_name, ext = original_name.rsplit(".", 1)
                    ext = ext.lower()
                    if ext not in ALLOWED_EXTENSIONS:
                        error = "Invalid file type. Only PDF, DOC, DOCX, ZIP and TXT files are allowed."
                    else:
                        original_name = f"{base_name}.{ext}"

            if error is None and group_id is not None:
                membership = GroupMembers.query.filter_by(
                    group_id=group_id, student_id=student.id
                ).first()
                if membership is None:
                    error = "You are not a member of the selected group."

            if error is None:
                stored_name = f"{uuid.uuid4().hex}_{original_name}"
                folder_name = f"{student.roll_number}_{sanitize_name(student.full_name)}"
                upload_dir = Path(current_app.config["UPLOAD_FOLDER"]) / folder_name
                upload_dir.mkdir(parents=True, exist_ok=True)
                destination = upload_dir / stored_name
                file.save(str(destination))
                file_size = destination.stat().st_size
                if file_size > MAX_FILE_SIZE:
                    destination.unlink(missing_ok=True)
                    destination = None
                    error = "File is too large. Maximum size is 20 MB."
                else:
                    submission = Submissions(
                        student_id=student.id,
                        group_id=group_id,
                        original_filename=original_name,
                        stored_filename=stored_name,
                        file_extension=ext,
                        file_size=file_size,
                        upload_path=f"{folder_name}/{stored_name}",
                    )
                    db.session.add(submission)
                    db.session.commit()
                    log_activity(
                        "submission_uploaded",
                        f"Student {student.roll_number} uploaded {original_name}.",
                        student.id,
                        "student",
                    )
                    flash("File uploaded successfully!", "success")
                    return redirect(url_for("student_dashboard"))

        if error is not None and destination is not None:
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                pass

        submissions = (
            Submissions.query.filter_by(student_id=student.id)
            .order_by(Submissions.uploaded_at.desc())
            .all()
        )
        notes = (
            FacultyNotes.query.filter_by(student_id=student.id)
            .order_by(FacultyNotes.created_at.desc())
            .all()
        )
        unread_notes = [note for note in notes if note.is_read is not True]

        return render_template(
            "student_dashboard.html",
            student=student,
            groups=groups,
            submissions=submissions,
            notes=notes,
            unread_notes=unread_notes,
            error=error,
            original_name=original_name,
            ext=ext,
            file_size=file_size,
        )

    @app.route("/student/submissions/<int:submission_id>/download")
    @role_required("student")
    def student_submission_download(submission_id):
        student = current_student()
        submission = db.session.get(Submissions, submission_id)
        if submission is None or submission.student_id != student.id:
            abort(404)
        path = safe_upload_path(submission.upload_path)
        if path is None:
            abort(404)
        return send_file(str(path), as_attachment=True, download_name=submission.original_filename)

    @app.route("/student/submissions/<int:submission_id>/delete", methods=["POST"])
    @role_required("student")
    def student_submission_delete(submission_id):
        student = current_student()
        submission = db.session.get(Submissions, submission_id)
        if submission is None or submission.student_id != student.id:
            abort(404)
        path = safe_upload_path(submission.upload_path)
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass
        db.session.delete(submission)
        db.session.commit()
        log_activity(
            "submission_deleted",
            f"Student {student.roll_number} deleted {submission.original_filename}.",
            student.id,
            "student",
        )
        flash("File deleted successfully.", "success")
        return redirect(url_for("student_dashboard"))

    @app.route("/student/notes/<int:note_id>/read", methods=["POST"])
    @role_required("student")
    def student_note_read(note_id):
        student = current_student()
        note = db.session.get(FacultyNotes, note_id)
        if note is None or note.student_id != student.id:
            abort(404)
        note.is_read = True
        db.session.commit()
        return redirect(url_for("student_dashboard"))

    # ------------------------------------------------------------------ #
    # Faculty dashboard
    # ------------------------------------------------------------------ #
    @app.route("/faculty/dashboard")
    @role_required("faculty")
    def faculty_dashboard():
        faculty = current_faculty()
        groups = Group.query.filter_by(faculty_id=faculty.id).order_by(Group.created_at.desc()).all()
        group_ids = [group.id for group in groups]
        total_students = len(
            {membership.student_id for group in groups for membership in group.members}
        )
        total_submissions = (
            Submissions.query.filter(Submissions.group_id.in_(group_ids)).count()
            if group_ids
            else 0
        )
        recent_submissions = (
            Submissions.query.join(Group, Group.id == Submissions.group_id)
            .filter(Group.faculty_id == faculty.id)
            .order_by(Submissions.uploaded_at.desc())
            .limit(8)
            .all()
        )
        return render_template(
            "faculty.html",
            faculty=faculty,
            groups=groups,
            total_students=total_students,
            total_submissions=total_submissions,
            recent_submissions=recent_submissions,
        )

    @app.route("/faculty/groups/create", methods=["GET", "POST"])
    @role_required("faculty")
    def faculty_group_create():
        faculty = current_faculty()
        error = None
        if request.method == "POST":
            group_name = (request.form.get("group_name") or "").strip()
            if not group_name or len(group_name) < 2 or len(group_name) > 150:
                error = "Please enter a valid group name."
            elif Group.query.filter_by(group_name=group_name, faculty_id=faculty.id).first() is not None:
                error = "You already have a group with this name."
            if error is None:
                group = Group(group_name=group_name, faculty_id=faculty.id)
                db.session.add(group)
                db.session.commit()
                log_activity(
                    "group_created",
                    f"Faculty {faculty.faculty_name} created group {group_name}.",
                    faculty.id,
                    "faculty",
                )
                flash("Group created successfully.", "success")
                return redirect(url_for("faculty_dashboard"))
        return render_template("faculty_group_form.html", error=error, group=None, faculty=faculty)

    @app.route("/faculty/groups/<int:group_id>/edit", methods=["GET", "POST"])
    @role_required("faculty")
    def faculty_group_edit(group_id):
        faculty = current_faculty()
        group = db.session.get(Group, group_id)
        if group is None or group.faculty_id != faculty.id:
            abort(404)

        if request.method == "GET":
            return render_template(
                "faculty_group_form.html", error=None, group=group, faculty=faculty
            )

        group_name = (request.form.get("group_name") or "").strip()
        error = None
        if not group_name or len(group_name) < 2 or len(group_name) > 150:
            error = "Please enter a valid group name."
        else:
            duplicate = Group.query.filter(
                Group.group_name == group_name,
                Group.faculty_id == faculty.id,
                Group.id != group.id,
            ).first()
            if duplicate is not None:
                error = "You already have a group with this name."

        if error is not None:
            return render_template(
                "faculty_group_form.html", error=error, group=group, faculty=faculty
            )

        group.group_name = group_name
        db.session.commit()
        log_activity(
            "group_updated",
            f"Faculty {faculty.faculty_name} renamed group {group_name}.",
            faculty.id,
            "faculty",
        )
        flash("Group updated successfully.", "success")
        return redirect(url_for("faculty_dashboard"))

    @app.route("/faculty/groups/<int:group_id>/delete", methods=["POST"])
    @role_required("faculty")
    def faculty_group_delete(group_id):
        faculty = current_faculty()
        group = db.session.get(Group, group_id)
        if group is None or group.faculty_id != faculty.id:
            abort(404)
        group_name = group.group_name
        db.session.delete(group)
        db.session.commit()
        log_activity(
            "group_deleted",
            f"Faculty {faculty.faculty_name} deleted group {group_name}.",
            faculty.id,
            "faculty",
        )
        flash("Group deleted successfully.", "success")
        return redirect(url_for("faculty_dashboard"))

    @app.route("/faculty/groups/<int:group_id>/add-student", methods=["POST"])
    @role_required("faculty")
    def faculty_group_add_student(group_id):
        faculty = current_faculty()
        group = db.session.get(Group, group_id)
        if group is None or group.faculty_id != faculty.id:
            abort(404)
        roll_number = (request.form.get("roll_number") or "").strip().upper()
        student = Student.query.filter_by(roll_number=roll_number).first()
        if student is None:
            flash("Student with this roll number does not exist.", "error")
            return redirect(url_for("faculty_dashboard"))
        existing = GroupMembers.query.filter_by(group_id=group.id, student_id=student.id).first()
        if existing is not None:
            flash("Student is already a member of this group.", "error")
            return redirect(url_for("faculty_dashboard"))
        membership = GroupMembers(group_id=group.id, student_id=student.id)
        db.session.add(membership)
        db.session.commit()
        log_activity(
            "student_added",
            f"Faculty {faculty.faculty_name} added {student.roll_number} to {group.group_name}.",
            faculty.id,
            "faculty",
        )
        flash(f"Student {student.roll_number} added to {group.group_name}.", "success")
        return redirect(url_for("faculty_dashboard"))

    @app.route("/faculty/groups/<int:group_id>/remove-student/<int:member_id>", methods=["POST"])
    @role_required("faculty")
    def faculty_group_remove_student(group_id, member_id):
        faculty = current_faculty()
        group = db.session.get(Group, group_id)
        if group is None or group.faculty_id != faculty.id:
            abort(404)
        membership = db.session.get(GroupMembers, member_id)
        if membership is None or membership.group_id != group.id:
            abort(404)
        student = db.session.get(Student, membership.student_id)
        db.session.delete(membership)
        db.session.commit()
        log_activity(
            "student_removed",
            f"Faculty {faculty.faculty_name} removed {student.roll_number} from {group.group_name}.",
            faculty.id,
            "faculty",
        )
        flash("Student removed from group.", "success")
        return redirect(url_for("faculty_dashboard"))

    @app.route("/faculty/groups/<int:group_id>/submissions")
    @role_required("faculty")
    def faculty_group_submissions(group_id):
        faculty = current_faculty()
        group = db.session.get(Group, group_id)
        if group is None or group.faculty_id != faculty.id:
            abort(404)
        submissions = (
            Submissions.query.filter_by(group_id=group.id).order_by(Submissions.uploaded_at.desc()).all()
        )
        members = [m.student for m in group.members]
        return render_template(
            "faculty_group_submissions.html",
            faculty=faculty,
            group=group,
            submissions=submissions,
            members=members,
        )

    @app.route("/faculty/submissions/<int:submission_id>/download")
    @role_required("faculty")
    def faculty_submission_download(submission_id):
        faculty = current_faculty()
        submission = db.session.get(Submissions, submission_id)
        if submission is None or submission.group_id is None:
            abort(404)
        group = db.session.get(Group, submission.group_id)
        if group is None or group.faculty_id != faculty.id:
            abort(404)
        path = safe_upload_path(submission.upload_path)
        if path is None:
            abort(404)
        return send_file(str(path), as_attachment=True, download_name=submission.original_filename)

    @app.route("/faculty/groups/<int:group_id>/download-zip")
    @role_required("faculty")
    def faculty_group_download_zip(group_id):
        faculty = current_faculty()
        group = db.session.get(Group, group_id)
        if group is None or group.faculty_id != faculty.id:
            abort(404)
        submissions = Submissions.query.filter_by(group_id=group.id).all()
        buffer = io.BytesIO()
        used_names = set()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for sub in submissions:
                path = safe_upload_path(sub.upload_path)
                if path is None:
                    continue
                roll_number = sub.student.roll_number if sub.student else "student"
                safe_name = os.path.basename(sub.original_filename or "submission")
                arcname = f"{roll_number}_{safe_name}"
                stem, suffix = os.path.splitext(arcname)
                counter = 2
                while arcname in used_names:
                    arcname = f"{stem}_{counter}{suffix}"
                    counter += 1
                used_names.add(arcname)
                zf.write(str(path), arcname=arcname)
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype="application/zip",
            as_attachment=True,
            download_name=f"{secure_filename(group.group_name) or 'group'}_submissions.zip",
        )

    @app.route("/faculty/note/send", methods=["POST"])
    @role_required("faculty")
    def faculty_note_send():
        faculty = current_faculty()
        student_id = request.form.get("student_id", type=int)
        message = (request.form.get("message") or "").strip()
        if not student_id or not message:
            flash("Please select a student and write a message.", "error")
            return redirect(url_for("faculty_dashboard"))
        membership = (
            GroupMembers.query.join(Group, Group.id == GroupMembers.group_id)
            .filter(GroupMembers.student_id == student_id, Group.faculty_id == faculty.id)
            .first()
        )
        if membership is None:
            flash("Selected student is not in one of your groups.", "error")
            return redirect(url_for("faculty_dashboard"))
        student = db.session.get(Student, student_id)
        note = FacultyNotes(faculty_id=faculty.id, student_id=student.id, message=message, is_read=False)
        db.session.add(note)
        db.session.commit()
        log_activity(
            "note_sent",
            f"Faculty {faculty.faculty_name} sent a note to {student.roll_number}.",
            faculty.id,
            "faculty",
        )
        flash("Note sent successfully.", "success")
        return redirect(url_for("faculty_dashboard"))

    @app.route("/faculty/announcements")
    @role_required("faculty")
    def faculty_announcements():
        faculty = current_faculty()
        announcements = (
            AdminAnnouncements.query.filter(
                (AdminAnnouncements.faculty_id == faculty.id) | (AdminAnnouncements.faculty_id.is_(None))
            )
            .order_by(AdminAnnouncements.created_at.desc())
            .all()
        )
        return render_template("faculty_announcements.html", faculty=faculty, announcements=announcements)

    @app.route("/faculty/announcement/<int:announcement_id>/read", methods=["POST"])
    @role_required("faculty")
    def faculty_announcement_read(announcement_id):
        faculty = current_faculty()
        announcement = db.session.get(AdminAnnouncements, announcement_id)
        if announcement is None:
            abort(404)
        if announcement.faculty_id is not None and announcement.faculty_id != faculty.id:
            abort(404)
        announcement.is_read = True
        db.session.commit()
        return redirect(url_for("faculty_announcements"))

    # ------------------------------------------------------------------ #
    # Admin dashboard
    # ------------------------------------------------------------------ #
    @app.route("/admin/dashboard")
    @role_required("admin")
    def admin_dashboard():
        recent_logs = (
            ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(8).all()
        )
        upload_folder = Path(app.config["UPLOAD_FOLDER"])
        system_status = {
            "database": True,
            "uploads": upload_folder.is_dir() and os.access(upload_folder, os.W_OK),
            "online": True,
        }
        return render_template(
            "admin_panel.html",
            stats=get_stats(),
            recent_logs=recent_logs,
            system_status=system_status,
            active_page="dashboard",
        )

    @app.route("/admin/students")
    @role_required("admin")
    def admin_students():
        students = Student.query.order_by(Student.roll_number).all()
        return render_template(
            "admin_panel.html",
            students=students,
            stats=get_stats(),
            active_page="students",
        )

    @app.route("/admin/students/<int:student_id>/toggle-active", methods=["POST"])
    @role_required("admin")
    def admin_student_toggle_active(student_id):
        admin_user = current_admin()
        student = db.session.get(Student, student_id)
        if student is None:
            abort(404)
        student.is_active = not student.is_active
        db.session.commit()
        state = "activated" if student.is_active else "deactivated"
        log_activity(
            "student_activation_changed",
            f"Admin {admin_user.email} {state} student {student.roll_number}.",
            admin_user.id,
            "admin",
        )
        flash(f"Student {student.roll_number} {state}.", "success")
        return redirect(url_for("admin_students"))

    @app.route("/admin/faculty")
    @role_required("admin")
    def admin_faculty():
        faculty = Faculty.query.order_by(Faculty.faculty_name).all()
        return render_template(
            "admin_panel.html",
            faculty_list=faculty,
            stats=get_stats(),
            active_page="faculty",
        )

    @app.route("/admin/faculty/<int:faculty_id>/toggle-active", methods=["POST"])
    @role_required("admin")
    def admin_faculty_toggle_active(faculty_id):
        admin_user = current_admin()
        faculty = db.session.get(Faculty, faculty_id)
        if faculty is None:
            abort(404)
        faculty.is_active = not faculty.is_active
        db.session.commit()
        state = "activated" if faculty.is_active else "deactivated"
        log_activity(
            "faculty_activation_changed",
            f"Admin {admin_user.email} {state} faculty {faculty.faculty_name}.",
            admin_user.id,
            "admin",
        )
        flash(f"Faculty {faculty.faculty_name} {state}.", "success")
        return redirect(url_for("admin_faculty"))

    @app.route("/admin/groups")
    @role_required("admin")
    def admin_groups():
        groups = Group.query.order_by(Group.created_at.desc()).all()
        return render_template(
            "admin_panel.html",
            groups=groups,
            stats=get_stats(),
            active_page="groups",
        )

    @app.route("/admin/announcements", methods=["GET", "POST"])
    @role_required("admin")
    def admin_announcements():
        admin_user = current_admin()
        if request.method == "POST":
            message = (request.form.get("message") or "").strip()
            target = request.form.get("target", "all")
            if not message:
                flash("Please write an announcement message.", "error")
                return redirect(url_for("admin_announcements"))
            if target == "all":
                faculty_targets = Faculty.query.filter_by(is_active=True).all()
            elif target == "selected":
                faculty_ids = [
                    int(x)
                    for x in (request.form.getlist("faculty_ids") or [])
                    if str(x).isdigit()
                ]
                faculty_targets = (
                    Faculty.query.filter(Faculty.id.in_(faculty_ids)).all()
                    if faculty_ids
                    else []
                )
            else:
                faculty_targets = []

            if not faculty_targets:
                flash("No matching faculty were found for this announcement.", "error")
                return redirect(url_for("admin_announcements"))

            for fac in faculty_targets:
                announcement = AdminAnnouncements(
                    admin_id=admin_user.id,
                    faculty_id=fac.id,
                    message=message,
                    is_read=False,
                )
                db.session.add(announcement)
            db.session.commit()
            log_activity(
                "announcement_sent",
                f"Admin {admin_user.email} sent an announcement to {len(faculty_targets)} faculty.",
                admin_user.id,
                "admin",
            )
            flash("Announcement sent successfully.", "success")
            return redirect(url_for("admin_announcements"))

        announcements = AdminAnnouncements.query.order_by(
            AdminAnnouncements.created_at.desc()
        ).all()
        faculty_list = Faculty.query.order_by(Faculty.faculty_name).all()
        return render_template(
            "admin_announcements.html",
            admin=admin_user,
            announcements=announcements,
            faculty_list=faculty_list,
            active_page="announcements",
        )

    @app.route("/admin/announcement/<int:announcement_id>/read", methods=["POST"])
    @role_required("admin")
    def admin_announcement_read(announcement_id):
        announcement = db.session.get(AdminAnnouncements, announcement_id)
        if announcement is None:
            abort(404)
        announcement.is_read = True
        db.session.commit()
        return redirect(url_for("admin_announcements"))

    @app.route("/admin/activity")
    @role_required("admin")
    def admin_activity():
        logs = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(200).all()
        return render_template("admin_activity.html", logs=logs, active_page="activity")

    @app.route("/admin/settings", methods=["GET", "POST"])
    @role_required("admin")
    def admin_settings():
        admin_user = current_admin()
        shared_hash = get_shared_password_hash()
        error = None
        success = None
        if request.method == "POST":
            current_password = request.form.get("current_password") or ""
            new_password = request.form.get("new_password") or ""
            if not current_password or not new_password:
                error = "Please provide the current and new shared admin password."
            elif shared_hash is None or not check_password_hash(shared_hash, current_password):
                error = "Current shared admin password is incorrect."
            elif len(new_password) < 6:
                error = "New shared admin password must be at least 6 characters."
            if error is None:
                set_shared_password_hash(generate_password_hash(new_password))
                log_activity(
                    "shared_password_updated",
                    f"Admin {admin_user.email} updated the shared admin password.",
                    admin_user.id,
                    "admin",
                )
                success = "Shared admin password updated successfully."
            else:
                flash(error, "error")
        return render_template(
            "admin_settings.html",
            admin=admin_user,
            shared_hash=shared_hash,
            admins=Admin.query.order_by(Admin.email).all(),
            error=error,
            success=success,
            active_page="settings",
        )

    @app.route("/admin/admins/create", methods=["POST"])
    @role_required("admin")
    def admin_admin_create():
        current = current_admin()
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if Admin.query.count() >= 3:
            flash("Maximum of 3 admin accounts are allowed.", "error")
        elif not full_name or len(full_name) < 2 or len(full_name) > 120:
            flash("Please enter the new administrator's full name.", "error")
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Please enter a valid email address.", "error")
        elif Admin.query.filter_by(email=email).first() is not None:
            flash("This admin email is already registered.", "error")
        elif len(password) < 6:
            flash("The admin password must be at least 6 characters.", "error")
        else:
            new_admin = Admin(
                full_name=full_name,
                email=email,
                password_hash=generate_password_hash(password),
                is_active=True,
            )
            db.session.add(new_admin)
            db.session.commit()
            log_activity(
                "admin_created",
                f"Admin {current.email} added administrator {email}.",
                current.id,
                "admin",
            )
            flash(f"Administrator {email} created successfully.", "success")
        return redirect(url_for("admin_settings"))

    @app.route("/admin/admins/<int:admin_id>/toggle-active", methods=["POST"])
    @role_required("admin")
    def admin_admin_toggle_active(admin_id):
        current = current_admin()
        target = db.session.get(Admin, admin_id)
        if target is None:
            abort(404)
        if target.id == current.id:
            flash("You cannot deactivate your own administrator account.", "error")
            return redirect(url_for("admin_settings"))
        target.is_active = not target.is_active
        db.session.commit()
        state = "activated" if target.is_active else "deactivated"
        log_activity(
            "admin_activation_changed",
            f"Admin {current.email} {state} administrator {target.email}.",
            current.id,
            "admin",
        )
        flash(f"Administrator {target.email} {state}.", "success")
        return redirect(url_for("admin_settings"))

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
