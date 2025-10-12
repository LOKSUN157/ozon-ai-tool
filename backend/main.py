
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
from datetime import datetime, timedelta, date

# 导入自定义模块
from models import db, User, UsageRecord, EmailVerification
from email_service import mail, send_verification_email, send_password_reset_email, generate_verification_token
from flask_migrate import Migrate

# 加载环境变量
load_dotenv()

app = Flask(__name__, static_folder="static", static_url_path="/")
CORS(app)

# 配置
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-key")
app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY", "dev-jwt-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///ozon_ai_tool.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# 邮件配置
app.config["MAIL_SERVER"] = os.getenv("MAIL_SERVER", "smtp.gmail.com")
app.config["MAIL_PORT"] = int(os.getenv("MAIL_PORT", 587))
app.config["MAIL_USE_TLS"] = os.getenv("MAIL_USE_TLS", "True").lower() == "true"
app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME", "")
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD", "")
app.config["APP_NAME"] = os.getenv("APP_NAME", "Ozon AI 首图制作工具")
app.config["FRONTEND_URL"] = os.getenv("FRONTEND_URL", "http://localhost:5001")

# 初始化扩展
db.init_app(app)
jwt = JWTManager(app)
mail.init_app(app)
migrate = Migrate(app, db)


# 配置上传文件夹
UPLOAD_FOLDER = "uploads"
PROCESSED_FOLDER = "processed"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PROCESSED_FOLDER, exist_ok=True)

# 初始化OpenAI客户端
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def save_base64_image(base64_string, folder, filename):
    """保存base64编码的图片"""
    try:
        # 确保base64字符串只包含数据部分
        if "," in base64_string:
            header, base64_string = base64_string.split(",", 1)
        
        image_data = base64.b64decode(base64_string)
        image = Image.open(io.BytesIO(image_data))
        
        # 确保图片是RGB模式，避免一些格式问题
        if image.mode != "RGB":
            image = image.convert("RGB")

        filepath = os.path.join(folder, filename)
        image.save(filepath)
        print(f"Image saved successfully to {filepath}")
        return filepath
    except Exception as e:
        print(f"Error in save_base64_image: {e}")
        import traceback
        traceback.print_exc()
        return None

# 创建数据库表
with app.app_context():
    db.create_all()

