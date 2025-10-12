from app import app, db, User

with app.app_context():
    user = User.query.filter_by(email='56629752@qq.com').first()
    if user:
        user.is_admin = True
        db.session.commit()
        print(f'User {user.email} is_admin set to {user.is_admin}')
    else:
        print('User not found.')

