import hashlib
import io
import re
import zipfile

import pytest
from werkzeug.security import check_password_hash, generate_password_hash

from models import (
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
)


def sha_dob(dob: str) -> str:
    return hashlib.sha256(dob.encode("utf-8")).hexdigest()


def register_student(client, roll_number="24CS001", full_name="Sanjeevi", dob="2000-01-15"):
    return client.post(
        "/register/student",
        data={
            "roll_number": roll_number,
            "full_name": full_name,
            "dob": dob,
        },
        follow_redirects=True,
    )


def login_student(client, roll_number="24CS001", dob="2000-01-15"):
    return client.post(
        "/login",
        data={"role": "student", "identifier": roll_number, "password": dob},
        follow_redirects=True,
    )


def create_first_admin(client, shared_password="SharedPass123", admin_password="AdminPass123"):
    return client.post(
        "/register/admin",
        data={
            "full_name": "Dr. Admin",
            "email": "admin@labdrop.edu",
            "password": admin_password,
            "shared_password": shared_password,
        },
        follow_redirects=True,
    )


def test_student_registration_success(client):
    resp = register_student(client)
    assert resp.status_code == 200
    assert Student.query.count() == 1
    student = Student.query.first()
    assert student.roll_number == "24CS001"
    assert student.full_name == "Sanjeevi"
    assert student.date_of_birth_hash == sha_dob("2000-01-15")
    assert student.is_active is True


def test_student_duplicate_roll_number_prevented(client):
    register_student(client)
    resp = register_student(client, full_name="Someone Else")
    assert Student.query.count() == 1
    body = resp.get_data(as_text=True)
    assert "already registered" in body.lower()


def test_student_login_and_logout(client):
    register_student(client)
    resp = login_student(client)
    assert resp.status_code == 200
    assert b"Welcome back" in resp.data
    resp = client.get("/logout")
    assert resp.status_code == 302
    resp = client.get("/student/dashboard")
    assert resp.status_code == 302