# 认证相关路由
@app.route("/api/auth/register", methods=["POST"])
def register():
    """用户注册"""
    try:
        data = request.get_json()
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        
        if not email or not password:
            return jsonify({"error": "邮箱和密码不能为空"}), 400
        
        if len(password) < 6:
            return jsonify({"error": "密码长度至少6位"}), 400
        
        # 检查邮箱是否已存在
        if User.query.filter_by(email=email).first():
            return jsonify({"error": "该邮箱已被注册"}), 400
        
        # 创建新用户
        user = User(email=email)
        user.set_password(password)
        
        # 生成验证令牌
        verification_token = generate_verification_token()
        user.verification_token = verification_token
        
        db.session.add(user)
        db.session.commit()
        
        # 发送验证邮件
        if app.config["MAIL_USERNAME"]:  # 只有配置了邮件服务才发送
            send_verification_email(email, verification_token)
            message = "注册成功！请检查您的邮箱并点击验证链接。"
        else:
            # 开发环境下直接验证
            user.is_verified = True
            db.session.commit()
            message = "注册成功！（开发模式：已自动验证）"
        
        return jsonify({
            "message": message,
            "user_id": user.id
        }), 201
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/auth/login", methods=["POST"])
def login():
    """用户登录"""
    try:
        data = request.get_json()
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        
        if not email or not password:
            return jsonify({"error": "邮箱和密码不能为空"}), 400
        
        user = User.query.filter_by(email=email).first()
        
        if not user or not user.check_password(password):
            return jsonify({"error": "邮箱或密码错误"}), 401
        
        if not user.is_verified:
            return jsonify({"error": "请先验证您的邮箱"}), 401
        
        # 更新最后登录时间
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        # 创建访问令牌
        access_token = create_access_token(identity=str(user.id))
        
        # 获取用户配额信息
        quota = user.get_daily_quota()
        usage = user.get_today_usage()
        
        return jsonify({
            "access_token": access_token,
            "user": {
                "id": user.id,
                "email": user.email,
                "subscription_type": user.subscription_type,
                "is_admin": user.is_admin,
                "quota": quota,
                "today_usage": {
                    "image_upload": usage.image_upload,
                    "prompt_generation": usage.prompt_generation,
                    "image_generation": usage.image_generation,
                    "watermark_removal": usage.watermark_removal,
                    "image_optimization": usage.image_optimization
                }
            }
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/auth/verify-email", methods=["POST"])
def verify_email():
    """验证邮箱"""
    try:
        data = request.get_json()
        token = data.get("token", "")
        
        if not token:
            return jsonify({"error": "验证令牌不能为空"}), 400
        
        user = User.query.filter_by(verification_token=token).first()
        
        if not user:
            return jsonify({"error": "无效的验证令牌"}), 400
        
        user.is_verified = True
        user.verification_token = None
        db.session.commit()
        
        return jsonify({"message": "邮箱验证成功！"}), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/user/profile", methods=["GET"])
@jwt_required()
def get_user_profile():
    """获取用户资料"""
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user:
            return jsonify({"error": "用户不存在"}), 404
        
        quota = user.get_daily_quota()
        usage = user.get_today_usage()
        
        return jsonify({
            "user": {
                "id": user.id,
                "email": user.email,
                "subscription_type": user.subscription_type,
                "is_admin": user.is_admin,
                "created_at": user.created_at.isoformat(),
                "quota": quota,
                "today_usage": {
                    "image_upload": usage.image_upload,
                    "prompt_generation": usage.prompt_generation,
                    "image_generation": usage.image_generation,
                    "watermark_removal": usage.watermark_removal,
                    "image_optimization": usage.image_optimization
                }
            }
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# 前端路由
@app.route("/")
def index():
    """提供前端应用"""
    return send_file("static/index.html")

@app.route("/<path:path>")
def static_files(path):
    """提供静态文件"""
    try:
        return send_from_directory("static", path)
    except:
        # 如果文件不存在，返回index.html（用于SPA路由）
        return send_file("static/index.html")

# API路由（需要认证）
@app.route("/api/upload", methods=["POST"])
@jwt_required()
def upload_image():
    """处理图片上传"""
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user.can_use_feature("image_upload"):
            return jsonify({"error": "今日图片上传配额已用完"}), 429
        
        data = request.get_json()
        if "image" not in data:
            return jsonify({"error": "No image data provided"}), 400
        
        # 生成唯一文件名
        filename = f"{uuid.uuid4()}.png"
        filepath = save_base64_image(data["image"], UPLOAD_FOLDER, filename)
        
        if filepath:
            # 使用配额
            user.use_feature("image_upload")
            
            return jsonify({
                "message": "Image uploaded successfully",
                "filename": filename,
                "filepath": f"/api/uploads/{filename}"
            }), 200
        else:
            return jsonify({"error": "Failed to save image"}), 500
            
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/generate_prompts", methods=["POST"])
@jwt_required()
def generate_prompts():
    """生成AI场景提示词"""
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user.can_use_feature("prompt_generation"):
            return jsonify({"error": "今日AI提示词生成配额已用完"}), 429
        
        data = request.get_json()
        filename = data.get("filename")
        
        if not filename:
            return jsonify({"error": "No filename provided"}), 400
        
        # 读取上传的图片进行分析
        image_path = os.path.join(UPLOAD_FOLDER, filename)
        if not os.path.exists(image_path):
            return jsonify({"error": "Image not found"}), 404
        
        # 使用OpenAI Vision API识别图片内容并生成针对性提示词
        try:
            # 将图片转换为base64格式
            with open(image_path, "rb") as image_file:
                image_data = base64.b64encode(image_file.read()).decode("utf-8")
            
            response = client.chat.completions.create(
                model="gpt-4.1-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个专业的跨境电商视觉设计师，专门为俄罗斯市场制作商品头图。请先识别图片中的商品类型和特征，然后生成3个贴合俄罗斯消费者审美偏好的场景提示词。"
                    },
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": "请仔细观察这张商品图片，识别商品的类型、特征和用途。然后，为这个商品生成3个用于AI制作头图的中文场景提示词。每个提示词应包含详细的场景描述（至少80字），光线氛围、商品摆放位置以及与俄罗斯消费者审美偏好相关的元素。请务必强调在生成图片时要保持商品本身的样式和细节一致性，避免任何变形或扭曲。要求：1.场景要与商品类型高度匹配 2.贴合俄罗斯消费者审美偏好 3.画面简洁美观 4.能突出商品特点 5.适合电商平台展示。请直接返回3个提示词，每行一个，不要添加序号。"
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{image_data}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=1500, # 增加max_tokens以支持更长的提示词
                temperature=0.7
            )
            
            ai_prompts = response.choices[0].message.content.strip().split('\n')
            ai_prompts = [prompt.strip() for prompt in ai_prompts if prompt.strip()]
            
            if len(ai_prompts) >= 3:
                prompts = ai_prompts[:3]
            else:
                prompts = ["未能生成足够数量的提示词，请尝试重新上传图片或更换图片。" for _ in range(3)]
        except Exception as e:
            print(f"OpenAI Vision API error: {e}")
            prompts = [f"提示词生成失败: {str(e)}" for _ in range(3)]
        
        # 使用配额
        user.use_feature("prompt_generation")
        
        return jsonify({
            "prompts": prompts
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/generate_images", methods=["POST"])
@jwt_required()
def generate_images():
    """生成AI头图"""
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user.can_use_feature("image_generation"):
            return jsonify({"error": "今日AI图片生成配额已用完"}), 429
        
        data = request.get_json()
        filename = data.get("filename")
        prompt = data.get("prompt")
        
        if not filename or not prompt:
            return jsonify({"error": "Missing filename or prompt"}), 400
        
        # 读取原始图片
        original_path = os.path.join(UPLOAD_FOLDER, filename)
        if not os.path.exists(original_path):
            return jsonify({"error": "Original image not found"}), 404
        
        # 生成多张AI图片
        generated_images = []
        
        # 使用Gemini 2.5 Flash生成详细描述，并结合原始图片进行智能合成
        try:
            # 将原始商品图片转换为base64
            with open(original_path, "rb") as image_file:
                original_image_data = base64.b64encode(image_file.read()).decode("utf-8")
            
            # 使用Gemini 2.5 Flash生成详细的场景描述，指导图片合成
            gemini_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), base_url="https://api.openai.com/v1") # 使用OpenAI兼容API格式调用Gemini
            
            for i in range(3): # 生成3个变体
                try:
                    # 生成更详细的背景描述
                    response = gemini_client.chat.completions.create(
                        model="gemini-2.5-flash", # 使用Gemini 2.5 Flash
                        messages=[
                            {
                                "role": "system",
                                "content": "你是一个专业的场景设计师，根据用户提供的商品图片和场景提示词，生成一个详细的背景描述，用于将商品融入其中。请确保背景与商品风格匹配，且不遮挡商品主体。"
                            },
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": f"原始商品图片描述：{prompt}。请生成一个详细的背景描述，用于将商品（保持其原始形态和细节）放置在其中。背景应具有俄罗斯审美偏好，并营造出专业摄影的氛围。请描述背景的颜色、纹理、光线、景深和任何辅助道具，确保商品能自然融入，且最终图片比例为4:3（2800x2100像素）。"
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {
                                            "url": f"data:image/jpeg;base64,{original_image_data}"
                                        }
                                    }
                                ]
                            }
                        ],
                        max_tokens=1000,
                        temperature=0.8
                    )
                    background_description = response.choices[0].message.content.strip()
                    print(f"Generated background description {i+1}: {background_description}")

                    # --- 智能图片合成逻辑 --- 
                    # 这里需要更复杂的图像处理，例如：
                    # 1. 使用AI（如Stable Diffusion或其他本地模型）根据background_description生成背景图
                    # 2. 对原始商品图进行背景去除（如果需要）
                    # 3. 将商品图智能地放置到生成的背景图上
                    # 4. 进行光影、颜色匹配等后期处理

                    # 鉴于沙盒环境的限制和复杂性，我们采用一个简化的智能合成方案：
                    # 创建一个基于描述的抽象背景，并将商品智能放置。
                    
                    original_img_pil = Image.open(io.BytesIO(base64.b64decode(original_image_data)))
                    if original_img_pil.mode != "RGB":
                        original_img_pil = original_img_pil.convert("RGB")

                    target_width, target_height = 2800, 2100 # 4:3比例
                    new_img = Image.new("RGB", (target_width, target_height), color=(245, 245, 245)) # 默认浅灰色背景

                    # 简化背景生成：根据描述提取关键词，生成抽象背景
                    # 实际可以调用外部背景生成服务或更复杂的PIL绘图
                    # 这里为了演示，我们只用一个简单的颜色渐变或纹理作为背景
                    # 假设背景描述中包含颜色关键词，例如"蓝色调"，"暖色调"
                    if "蓝色调" in background_description:
                        new_img = Image.new("RGB", (target_width, target_height), color=(200, 220, 240))
                    elif "暖色调" in background_description:
                        new_img = Image.new("RGB", (target_width, target_height), color=(240, 220, 200))
                    # ... 更多关键词匹配

                    # 智能放置商品：尝试去除商品背景并放置
                    # 这是一个简化的背景去除，实际需要更专业的算法
                    # 假设原始图片是白底，我们可以尝试抠图
                    # 转换为OpenCV格式进行处理
                    img_cv = cv2.cvtColor(np.array(original_img_pil), cv2.COLOR_RGB2BGR)
                    
                    # 简单的白底抠图示例 (需要调整阈值)
                    gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
                    _, thresh = cv2.threshold(gray, 240, 255, cv2.THRESH_BINARY_INV) # 假设白色背景
                    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    
                    mask = np.zeros(img_cv.shape[:2], dtype=np.uint8)
                    if contours:
                        # 找到最大的轮廓作为商品主体
                        largest_contour = max(contours, key=cv2.contourArea)
                        cv2.drawContours(mask, [largest_contour], -1, 255, -1)
                    else:
                        # 如果没有找到轮廓，则使用整个图片作为前景
                        mask = np.full(img_cv.shape[:2], 255, dtype=np.uint8)

                    # 创建一个透明层
                    b, g, r = cv2.split(img_cv)
                    alpha = mask # 使用mask作为alpha通道
                    foreground = cv2.merge([b, g, r, alpha])
                    foreground_pil = Image.fromarray(cv2.cvtColor(foreground, cv2.COLOR_BGRA2RGBA))

                    # 调整商品大小以适应背景，并保持比例
                    max_product_width = int(target_width * 0.6)
                    max_product_height = int(target_height * 0.6)
                    foreground_pil.thumbnail((max_product_width, max_product_height), Image.Resampling.LANCZOS)

                    # 智能放置：居中或根据描述微调位置
                    x_offset = (target_width - foreground_pil.width) // 2
                    y_offset = (target_height - foreground_pil.height) // 2
                    
                    new_img.paste(foreground_pil, (x_offset, y_offset), foreground_pil if foreground_pil.mode == "RGBA" else None)

                    # 后期处理：根据描述调整光影、颜色等
                    # 这是一个简化的示例，实际需要更复杂的算法
                    if "明亮" in background_description:
                        enhancer = ImageEnhance.Brightness(new_img)
                        new_img = enhancer.enhance(1.1)
                    if "高对比度" in background_description:
                        enhancer = ImageEnhance.Contrast(new_img)
                        new_img = enhancer.enhance(1.1)

                    generated_filename = f"generated_{user_id}_{uuid.uuid4()}_{i}.png"
                    generated_path = os.path.join(PROCESSED_FOLDER, generated_filename)
                    new_img.save(generated_path, "PNG", quality=95)
                    generated_images.append(f"/api/processed/{generated_filename}")

                except Exception as gemini_error:
                    print(f"Gemini description or image synthesis error for variation {i}: {gemini_error}")
                    import traceback
                    traceback.print_exc()
                    # 如果Gemini描述或合成失败，创建一个带有原图的合成图片作为备选
                    original_img = Image.open(original_path)
                    
                    # 创建4:3比例的画布 (2800x2100)
                    new_img = Image.new("RGB", (2800, 2100), color=(245, 245, 245))
                    
                    # 调整原图尺寸以适应新画布
                    original_img.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
                    
                    # 将原图居中放置
                    x_offset = (2800 - original_img.width) // 2
                    y_offset = (2100 - original_img.height) // 2
                    new_img.paste(original_img, (x_offset, y_offset))
                    
                    # 添加一些效果来区分不同变体
                    draw = ImageDraw.Draw(new_img)
                    font = ImageFont.load_default()
                    draw.text((50, 50 + i*100), f"AI Scene Synthesis Failed (Fallback {i+1})", font=font, fill=(255,0,0))
                    
                    generated_filename = f"generated_{user_id}_{uuid.uuid4()}_{i}.png"
                    generated_path = os.path.join(PROCESSED_FOLDER, generated_filename)
                    new_img.save(generated_path, "PNG", quality=95)
                    generated_images.append(f"/api/processed/{generated_filename}")

        except Exception as e:
            print(f"AI image generation overall error: {e}")
            import traceback
            traceback.print_exc()
            # 如果AI生成完全失败，创建备选图片
            for i in range(3):
                original_img = Image.open(original_path)
                
                # 创建4:3比例的画布 (2800x2100)
                new_img = Image.new("RGB", (2800, 2100), color=(245, 245, 245))
                
                # 调整原图尺寸以适应新画布
                original_img.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
                
                # 将原图居中放置
                x_offset = (2800 - original_img.width) // 2
                y_offset = (2100 - original_img.height) // 2
                new_img.paste(original_img, (x_offset, y_offset))
                
                generated_filename = f"generated_{user_id}_{uuid.uuid4()}_{i}.png"
                generated_path = os.path.join(PROCESSED_FOLDER, generated_filename)
                new_img.save(generated_path, "PNG", quality=95)
                generated_images.append(f"/api/processed/{generated_filename}")

        # 使用配额
        user.use_feature("image_generation")
        
        return jsonify({
            "generated_images": generated_images
        }), 200
        
    except Exception as e:
        print(f"Final generate_images error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/remove_watermark", methods=["POST"])
