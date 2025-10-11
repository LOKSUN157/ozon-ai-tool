from flask import Flask, request, jsonify, send_from_directory, send_file
from flask_cors import CORS
from flask_jwt_extended import JWTManager, jwt_required, create_access_token, get_jwt_identity
from dotenv import load_dotenv
import os
import base64
import io
from PIL import Image, ImageEnhance, ImageDraw, ImageFont
import cv2
import numpy as np
from openai import OpenAI
import uuid
import time
from datetime import datetime, timedelta

# 导入自定义模块
from models import db, User, UsageRecord, EmailVerification
from email_service import mail, send_verification_email, send_password_reset_email, generate_verification_token

# 加载环境变量
load_dotenv()

app = Flask(__name__, static_folder='static', static_url_path='')
CORS(app)

# 配置
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key')
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'dev-jwt-secret')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///ozon_ai_tool.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# 邮件配置
app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.getenv('MAIL_USE_TLS', 'True').lower() == 'true'
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD', '')
app.config['APP_NAME'] = os.getenv('APP_NAME', 'Ozon AI 首图制作工具')
app.config['FRONTEND_URL'] = os.getenv('FRONTEND_URL', 'http://localhost:5001')

# 初始化扩展
db.init_app(app)
jwt = JWTManager(app)
mail.init_app(app)

# 配置上传文件夹
UPLOAD_FOLDER = 'uploads'
PROCESSED_FOLDER = 'processed'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PROCESSED_FOLDER, exist_ok=True)

# 初始化OpenAI客户端
client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

def save_base64_image(base64_string, folder, filename):
    """保存base64编码的图片"""
    try:
        if ',' in base64_string:
            base64_string = base64_string.split(',')[1]
        
        image_data = base64.b64decode(base64_string)
        image = Image.open(io.BytesIO(image_data))
        
        filepath = os.path.join(folder, filename)
        image.save(filepath)
        return filepath
    except Exception as e:
        print(f"Error saving image: {e}")
        return None

# 创建数据库表
with app.app_context():
    db.create_all()

# 认证相关路由
@app.route('/api/auth/register', methods=['POST'])
def register():
    """用户注册"""
    try:
        data = request.get_json()
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')
        
        if not email or not password:
            return jsonify({'error': '邮箱和密码不能为空'}), 400
        
        if len(password) < 6:
            return jsonify({'error': '密码长度至少6位'}), 400
        
        # 检查邮箱是否已存在
        if User.query.filter_by(email=email).first():
            return jsonify({'error': '该邮箱已被注册'}), 400
        
        # 创建新用户
        user = User(email=email)
        user.set_password(password)
        
        # 生成验证令牌
        verification_token = generate_verification_token()
        user.verification_token = verification_token
        
        db.session.add(user)
        db.session.commit()
        
        # 发送验证邮件
        if app.config['MAIL_USERNAME']:  # 只有配置了邮件服务才发送
            send_verification_email(email, verification_token)
            message = '注册成功！请检查您的邮箱并点击验证链接。'
        else:
            # 开发环境下直接验证
            user.is_verified = True
            db.session.commit()
            message = '注册成功！（开发模式：已自动验证）'
        
        return jsonify({
            'message': message,
            'user_id': user.id
        }), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/auth/login', methods=['POST'])
