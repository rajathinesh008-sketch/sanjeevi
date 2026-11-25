from models import Group


def test_debug_group_flow(client):
    """Regression test: a student registration session must not block faculty login.

    Student registration signs the new student in automatically.  A browser that
    wants to sign in as faculty afterwards must first log out; this test locks in
    that complete flow so group creation still works after the role switch.
    """
    client.post(
        "/register/admin",
        data={
            "full_name": "Dr. Admin",
            "email": "admin@labdrop.edu",
            "password": "AdminPass123",
            "shared_password": "SharedPass123",
        },
        follow_redirects=True,
    )
    client.get("/logout")
    client.post(
        "/register/faculty",
        data={
            "faculty_name": "Dr. Sanjeevi",
            "branch": "Computer Science",
            "shared_password": "SharedPass123",
        },
        follow_redirects=True,
    )
    client.post(
        "/register/student",
        data={
            "roll_number": "24CS001",
            "full_name": "Sanjeevi",
            "dob": "2000-01-15",
        },
        follow_redirects=True,
    )
    client.get("/logout")

    response = client.post(
        "/login",
        data={
            "role": "faculty",
            "identifier": "Dr. Sanjeevi",
            "password": "SharedPass123",
        },
        follow_redirects=True,
    )
    assert b"Welcome back" in response.data

    response = client.post(
        "/faculty/groups/create",
        data={"group_name": "Group A"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert Group.query.count() == 1
    assert Group.query.first().group_name == "Group A"
