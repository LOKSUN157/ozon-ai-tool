from app import app, db, User

with app.app_context():
    user = User.query.filter_by(email='56629752@qq.com').first()
    if user:
        user.set_password('Fang520447')
        db.session.commit()
        print(f'Password for user {user.email} has been reset.')
    else:
        print('User not found.')

