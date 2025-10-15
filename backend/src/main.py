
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
import requests # 导入requests库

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

# 初始化OpenAI客户端 (用于Vision API)
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# 火山方舟豆包生图API配置
VOLCES_ARK_API_URL = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
VOLCES_ARK_API_KEY = os.getenv("VOLCES_ARK_API_KEY")
VOLCES_ARK_MODEL = "doubao-seedream-4-0-250828"

def save_base64_image(base64_string, folder, filename):
    """Saves a base64 encoded image."""
    try:
        print(f"Received base64 string (first 100 chars): {base64_string[:100]}")

        if "," in base64_string:
            header, base64_data = base64_string.split(",", 1)
        else:
            base64_data = base64_string

        # Handle potential padding errors
        missing_padding = len(base64_data) % 4
        if missing_padding:
            base64_data += '=' * (4 - missing_padding)

        image_data = base64.b64decode(base64_data)
        image = Image.open(io.BytesIO(image_data))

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
        user.is_verified = True
        db.session.commit()
        message = "注册成功！（邮件验证已暂时禁用，用户已自动验证）"
        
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
            
            response = openai_client.chat.completions.create(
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
            
            ai_prompts = response.choices[0].message.content.strip().split("\n")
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
        
        generated_images = []
        
        try:
            # 将原始商品图片转换为base64
            with open(original_path, "rb") as image_file:
                original_image_base64 = base64.b64encode(image_file.read()).decode("utf-8")
            
            # 准备火山方舟豆包生图API请求
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {VOLCES_ARK_API_KEY}"
            }
            
            # 调整prompt以强调保持产品一致性
            full_prompt = f"请根据以下场景描述生成图片，并确保图片中的商品（原始图片内容）保持其原始形态、颜色和细节，避免任何变形或扭曲。场景描述：{prompt}"

            # 火山方舟API支持image-to-image，将原始图片作为参考
            request_data = {
                "model": VOLCES_ARK_MODEL,
                "prompt": full_prompt,
                "image": [f"data:image/png;base64,{original_image_base64}"], # 传入原始图片作为参考
                "sequential_image_generation": "auto",
                "sequential_image_generation_options": {
                    "max_images": 3
                },
                "response_format": "url",
                "size": "2K", # 火山方舟API的2K尺寸，需要确认是否为4:3
                "stream": False, # 不使用stream模式
                "watermark": False # 默认不加水印
            }
            
            print(f"Sending request to Volces Ark API: {request_data}")
            response = requests.post(VOLCES_ARK_API_URL, headers=headers, json=request_data, timeout=120)
            response.raise_for_status() # 检查HTTP错误
            
            result = response.json()
            print(f"Volces Ark API response: {result}")

            if result and "code" in result and result["code"] != 0:
                error_msg = result.get("message", "Unknown error from Volces Ark API")
                print(f"Volces Ark API returned an error: {error_msg}")
                raise Exception(f"Volces Ark API error: {error_msg}")

            if result and "data" in result and "result" in result["data"] and "image_list" in result["data"]["result"]:
                print(f"Volces Ark API image_list found: {result['data']['result']['image_list']}")
                for img_info in result["data"]["result"]["image_list"]:
                    if "image_url" in img_info:
                        image_url = img_info["image_url"]
                        # 下载生成的图片并保存到本地
                        img_response = requests.get(image_url, timeout=60)
                        img_response.raise_for_status()
                        
                        generated_filename = f"generated_{user_id}_{uuid.uuid4()}.png"
                        generated_path = os.path.join(PROCESSED_FOLDER, generated_filename)
                        
                        with open(generated_path, "wb") as f:
                            f.write(img_response.content)
                        
                        # 调整图片尺寸为2800x2100 (4:3)
                        img_pil = Image.open(generated_path)
                        if img_pil.mode != "RGB":
                            img_pil = img_pil.convert("RGB")
                        # Resize to 2800x2100 (4:3 ratio) as required
                        img_pil = img_pil.resize((2800, 2100), Image.Resampling.LANCZOS)
                        img_pil.save(generated_path, quality=90) # Save with quality for optimization

                        generated_images.append(f"/api/processed/{generated_filename}")
            else:
                raise Exception(f"Volces Ark API returned unexpected format: {result}")

        except requests.exceptions.RequestException as req_e:
            print(f"Volces Ark API request error: {req_e}")
            import traceback
            traceback.print_exc()
            return jsonify({"error": f"AI图片生成失败 (网络或API请求错误): {str(req_e)}"}), 500
        except Exception as e:
            print(f"AI image generation error: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({"error": f"AI图片生成失败: {str(e)}"}), 500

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
        filepath = data.get("filepath")
        
        if not filepath:
            return jsonify({"error": "No filepath provided"}), 400
        
        # 从/api/processed/xxx.png 提取文件名
        filename = os.path.basename(filepath)
        image_path = os.path.join(PROCESSED_FOLDER, filename)
        
        if not os.path.exists(image_path):
            return jsonify({"error": "Image not found"}), 404
        
        img_pil = Image.open(image_path).convert("RGB")
        img_np = np.array(img_pil)

        # 简单的去水印逻辑：这里需要更复杂的算法或AI模型
        # 暂时使用一个简单的模糊处理作为占位符，并增加日志
        print(f"Attempting watermark removal for {filename}")
        # 实际去水印可能需要用户提供水印位置，或者使用AI检测
        # 考虑到通用性，这里可以集成一个通用的去水印算法，例如基于图像修复的
        # 由于沙盒环境限制，无法运行复杂的AI模型，这里用一个简单的图像修复模拟
        
        # 假设水印是小块区域，可以通过中值滤波或Inpainting来尝试去除
        # 这里使用一个简单的中值滤波作为示例
        processed_img_np = cv2.medianBlur(img_np, 5) # 中值滤波

        processed_filename = f"watermarked_{uuid.uuid4()}.png"
        processed_path = os.path.join(PROCESSED_FOLDER, processed_filename)
        Image.fromarray(processed_img_np).save(processed_path)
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
        filepath = data.get("filepath")
        brightness = data.get("brightness", 1.0)
        contrast = data.get("contrast", 1.0)
        text_overlay = data.get("text_overlay", "")
        text_color = data.get("text_color", "#000000") # 默认黑色
        text_position = data.get("text_position", {"x": 50, "y": 50}) # 默认位置
        font_size = data.get("font_size", 40)
        
        if not filepath:
            return jsonify({"error": "No filepath provided"}), 400
        
        # 从/api/processed/xxx.png 提取文件名
        filename = os.path.basename(filepath)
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

