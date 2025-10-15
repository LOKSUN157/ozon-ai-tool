from src.main import app, db
from models import User
import sys

if len(sys.argv) != 3:
    print("Usage: python set_admin.py <email> <password>")
    sys.exit(1)

email = sys.argv[1]
password = sys.argv[2]

with app.app_context():
    user = User.query.filter_by(email=email).first()
    if user:
        user.is_admin = True
        user.set_password(password)
        db.session.commit()
        print(f"User {user.email} is_admin set to {user.is_admin} and password has been reset.")
    else:
        print(f"User with email {email} not found.")