def test_student_roll_number_login_is_case_insensitive(client):
    register_student(client)
    client.get("/logout")
    resp = client.post(
        "/login",
        data={"role": "student", "identifier": "24cs001", "password": "2000-01-15"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Welcome back" in resp.data


def test_deactivated_session_is_cleared_without_a_redirect_loop(client):
    register_student(client)
    student = Student.query.first()
    student.is_active = False
    db.session.commit()

    resp = client.get("/student/dashboard")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    resp = client.get("/login")
    assert resp.status_code == 200
    assert b"Sign In" in resp.data


def test_student_upload_download_delete(client):
    register_student(client)
    login_student(client)
    resp = client.post(
        "/student/upload",
        data={"file": (io.BytesIO(b"hello labdrop"), "labdrop.txt"), "group_id": ""},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert Submissions.query.count() == 1
    sub = Submissions.query.first()
    assert sub.original_filename == "labdrop.txt"
    assert sub.file_extension == "txt"
    assert sub.file_size == len(b"hello labdrop")

    resp = client.get(f"/student/submissions/{sub.id}/download")
    assert resp.status_code == 200
    assert resp.data == b"hello labdrop"

    resp = client.post(f"/student/submissions/{sub.id}/delete", follow_redirects=True)
    assert resp.status_code == 200
    assert Submissions.query.count() == 0


def test_student_cannot_download_another_students_submission(client):
    register_student(client, "24CS001", "Sanjeevi")
    client.post(
        "/register/student",
        data={"roll_number": "24CS002", "full_name": "Rahul", "dob": "2001-02-02"},
        follow_redirects=True,
    )
    login_student(client, "24CS001", "2000-01-15")
    sub = Submissions(
        student_id=2,
        group_id=None,
        original_filename="a.txt",
        stored_filename="stored_a.txt",
        file_extension="txt",
        file_size=3,
        upload_path="x/y.txt",
    )
    db.session.add(sub)
    db.session.commit()
    sub_id = sub.id
    resp = client.get(f"/student/submissions/{sub_id}/download")
    assert resp.status_code == 404


def test_invalid_file_type_rejected(client):
    register_student(client)
    login_student(client)
    resp = client.post(
        "/student/upload",
        data={"file": (io.BytesIO(b"MZ"), "malware.exe"), "group_id": ""},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert Submissions.query.count() == 0
    assert b"Invalid file type" in resp.data


# --------------------------------------------------------------------------- #
# Faculty flows
# --------------------------------------------------------------------------- #
def test_faculty_registration_requires_valid_shared_password(client):
    create_first_admin(client)
    resp = client.post(
        "/register/faculty",
        data={"faculty_name": "Dr. Sanjeevi", "branch": "Computer Science", "shared_password": "WrongPass"},
        follow_redirects=True,
    )
    assert Faculty.query.count() == 0
    assert b"Invalid shared admin password" in resp.data


def test_faculty_registration_and_login(client):
    create_first_admin(client)
    client.get("/logout")
    resp = client.post(
        "/register/faculty",
        data={"faculty_name": "Dr. Sanjeevi", "branch": "Computer Science", "shared_password": "SharedPass123"},
        follow_redirects=True,
    )
    assert Faculty.query.count() == 1
    resp = client.post(
        "/login",
        data={"role": "faculty", "identifier": "Dr. Sanjeevi", "password": "SharedPass123"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Welcome back" in resp.data


def test_faculty_group_crud_and_student_addition(client):
    create_first_admin(client)
    client.get("/logout")
    client.post(
        "/register/faculty",
        data={"faculty_name": "Dr. Sanjeevi", "branch": "Computer Science", "shared_password": "SharedPass123"},
        follow_redirects=True,
    )
    client.post(
        "/register/student",
        data={"roll_number": "24CS001", "full_name": "Sanjeevi", "dob": "2000-01-15"},
        follow_redirects=True,
    )
    client.get("/logout")
    client.post(
        "/register/student",
        data={"roll_number": "24CS002", "full_name": "Rahul", "dob": "2001-02-02"},
        follow_redirects=True,
    )
    client.get("/logout")

    client.post(
        "/login",
        data={"role": "faculty", "identifier": "Dr. Sanjeevi", "password": "SharedPass123"},
        follow_redirects=True,
    )

    resp = client.post("/faculty/groups/create", data={"group_name": "Group A"}, follow_redirects=True)
    assert resp.status_code == 200
    group = Group.query.first()
    assert group is not None
    assert group.group_name == "Group A"

    resp = client.post(
        "/faculty/groups/1/add-student",
        data={"roll_number": "24CS001"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert GroupMembers.query.count() == 1

    client.post(
        "/faculty/groups/1/add-student",
        data={"roll_number": "24CS001"},
        follow_redirects=True,
    )
    assert GroupMembers.query.count() == 1

    client.post(
        "/faculty/groups/1/add-student",
        data={"roll_number": "24CS002"},
        follow_redirects=True,
    )
    assert GroupMembers.query.count() == 2

    client.post(
        "/faculty/groups/1/add-student",
        data={"roll_number": "99CS999"},
        follow_redirects=True,
    )
    assert GroupMembers.query.count() == 2


def test_faculty_group_edit_and_delete(client):
    create_first_admin(client)
    client.get("/logout")
    client.post(
        "/register/faculty",
        data={"faculty_name": "Dr. Sanjeevi", "branch": "Computer Science", "shared_password": "SharedPass123"},
        follow_redirects=True,
    )
    client.post(
        "/login",
        data={"role": "faculty", "identifier": "Dr. Sanjeevi", "password": "SharedPass123"},
        follow_redirects=True,
    )
    client.post("/faculty/groups/create", data={"group_name": "Group B"}, follow_redirects=True)
    group = Group.query.first()
    assert group is not None
    resp = client.get(f"/faculty/groups/{group.id}/edit")
    assert resp.status_code == 200
    assert b"Edit Group" in resp.data
    resp = client.post(f"/faculty/groups/{group.id}/edit", data={"group_name": "Group B2"}, follow_redirects=True)
    assert group.group_name == "Group B2"
    client.post(f"/faculty/groups/{group.id}/delete", follow_redirects=True)
    assert Group.query.count() == 0


# --------------------------------------------------------------------------- #
# Admin flows
# --------------------------------------------------------------------------- #
def test_admin_first_registration_and_shared_password(client):
    resp = create_first_admin(client)
    assert resp.status_code == 200
    assert Admin.query.count() == 1
    admin_user = Admin.query.first()
    assert admin_user.email == "admin@labdrop.edu"
    setting = AppSettings.query.filter_by(setting_key="shared_admin_password_hash").first()
    assert setting is not None
    assert check_password_hash(setting.setting_value, "SharedPass123")


def test_admin_max_three_limit(client):
    for i in range(3):
        db.session.add(
            Admin(
                full_name=f"Admin {i}",
                email=f"admin{i}@labdrop.edu",
                password_hash=generate_password_hash("x"),
                is_active=True,
            )
        )
    db.session.commit()
    resp = client.post(
        "/register/admin",
        data={"full_name": "Fourth", "email": "fourth@labdrop.edu", "password": "x", "shared_password": "y"},
        follow_redirects=True,
    )
    assert Admin.query.count() == 3
    assert b"Maximum of 3" in resp.data


def test_admin_send_announcement_and_faculty_read(client):
    create_first_admin(client)
    client.get("/logout")
    client.post(
        "/login",
        data={"role": "admin", "identifier": "admin@labdrop.edu", "password": "AdminPass123"},
        follow_redirects=True,
    )
    faculty = Faculty(faculty_name="Dr. Sanjeevi", branch="Computer Science", is_active=True)
    db.session.add(faculty)
    db.session.commit()

    resp = client.post(
        "/admin/announcements",
        data={"message": "Lab exam postponed.", "target": "all"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    ann = AdminAnnouncements.query.first()
    assert ann is not None
    assert ann.faculty_id == faculty.id

    client.get("/logout")
    client.post(
        "/login",
        data={"role": "faculty", "identifier": "Dr. Sanjeevi", "password": "SharedPass123"},
        follow_redirects=True,
    )
    resp = client.get("/faculty/announcements")
    assert resp.status_code == 200
    assert b"Lab exam postponed" in resp.data

    ann = AdminAnnouncements.query.first()
    resp = client.post(f"/faculty/announcement/{ann.id}/read", follow_redirects=True)
    assert ann.is_read is True


def test_faculty_note_to_student_and_student_mark_read(client):
    create_first_admin(client)
    client.get("/logout")
    student = Student(roll_number="24CS001", full_name="Sanjeevi", date_of_birth_hash=sha_dob("2000-01-15"), is_active=True)
    db.session.add(student)
    db.session.commit()
    faculty = Faculty(faculty_name="Dr. Sanjeevi", branch="Computer Science", is_active=True)
    db.session.add(faculty)
    db.session.commit()
    group = Group(group_name="G1", faculty_id=faculty.id)
    db.session.add(group)
    db.session.commit()
    db.session.add(GroupMembers(group_id=group.id, student_id=student.id))
    db.session.commit()

    client.post(
        "/login",
        data={"role": "faculty", "identifier": "Dr. Sanjeevi", "password": "SharedPass123"},
        follow_redirects=True,
    )
    resp = client.post(
        "/faculty/note/send",
        data={"student_id": str(student.id), "message": "Submit on time."},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    note = FacultyNotes.query.first()
    assert note is not None
    assert note.message == "Submit on time."
    assert note.is_read is False

    client.get("/logout")
    client.post(
        "/login",
        data={"role": "student", "identifier": "24CS001", "password": "2000-01-15"},
        follow_redirects=True,
    )
    resp = client.post(f"/student/notes/{note.id}/read", follow_redirects=True)
    assert FacultyNotes.query.first().is_read is True


# --------------------------------------------------------------------------- #
# Role permissions
# --------------------------------------------------------------------------- #
def test_student_cannot_access_faculty_dashboard(client):
    register_student(client)
    login_student(client)
    resp = client.get("/faculty/dashboard")
    assert resp.status_code == 302


def test_faculty_cannot_access_admin_dashboard(client):
    create_first_admin(client)
    client.get("/logout")
    client.post(
        "/register/faculty",
        data={"faculty_name": "Dr. Sanjeevi", "branch": "Computer Science", "shared_password": "SharedPass123"},
        follow_redirects=True,
    )
    client.post(
        "/login",
        data={"role": "faculty", "identifier": "Dr. Sanjeevi", "password": "SharedPass123"},
        follow_redirects=True,
    )
    resp = client.get("/admin/dashboard")
    assert resp.status_code == 302


def test_login_error_message_is_displayed(client):
    register_student(client)
    client.get("/logout")
    resp = client.post(
        "/login",
        data={"role": "student", "identifier": "24CS001", "password": "1999-09-09"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Invalid roll number or date of birth" in resp.data


def test_public_pages_render_without_a_session(client):
    for path in (
        "/login",
        "/register/student",
        "/register/faculty",
        "/register/admin",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert b"LabDrop" in resp.data
    assert client.get("/this-page-does-not-exist").status_code == 404


def test_registration_requires_a_csrf_token(client, app):
    app.config["WTF_CSRF_ENABLED"] = True
    app.config["WTF_CSRF_CHECK_DEFAULT"] = True
    form = {
        "roll_number": "24CS001",
        "full_name": "Sanjeevi",
        "dob": "2000-01-15",
        "csrf_token": "",
    }
    resp = client.post("/register/student", data=form)
    assert resp.status_code == 400
    assert Student.query.count() == 0

    page = client.get("/register/student").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    form["csrf_token"] = token
    resp = client.post("/register/student", data=form, follow_redirects=False)
    assert resp.status_code == 302
    assert Student.query.count() == 1


def test_admin_pages_render(client):
    create_first_admin(client)
    faculty = Faculty(
        faculty_name="Dr. Sanjeevi", branch="Computer Science", is_active=True
    )
    student = Student(
        roll_number="24CS001",
        full_name="Sanjeevi",
        date_of_birth_hash=sha_dob("2000-01-15"),
        is_active=True,
    )
    db.session.add_all([faculty, student])
    db.session.commit()
    group = Group(group_name="Group A", faculty_id=faculty.id)
    db.session.add(group)
    db.session.commit()
    db.session.add(GroupMembers(group_id=group.id, student_id=student.id))
    db.session.commit()

    for path in (
        "/admin/dashboard",
        "/admin/students",
        "/admin/faculty",
        "/admin/groups",
        "/admin/announcements",
        "/admin/activity",
        "/admin/settings",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert b"LabDrop" in resp.data


def test_admin_can_toggle_student_and_faculty_activation(client):
    create_first_admin(client)
    student = Student(
        roll_number="24CS001",
        full_name="Sanjeevi",
        date_of_birth_hash=sha_dob("2000-01-15"),
        is_active=True,
    )
    faculty = Faculty(
        faculty_name="Dr. Sanjeevi", branch="Computer Science", is_active=True
    )
    db.session.add_all([student, faculty])
    db.session.commit()
    student_id = student.id
    faculty_id = faculty.id

    resp = client.post(
        f"/admin/students/{student_id}/toggle-active", follow_redirects=True
    )
    assert resp.status_code == 200
    assert db.session.get(Student, student_id).is_active is False
    assert b"deactivated" in resp.data

    resp = client.post(
        f"/admin/faculty/{faculty_id}/toggle-active", follow_redirects=True
    )
    assert resp.status_code == 200
    assert db.session.get(Faculty, faculty_id).is_active is False
    assert b"deactivated" in resp.data

    client.get("/logout")
    resp = client.post(
        "/login",
        data={"role": "student", "identifier": "24CS001", "password": "2000-01-15"},
        follow_redirects=True,
    )
    assert b"inactive student account" in resp.data


def test_admin_can_add_admins_up_to_the_limit(client):
    create_first_admin(client)
    for index in range(2):
        resp = client.post(
            "/admin/admins/create",
            data={
                "full_name": f"Admin {index + 2}",
                "email": f"admin{index + 2}@labdrop.edu",
                "password": "AdminPass123",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200

    assert Admin.query.count() == 3
    resp = client.post(
        "/admin/admins/create",
        data={
            "full_name": "Fourth Admin",
            "email": "admin4@labdrop.edu",
            "password": "AdminPass123",
        },
        follow_redirects=True,
    )
    assert Admin.query.count() == 3
    assert b"Maximum of 3" in resp.data


def test_faculty_group_submissions_page_and_zip_download(client):
    create_first_admin(client)
    client.get("/logout")
    faculty = Faculty(
        faculty_name="Dr. Sanjeevi", branch="Computer Science", is_active=True
    )
    student_one = Student(
        roll_number="24CS001",
        full_name="Sanjeevi",
        date_of_birth_hash=sha_dob("2000-01-15"),
        is_active=True,
    )
    student_two = Student(
        roll_number="24CS002",
        full_name="Rahul",
        date_of_birth_hash=sha_dob("2001-02-02"),
        is_active=True,
    )
    db.session.add_all([faculty, student_one, student_two])
    db.session.commit()
    group = Group(group_name="Group A", faculty_id=faculty.id)
    db.session.add(group)
    db.session.commit()
    db.session.add_all(
        [
            GroupMembers(group_id=group.id, student_id=student_one.id),
            GroupMembers(group_id=group.id, student_id=student_two.id),
        ]
    )
    db.session.commit()

    login_student(client, "24CS001", "2000-01-15")
    resp = client.post(
        "/student/upload",
        data={
            "file": (io.BytesIO(b"student one report"), "report.txt"),
            "group_id": str(group.id),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    client.get("/logout")

    login_student(client, "24CS002", "2001-02-02")
    resp = client.post(
        "/student/upload",
        data={
            "file": (io.BytesIO(b"student two report"), "report.txt"),
            "group_id": str(group.id),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    client.get("/logout")

    client.post(
        "/login",
        data={"role": "faculty", "identifier": "Dr. Sanjeevi", "password": "SharedPass123"},
        follow_redirects=True,
    )
    resp = client.get(f"/faculty/groups/{group.id}/submissions")
    assert resp.status_code == 200
    assert b"report.txt" in resp.data
    assert b"24CS001" in resp.data
    assert b"24CS002" in resp.data

    resp = client.get(f"/faculty/groups/{group.id}/download-zip")
    assert resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(resp.data)) as archive:
        names = archive.namelist()
    assert "24CS001_report.txt" in names
    assert "24CS002_report.txt" in names


def test_student_cannot_upload_to_group_without_membership(client):
    create_first_admin(client)
    client.get("/logout")
    faculty = Faculty(
        faculty_name="Dr. Sanjeevi", branch="Computer Science", is_active=True
    )
    db.session.add(faculty)
    db.session.commit()
    group = Group(group_name="Group A", faculty_id=faculty.id)
    db.session.add(group)
    db.session.commit()

    register_student(client)
    resp = client.post(
        "/student/upload",
        data={
            "file": (io.BytesIO(b"not allowed"), "report.txt"),
            "group_id": str(group.id),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert Submissions.query.count() == 0
    assert b"not a member of the selected group" in resp.data
