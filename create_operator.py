
from getpass import getpass

from werkzeug.security import generate_password_hash

from app import app
from extensions import db
from models import AuthorizedOperator


def create_operator():
    with app.app_context():

        print("\n===================================")
        print("TRASH-In Authorized Operator Setup")
        print("===================================")

        username = input("Enter operator username: ").strip()

        if not username:
            print("Error: Username cannot be empty.")
            return

        existing = AuthorizedOperator.query.filter_by(
            username=username
        ).first()

        if existing:
            print("Error: This username is already registered.")
            return

        password = getpass("Enter password: ")
        confirm_password = getpass("Confirm password: ")

        if len(password) < 10:
            print("Error: Password must have at least 10 characters.")
            return

        if password != confirm_password:
            print("Error: Passwords do not match.")
            return

        operator = AuthorizedOperator(
            username=username,
            password_hash=generate_password_hash(password)
        )

        db.session.add(operator)
        db.session.commit()

        print("\nOperator account created successfully!")
        print("You can now use this account to access the dashboard.")


if __name__ == "__main__":
    create_operator()