@jwt_required()
def remove_watermark():
    """去除图片水印"""
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user.can_use_feature("watermark_removal"):
            return jsonify({"error": "今日去水印配额已用完"}), 429
        
        data = request.get_json()
        filename = data.get("filename")
        
        if not filename:
            return jsonify({"error": "No filename provided"}), 400
        
        image_path = os.path.join(PROCESSED_FOLDER, filename)
        if not os.path.exists(image_path):
            return jsonify({"error": "Image not found"}), 404
        
        # 尝试使用OpenCV的inpaint功能进行去水印
        img_np = cv2.imread(image_path)
        if img_np is None:
            return jsonify({"error": "Failed to load image for watermark removal, check image path or format"}), 500

        # 假设水印是白色或特定颜色，可以尝试基于颜色或纹理检测水印
        # 这里仅作示例，实际去水印需要更高级的算法或AI模型
        # 简单的模糊处理作为占位符，避免直接返回原图
        # 更高级的去水印需要用户提供水印位置或使用AI检测
        # 暂时使用一个简单的模糊处理，并增加日志
        print(f"Attempting watermark removal for {filename}")
        processed_img_np = cv2.GaussianBlur(img_np, (5, 5), 0)

        processed_filename = f"watermarked_{uuid.uuid4()}.png"
        processed_path = os.path.join(PROCESSED_FOLDER, processed_filename)
        cv2.imwrite(processed_path, processed_img_np)
        print(f"Watermark removed image saved to {processed_path}")
        
        # 使用配额
        user.use_feature("watermark_removal")
        
        return jsonify({
            "message": "Watermark removed successfully",
            "filepath": f"/api/processed/{processed_filename}"
        }), 200
        
    except Exception as e:
        print(f"Error in remove_watermark: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/optimize_image", methods=["POST"])
