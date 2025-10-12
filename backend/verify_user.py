from app import app, db, User

with app.app_context():
    user = User.query.filter_by(email='56629752@qq.com').first()
    if user:
        user.is_verified = True
        db.session.commit()
        print(f'User {user.email} has been verified.')
    else:
        print('User not found.')

