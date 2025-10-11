from flask_mail import Mail, Message
from flask import current_app
import secrets
from datetime import datetime, timedelta

mail = Mail()

def send_verification_email(email, token):
    """发送邮箱验证邮件"""
    try:
        verification_url = f"{current_app.config['FRONTEND_URL']}/verify-email?token={token}"
        
        msg = Message(
            subject=f"验证您的{current_app.config['APP_NAME']}账户",
            sender=current_app.config['MAIL_USERNAME'],
            recipients=[email]
        )
        
        msg.html = f"""
        <div style="max-width: 600px; margin: 0 auto; font-family: Arial, sans-serif;">
            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; text-align: center;">
                <h1 style="color: white; margin: 0;">{current_app.config['APP_NAME']}</h1>
            </div>
            
            <div style="padding: 30px; background: #f8f9fa;">
                <h2 style="color: #333; margin-bottom: 20px;">欢迎注册！</h2>
                
                <p style="color: #666; line-height: 1.6; margin-bottom: 25px;">
                    感谢您注册{current_app.config['APP_NAME']}。为了确保账户安全，请点击下方按钮验证您的邮箱地址：
                </p>
                
                <div style="text-align: center; margin: 30px 0;">
                    <a href="{verification_url}" 
                       style="background: #007bff; color: white; padding: 12px 30px; text-decoration: none; border-radius: 5px; display: inline-block; font-weight: bold;">
                        验证邮箱
                    </a>
                </div>
                
                <p style="color: #999; font-size: 14px; margin-top: 25px;">
                    如果按钮无法点击，请复制以下链接到浏览器地址栏：<br>
                    <a href="{verification_url}" style="color: #007bff; word-break: break-all;">{verification_url}</a>
                </p>
                
                <p style="color: #999; font-size: 14px; margin-top: 20px;">
                    此验证链接将在24小时后过期。如果您没有注册此账户，请忽略此邮件。
                </p>
            </div>
            
            <div style="background: #e9ecef; padding: 20px; text-align: center; color: #666; font-size: 12px;">
                <p>© 2024 {current_app.config['APP_NAME']}. 保留所有权利。</p>
            </div>
        </div>
        """
        
        mail.send(msg)
        return True
    except Exception as e:
        print(f"发送邮件失败: {e}")
        return False

def send_password_reset_email(email, token):
    """发送密码重置邮件"""
    try:
        reset_url = f"{current_app.config['FRONTEND_URL']}/reset-password?token={token}"
        
        msg = Message(
            subject=f"重置您的{current_app.config['APP_NAME']}密码",
            sender=current_app.config['MAIL_USERNAME'],
            recipients=[email]
        )
        
        msg.html = f"""
        <div style="max-width: 600px; margin: 0 auto; font-family: Arial, sans-serif;">
            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; text-align: center;">
                <h1 style="color: white; margin: 0;">{current_app.config['APP_NAME']}</h1>
            </div>
            
            <div style="padding: 30px; background: #f8f9fa;">
                <h2 style="color: #333; margin-bottom: 20px;">密码重置请求</h2>
                
                <p style="color: #666; line-height: 1.6; margin-bottom: 25px;">
                    我们收到了您的密码重置请求。如果这是您本人操作，请点击下方按钮重置密码：
                </p>
                
                <div style="text-align: center; margin: 30px 0;">
                    <a href="{reset_url}" 
                       style="background: #dc3545; color: white; padding: 12px 30px; text-decoration: none; border-radius: 5px; display: inline-block; font-weight: bold;">
                        重置密码
                    </a>
                </div>
                
                <p style="color: #999; font-size: 14px; margin-top: 25px;">
                    如果按钮无法点击，请复制以下链接到浏览器地址栏：<br>
                    <a href="{reset_url}" style="color: #dc3545; word-break: break-all;">{reset_url}</a>
                </p>
                
                <p style="color: #999; font-size: 14px; margin-top: 20px;">
                    此重置链接将在1小时后过期。如果您没有请求重置密码，请忽略此邮件。
                </p>
            </div>
            
            <div style="background: #e9ecef; padding: 20px; text-align: center; color: #666; font-size: 12px;">
                <p>© 2024 {current_app.config['APP_NAME']}. 保留所有权利。</p>
            </div>
        </div>
        """
        
        mail.send(msg)
        return True
    except Exception as e:
        print(f"发送邮件失败: {e}")
        return False

def send_quota_notification_email(email, usage_info):
    """发送配额使用通知邮件"""
    try:
        msg = Message(
            subject=f"{current_app.config['APP_NAME']} - 配额使用提醒",
            sender=current_app.config['MAIL_USERNAME'],
            recipients=[email]
        )
        
        msg.html = f"""
        <div style="max-width: 600px; margin: 0 auto; font-family: Arial, sans-serif;">
            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; text-align: center;">
                <h1 style="color: white; margin: 0;">{current_app.config['APP_NAME']}</h1>
            </div>
            
            <div style="padding: 30px; background: #f8f9fa;">
                <h2 style="color: #333; margin-bottom: 20px;">配额使用提醒</h2>
                
                <p style="color: #666; line-height: 1.6; margin-bottom: 25px;">
                    您今日的功能使用情况：
                </p>
                
                <div style="background: white; padding: 20px; border-radius: 8px; margin: 20px 0;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <tr style="border-bottom: 1px solid #eee;">
                            <td style="padding: 10px; font-weight: bold;">功能</td>
                            <td style="padding: 10px; font-weight: bold;">已使用</td>
                            <td style="padding: 10px; font-weight: bold;">配额</td>
                        </tr>
                        <tr style="border-bottom: 1px solid #eee;">
                            <td style="padding: 10px;">图片上传</td>
                            <td style="padding: 10px;">{usage_info.get('image_upload', 0)}</td>
                            <td style="padding: 10px;">{usage_info.get('image_upload_quota', 'N/A')}</td>
                        </tr>
                        <tr style="border-bottom: 1px solid #eee;">
                            <td style="padding: 10px;">AI提示词生成</td>
                            <td style="padding: 10px;">{usage_info.get('prompt_generation', 0)}</td>
                            <td style="padding: 10px;">{usage_info.get('prompt_generation_quota', 'N/A')}</td>
                        </tr>
                        <tr style="border-bottom: 1px solid #eee;">
                            <td style="padding: 10px;">AI图片生成</td>
                            <td style="padding: 10px;">{usage_info.get('image_generation', 0)}</td>
                            <td style="padding: 10px;">{usage_info.get('image_generation_quota', 'N/A')}</td>
                        </tr>
                    </table>
                </div>
                
                <p style="color: #666; line-height: 1.6; margin-top: 25px;">
                    如需更多配额，请考虑升级您的订阅计划。
                </p>
            </div>
            
            <div style="background: #e9ecef; padding: 20px; text-align: center; color: #666; font-size: 12px;">
                <p>© 2024 {current_app.config['APP_NAME']}. 保留所有权利。</p>
            </div>
        </div>
        """
        
        mail.send(msg)
        return True
    except Exception as e:
        print(f"发送邮件失败: {e}")
        return False

def generate_verification_token():
    """生成验证令牌"""
    return secrets.token_urlsafe(32)