def login():
    """用户登录"""
    try:
        data = request.get_json()
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')
        
        if not email or not password:
            return jsonify({'error': '邮箱和密码不能为空'}), 400
        
        user = User.query.filter_by(email=email).first()
        
        if not user or not user.check_password(password):
            return jsonify({'error': '邮箱或密码错误'}), 401
        
        if not user.is_verified:
            return jsonify({'error': '请先验证您的邮箱'}), 401
        
        # 更新最后登录时间
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        # 创建访问令牌
        access_token = create_access_token(identity=user.id)
        
        # 获取用户配额信息
        quota = user.get_daily_quota()
        usage = user.get_today_usage()
        
        return jsonify({
            'access_token': access_token,
            'user': {
                'id': user.id,
                'email': user.email,
                'subscription_type': user.subscription_type,
                'quota': quota,
                'today_usage': {
                    'image_upload': usage.image_upload,
                    'prompt_generation': usage.prompt_generation,
                    'image_generation': usage.image_generation,
                    'watermark_removal': usage.watermark_removal,
                    'image_optimization': usage.image_optimization
                }
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/auth/verify-email', methods=['POST'])
def verify_email():
    """验证邮箱"""
    try:
        data = request.get_json()
        token = data.get('token', '')
        
        if not token:
            return jsonify({'error': '验证令牌不能为空'}), 400
        
        user = User.query.filter_by(verification_token=token).first()
        
        if not user:
            return jsonify({'error': '无效的验证令牌'}), 400
        
        user.is_verified = True
        user.verification_token = None
        db.session.commit()
        
        return jsonify({'message': '邮箱验证成功！'}), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/user/profile', methods=['GET'])
@jwt_required()
def get_user_profile():
    """获取用户资料"""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user:
            return jsonify({'error': '用户不存在'}), 404
        
        quota = user.get_daily_quota()
        usage = user.get_today_usage()
        
        return jsonify({
            'user': {
                'id': user.id,
                'email': user.email,
                'subscription_type': user.subscription_type,
                'created_at': user.created_at.isoformat(),
                'quota': quota,
                'today_usage': {
                    'image_upload': usage.image_upload,
                    'prompt_generation': usage.prompt_generation,
                    'image_generation': usage.image_generation,
                    'watermark_removal': usage.watermark_removal,
                    'image_optimization': usage.image_optimization
                }
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# 前端路由
@app.route('/')
def index():
    """提供前端应用"""
    return send_file('static/index.html')

@app.route('/<path:path>')
def static_files(path):
    """提供静态文件"""
    try:
        return send_from_directory('static', path)
    except:
        # 如果文件不存在，返回index.html（用于SPA路由）
        return send_file('static/index.html')

# API路由（需要认证）
@app.route('/api/upload', methods=['POST'])
@jwt_required()
def upload_image():
    """处理图片上传"""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user.can_use_feature('image_upload'):
            return jsonify({'error': '今日图片上传配额已用完'}), 429
        
        data = request.get_json()
        if 'image' not in data:
            return jsonify({'error': 'No image data provided'}), 400
        
        # 生成唯一文件名
        filename = f"{uuid.uuid4()}.png"
        filepath = save_base64_image(data['image'], UPLOAD_FOLDER, filename)
        
        if filepath:
            # 使用配额
            user.use_feature('image_upload')
            
            return jsonify({
                'message': 'Image uploaded successfully',
                'filename': filename,
                'filepath': f'/api/uploads/{filename}'
            }), 200
        else:
            return jsonify({'error': 'Failed to save image'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/generate_prompts', methods=['POST'])
@jwt_required()
def generate_prompts():
    """生成AI场景提示词"""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user.can_use_feature('prompt_generation'):
            return jsonify({'error': '今日AI提示词生成配额已用完'}), 429
        
        data = request.get_json()
        filename = data.get('filename')
        
        if not filename:
            return jsonify({'error': 'No filename provided'}), 400
        
        # 默认提示词
        prompts = [
            "现代简约客厅场景，温暖的灯光氛围，商品放置在舒适的沙发旁边，体现居家温馨感，俄式装修风格",
            "俄式传统书房环境，木质书桌上的商品散发柔和光线，营造专注学习的氛围，展现品质生活",
            "时尚办公空间，商品作为桌面装饰的亮点，展现现代都市生活品味，符合俄罗斯消费者审美"
        ]
        
        # 尝试使用OpenAI生成更个性化的提示词
        try:
            response = client.chat.completions.create(
                model="gpt-4.1-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个专业的跨境电商视觉设计师，专门为俄罗斯市场制作商品头图。请根据商品特点生成3个贴合俄罗斯消费者审美偏好的场景提示词。"
                    },
                    {
                        "role": "user",
                        "content": f"请为这个商品生成3个用于AI制作头图的中文场景提示词，要求：1.贴合俄罗斯消费者审美偏好 2.画面简洁美观 3.能突出商品特点 4.适合电商平台展示。请直接返回3个提示词，每行一个。"
                    }
                ],
                max_tokens=500,
                temperature=0.7
            )
            
            ai_prompts = response.choices[0].message.content.strip().split('\n')
            ai_prompts = [prompt.strip() for prompt in ai_prompts if prompt.strip()]
            
            if len(ai_prompts) >= 3:
                prompts = ai_prompts[:3]
        except Exception as e:
            print(f"OpenAI API error: {e}")
        
        # 使用配额
        user.use_feature('prompt_generation')
        
        return jsonify({
            'prompts': prompts
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/generate_images', methods=['POST'])
@jwt_required()
def generate_images():
    """生成AI头图"""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user.can_use_feature('image_generation'):
            return jsonify({'error': '今日AI图片生成配额已用完'}), 429
        
        data = request.get_json()
        filename = data.get('filename')
        prompt = data.get('prompt')
        
        if not filename or not prompt:
            return jsonify({'error': 'Missing filename or prompt'}), 400
        
        # 读取原始图片
        original_path = os.path.join(UPLOAD_FOLDER, filename)
        if not os.path.exists(original_path):
            return jsonify({'error': 'Original image not found'}), 404
        
        # 生成多张AI图片
        generated_images = []
        
        # 创建模拟的生成图片（在实际应用中这里会调用DALL-E API）
        for i in range(3):
            original_img = Image.open(original_path)
            
            # 调整为3:4比例
            width, height = original_img.size
            target_ratio = 3/4
            new_height = int(width / target_ratio)
            
            # 创建新画布
            new_img = Image.new('RGB', (width, new_height), color=(240, 240, 240))
            
            # 将原图放在中央
            y_offset = (new_height - height) // 2
            if y_offset > 0:
                new_img.paste(original_img, (0, y_offset))
            else:
                # 如果原图太高，裁剪
                crop_height = new_height
                crop_y = (height - crop_height) // 2
                cropped_img = original_img.crop((0, crop_y, width, crop_y + crop_height))
                new_img.paste(cropped_img, (0, 0))
            
            # 添加一些效果来模拟不同的生成结果
            enhancer = ImageEnhance.Brightness(new_img)
            new_img = enhancer.enhance(0.9 + i * 0.1)
            
            generated_filename = f"generated_{user_id}_{uuid.uuid4()}_{i}.png"
            generated_path = os.path.join(PROCESSED_FOLDER, generated_filename)
            new_img.save(generated_path)
            generated_images.append(f'/api/processed/{generated_filename}')
        
        # 使用配额
        user.use_feature('image_generation')
        
        return jsonify({
            'images': generated_images
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/remove_watermark', methods=['POST'])
@jwt_required()
def remove_watermark():
    """去水印处理"""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        if not user.can_use_feature('watermark_removal'):
            return jsonify({'error': '今日去水印配额已用完'}), 429
        
        data = request.get_json()
        image_path = data.get('image_path')
        
        if not image_path:
            return jsonify({'error': 'No image path provided'}), 400
        
        # 从路径中提取文件名
        filename = os.path.basename(image_path)
        source_path = os.path.join(PROCESSED_FOLDER, filename)
        
        if not os.path.exists(source_path):
            return jsonify({'error': 'Image not found'}), 404
        
        # 简单的去水印处理
        img = cv2.imread(source_path)
        
        # 使用inpainting技术去除水印（假设水印在右下角）
        height, width = img.shape[:2]
        
        # 创建mask（假设水印在右下角区域）
        mask = np.zeros((height, width), np.uint8)
        mask[int(height*0.85):height, int(width*0.7):width] = 255
        
        # 使用inpainting去除水印
        result = cv2.inpaint(img, mask, 3, cv2.INPAINT_TELEA)
        
        # 保存处理后的图片
        watermark_removed_filename = f"no_watermark_{user_id}_{uuid.uuid4()}.png"
        watermark_removed_path = os.path.join(PROCESSED_FOLDER, watermark_removed_filename)
        cv2.imwrite(watermark_removed_path, result)
        
        # 使用配额
        user.use_feature('watermark_removal')
        
        return jsonify({
            'image': f'/api/processed/{watermark_removed_filename}'
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/optimize_image', methods=['POST'])
@jwt_required()
def optimize_image():
    """图片优化处理"""
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        
        # 图片优化功能对所有用户免费
        
        data = request.get_json()
        image_path = data.get('image_path')
        brightness = data.get('brightness', 100)
        contrast = data.get('contrast', 100)
        overlay_text = data.get('overlay_text', '')
        
        if not image_path:
            return jsonify({'error': 'No image path provided'}), 400
        
        # 从路径中提取文件名
        filename = os.path.basename(image_path)
        source_path = os.path.join(PROCESSED_FOLDER, filename)
        
        if not os.path.exists(source_path):
            return jsonify({'error': 'Image not found'}), 404
        
        # 打开图片
        img = Image.open(source_path)
        
        # 调整亮度
        if brightness != 100:
            enhancer = ImageEnhance.Brightness(img)
            img = enhancer.enhance(brightness / 100.0)
        
        # 调整对比度
        if contrast != 100:
            enhancer = ImageEnhance.Contrast(img)
            img = enhancer.enhance(contrast / 100.0)
        
        # 添加文字
        if overlay_text:
            draw = ImageDraw.Draw(img)
            
            # 尝试使用系统字体，如果失败则使用默认字体
            try:
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40)
            except:
                font = ImageFont.load_default()
            
            # 计算文字位置（底部居中）
            bbox = draw.textbbox((0, 0), overlay_text, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            
            x = (img.width - text_width) // 2
            y = img.height - text_height - 20
            
            # 添加文字阴影
            draw.text((x+2, y+2), overlay_text, font=font, fill=(0, 0, 0, 128))
            # 添加主文字
            draw.text((x, y), overlay_text, font=font, fill=(255, 255, 255, 255))
        
        # 保存优化后的图片
        optimized_filename = f"optimized_{user_id}_{uuid.uuid4()}.png"
        optimized_path = os.path.join(PROCESSED_FOLDER, optimized_filename)
        img.save(optimized_path)
        
        return jsonify({
            'image': f'/api/processed/{optimized_filename}'
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/uploads/<filename>')
def uploaded_file(filename):
    """提供上传文件的访问"""
    return send_from_directory(UPLOAD_FOLDER, filename)

@app.route('/api/processed/<filename>')
def processed_file(filename):
    """提供处理后文件的访问"""
    return send_from_directory(PROCESSED_FOLDER, filename)

@app.route('/health')
def health_check():
    """健康检查"""
    return jsonify({'status': 'healthy'}), 200

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)
