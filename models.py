"""Permanent database models for LabDrop."""

from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow() -> datetime:
    """Return a naive UTC timestamp for database storage.

    ``datetime.utcnow()`` is deprecated in newer Python versions. Storing a
    naive UTC value keeps the existing database columns and migrations valid.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Student(db.Model):
    """Registered student. Login uses roll number + hashed date of birth."""

    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    roll_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    date_of_birth_hash = db.Column(db.String(128), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    submissions = db.relationship(
        "Submissions", back_populates="student", cascade="all, delete-orphan"
    )
    notes_received = db.relationship(
        "FacultyNotes",
        back_populates="student",
        foreign_keys="FacultyNotes.student_id",
    )
    group_memberships = db.relationship(
        "GroupMembers",
        back_populates="student",
        foreign_keys="GroupMembers.student_id",
    )


class Faculty(db.Model):
    """Registered faculty member. Login uses faculty name + shared admin password."""

    __tablename__ = "faculties"

    id = db.Column(db.Integer, primary_key=True)
    faculty_name = db.Column(db.String(120), unique=True, nullable=False, index=True)
    branch = db.Column(db.String(80), default="Computer Science", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    groups = db.relationship("Group", back_populates="faculty")
    notes_sent = db.relationship(
        "FacultyNotes",
        back_populates="faculty",
        foreign_keys="FacultyNotes.faculty_id",
    )


class Admin(db.Model):
    """Administrator account. Login uses gmail address + admin password."""

    __tablename__ = "admins"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    announcements = db.relationship("AdminAnnouncements", back_populates="admin")


class Group(db.Model):
    """A group of students assigned by a faculty member."""

    __tablename__ = "groups"

    id = db.Column(db.Integer, primary_key=True)
    group_name = db.Column(db.String(150), nullable=False)
    faculty_id = db.Column(
        db.Integer, db.ForeignKey("faculties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    faculty = db.relationship("Faculty", back_populates="groups")
    members = db.relationship(
        "GroupMembers",
        back_populates="group",
        cascade="all, delete-orphan",
    )
    submissions = db.relationship("Submissions", back_populates="group")


class GroupMembers(db.Model):
    """A student belonging to a group. One student can belong to many groups."""

    __tablename__ = "group_members"

    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(
        db.Integer, db.ForeignKey("groups.id", ondelete="CASCADE"), nullable=False
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=False
    )
    joined_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("group_id", "student_id", name="uq_group_membership"),
    )

    group = db.relationship("Group", back_populates="members")
    student = db.relationship("Student", back_populates="group_memberships")


class Submissions(db.Model):
    """A student's uploaded assignment file."""

    __tablename__ = "submissions"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_id = db.Column(db.ForeignKey("groups.id"), nullable=True)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    file_extension = db.Column(db.String(20), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    upload_path = db.Column(db.String(255), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    student = db.relationship("Student", back_populates="submissions")
    group = db.relationship("Group", back_populates="submissions")


class FacultyNotes(db.Model):
    """A note sent by a faculty member to a student."""

    __tablename__ = "faculty_notes"

    id = db.Column(db.Integer, primary_key=True)
    faculty_id = db.Column(
        db.Integer, db.ForeignKey("faculties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    faculty = db.relationship("Faculty", back_populates="notes_sent")
    student = db.relationship("Student", back_populates="notes_received")


class AdminAnnouncements(db.Model):
    """An announcement sent by an admin to faculty (or all faculty)."""

    __tablename__ = "admin_announcements"

    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(
        db.Integer, db.ForeignKey("admins.id", ondelete="CASCADE"), nullable=False, index=True
    )
    faculty_id = db.Column(db.Integer, db.ForeignKey("faculties.id"), nullable=True)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    admin = db.relationship("Admin", back_populates="announcements")
    faculty = db.relationship("Faculty")


class AppSettings(db.Model):
    """Key / value store for permanent application settings."""

    __tablename__ = "app_settings"

    id = db.Column(db.Integer, primary_key=True)
    setting_key = db.Column(db.String(100), unique=True, nullable=False, index=True)
    setting_value = db.Column(db.Text, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class ActivityLog(db.Model):
    """Permanent audit trail of important application actions."""

    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, nullable=True)
    actor_role = db.Column(db.String(20), nullable=True)
    action = db.Column(db.String(60), nullable=False)
    details = db.Column(db.String(255), default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
