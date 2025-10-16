import os
import io
import uuid
import base64
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from flask_jwt_extended import JWTManager, jwt_required, get_jwt_identity
from PIL import Image
from models import User  # 假设已有
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

app = Flask(__name__)
CORS(app)
app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY", "dev_secret_key")
jwt = JWTManager(app)

UPLOAD_FOLDER = os.path.join(os.getcwd(), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# -------------------------------------------------
# ✅ 改进后的保存函数
# -------------------------------------------------
def save_base64_image(base64_string, folder, filename):
    """Saves a base64 encoded image safely with better validation."""
    try:
        print("🔹 正在保存图片...")
        print(f"Received base64 string (first 80 chars): {base64_string[:80]}")

        if not base64_string:
            raise ValueError("空的 base64 数据")

        # 拆解头部，例如 data:image/png;base64,xxxxxx
        if "," in base64_string:
            _, base64_data = base64_string.split(",", 1)
        else:
            base64_data = base64_string

        # 清理无效字符
        base64_data = base64_data.replace("\n", "").replace("\r", "").replace(" ", "")

        # 修正 Base64 padding
        missing_padding = len(base64_data) % 4
        if missing_padding:
            base64_data += "=" * (4 - missing_padding)

        # Base64 解码
        image_data = base64.b64decode(base64_data)
        print(f"✅ Base64 decoded successfully, size = {len(image_data)} bytes")

        # 尝试打开图片
        image = Image.open(io.BytesIO(image_data))
        image.load()  # 强制加载
        print(f"✅ Image format detected: {image.format}, mode: {image.mode}")

        # 转换模式为 RGB
        if image.mode != "RGB":
            image = image.convert("RGB")

        os.makedirs(folder, exist_ok=True)
        filepath = os.path.join(folder, filename)
        image.save(filepath, format="PNG")
        print(f"✅ Image saved to: {filepath}")

        return filepath

    except Exception as e:
        print(f"❌ Error in save_base64_image: {e}")
        import traceback
        traceback.print_exc()
        return None


# -------------------------------------------------
# ✅ 上传接口
# -------------------------------------------------
@app.route("/api/upload", methods=["POST"])
@jwt_required()
def upload_image():
    """处理图片上传"""
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)

        if not user:
            return jsonify({"error": "用户不存在"}), 401

        if not user.can_use_feature("image_upload"):
            return jsonify({"error": "今日图片上传配额已用完"}), 429

        data = request.get_json()
        if not data or "image" not in data:
            return jsonify({"error": "未提供图片数据"}), 400

        print(f"📥 收到图片上传请求，Base64 长度: {len(data['image'])}")

        filename = f"{uuid.uuid4()}.png"
        filepath = save_base64_image(data["image"], UPLOAD_FOLDER, filename)

        if filepath:
            user.use_feature("image_upload")
            return jsonify({
                "message": "图片上传成功",
                "filename": filename,
                "filepath": f"/api/uploads/{filename}"
            }), 200
        else:
            return jsonify({"error": "图片保存失败"}), 500

    except Exception as e:
        print("❌ 上传接口异常：", e)
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


# -------------------------------------------------
# ✅ 提供已上传文件的访问接口
# -------------------------------------------------
@app.route("/api/uploads/<path:filename>")
def get_uploaded_file(filename):
    """从上传目录返回图片"""
    try:
        return send_from_directory(UPLOAD_FOLDER, filename)
    except FileNotFoundError:
        return jsonify({"error": "文件不存在"}), 404


# -------------------------------------------------
# ✅ 启动 Flask（开发模式）
# -------------------------------------------------
if __name__ == "__main__":
    print("🚀 Flask 开发模式启动中...")
    print(f"📁 上传目录: {UPLOAD_FOLDER}")
    app.run(host="0.0.0.0", port=5000, debug=True)