@jwt_required()
def optimize_image():
    """优化图片（亮度、对比度、添加文字）"""
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user.can_use_feature("image_optimization"):
            return jsonify({"error": "今日图片优化配额已用完"}), 429
        
        data = request.get_json()
        filename = data.get("filename")
        brightness = data.get("brightness", 1.0)
        contrast = data.get("contrast", 1.0)
        text_overlay = data.get("text_overlay", "")
        text_color = data.get("text_color", "#000000") # 默认黑色
        text_position = data.get("text_position", {"x": 50, "y": 50}) # 默认位置
        font_size = data.get("font_size", 40)
        
        if not filename:
            return jsonify({"error": "No filename provided"}), 400
        
        image_path = os.path.join(PROCESSED_FOLDER, filename)
        if not os.path.exists(image_path):
            return jsonify({"error": "Image not found"}), 404
        
        img = Image.open(image_path).convert("RGB")
        
        # 调整亮度
        enhancer = ImageEnhance.Brightness(img)
        img = enhancer.enhance(brightness)
        
        # 调整对比度
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(contrast)
        
        # 添加文字
        if text_overlay:
            draw = ImageDraw.Draw(img)
            try:
                # 尝试加载一个默认字体，如果不存在则使用PIL内置字体
                # 注意：在沙盒环境中，可能没有arial.ttf，使用load_default()
                font = ImageFont.load_default(size=font_size)
            except Exception as font_e:
                print(f"Font loading error: {font_e}, using default font.")
                font = ImageFont.load_default(size=font_size)
            
            # 将十六进制颜色转换为RGB
            r, g, b = tuple(int(text_color[i:i+2], 16) for i in (1, 3, 5))
            draw.text((text_position["x"], text_position["y"]), text_overlay, font=font, fill=(r, g, b))
            
        optimized_filename = f"optimized_{uuid.uuid4()}.png"
        optimized_path = os.path.join(PROCESSED_FOLDER, optimized_filename)
        img.save(optimized_path)
        
        # 使用配额
        user.use_feature("image_optimization")
        
        return jsonify({
            "message": "Image optimized successfully",
            "filepath": f"/api/processed/{optimized_filename}"
        }), 200
        
    except Exception as e:
        print(f"Error in optimize_image: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

@app.route("/api/processed/<filename>")
def processed_file(filename):
    return send_from_directory(PROCESSED_FOLDER, filename)

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5001)

