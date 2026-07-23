from backend.app.core.security import hash_password, verify_password


def test_hash_password_does_not_return_plain_password():
    plain_password = "correct-horse-battery-staple"

    hashed_password = hash_password(plain_password)

    assert hashed_password != plain_password
    assert hashed_password.startswith("$2")


def test_verify_password_accepts_matching_password():
    plain_password = "correct-horse-battery-staple"
    hashed_password = hash_password(plain_password)

    assert verify_password(plain_password, hashed_password) is True


def test_verify_password_rejects_wrong_password():
    hashed_password = hash_password("correct-horse-battery-staple")

    assert verify_password("wrong-password", hashed_password) is False