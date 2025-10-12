from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date
import bcrypt

db = SQLAlchemy()

class User(db.Model):
    """用户模型"""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    is_verified = db.Column(db.Boolean, default=False)
    verification_token = db.Column(db.String(100), nullable=True)
    subscription_type = db.Column(db.String(20), default='free')  # free, basic, pro, enterprise
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime, nullable=True)
    is_admin = db.Column(db.Boolean, default=False) # 新增管理员字段

    # 关系
    usage_records = db.relationship('UsageRecord', backref='user', lazy=True)

    def set_password(self, password):
        """设置密码哈希"""
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    def check_password(self, password):
        """验证密码"""
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))

    def get_daily_quota(self):
        """获取用户每日配额"""
        if self.is_admin:
            return {
                'image_upload': -1,
                'prompt_generation': -1,
                'image_generation': -1,
                'watermark_removal': -1,
                'image_optimization': -1
            }

        quotas = {
            'free': {
                'image_upload': 5,
                'prompt_generation': 10,
                'image_generation': 3,
                'watermark_removal': 5,
                'image_optimization': -1
            },
            'basic': {
                'image_upload': 20,
                'prompt_generation': 50,
                'image_generation': 15,
                'watermark_removal': 20,
                'image_optimization': -1
            },
            'pro': {
                'image_upload': 100,
                'prompt_generation': 200,
                'image_generation': 50,
                'watermark_removal': 100,
                'image_optimization': -1
            },
            'enterprise': {
                'image_upload': -1,
                'prompt_generation': -1,
                'image_generation': -1,
                'watermark_removal': -1,
                'image_optimization': -1
            }
        }
        return quotas.get(self.subscription_type, quotas['free'])

    def get_today_usage(self):
        """获取今日使用量"""
        today = date.today()
        usage = UsageRecord.query.filter_by(
            user_id=self.id,
            date=today
        ).first()

        if not usage:
            usage = UsageRecord(user_id=self.id, date=today)
            db.session.add(usage)
            db.session.commit()

        return usage

    def can_use_feature(self, feature_name):
        """检查是否可以使用某个功能"""
        quota = self.get_daily_quota()
        usage = self.get_today_usage()

        if quota.get(feature_name, 0) == -1:
            return True

        current_usage = getattr(usage, feature_name, 0)
        return current_usage < quota.get(feature_name, 0)

    def use_feature(self, feature_name):
        """使用某个功能（增加使用计数）"""
        if not self.can_use_feature(feature_name):
            return False

        usage = self.get_today_usage()
        current_value = getattr(usage, feature_name, 0)
        setattr(usage, feature_name, current_value + 1)
        db.session.commit()
        return True

class UsageRecord(db.Model):
    """使用记录模型"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)

    # 各功能使用次数
    image_upload = db.Column(db.Integer, default=0)
    prompt_generation = db.Column(db.Integer, default=0)
    image_generation = db.Column(db.Integer, default=0)
    watermark_removal = db.Column(db.Integer, default=0)
    image_optimization = db.Column(db.Integer, default=0)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('user_id', 'date', name='unique_user_date'),)

class EmailVerification(db.Model):
    """邮箱验证模型"""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), nullable=False)
    token = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    is_used = db.Column(db.Boolean, default=False)

