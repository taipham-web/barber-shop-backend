import os
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity, JWTManager
from flask_cors import CORS
# Import thêm timezone và datetime từ datetime
from datetime import datetime, timedelta, time as dt_time, timezone
from sqlalchemy import or_
from functools import wraps
from flask_jwt_extended import get_jwt
import time as time_module
import random
import string
import requests
from flasgger import Swagger # <-- THÊM MỚI

# ==============================================================================
# CẤU HÌNH ỨNG DỤNG
# ==============================================================================
app = Flask(__name__)
CORS(app)

# !!! THAY ĐỔI DÒNG NÀY VỚI THÔNG TIN DATABASE CỦA BẠN !!!
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'postgresql://phamhuynhtai:123456@localhost/barber_app_db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'default_secret_for_local_dev')
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(minutes=15)
app.config["JWT_REFRESH_TOKEN_EXPIRES"] = timedelta(days=30)
# !!! THÊM MÃ BÍ MẬT ĐỂ TẠO ADMIN !!!
app.config['ADMIN_SECRET_KEY'] = os.environ.get('ADMIN_SECRET_KEY')

# ==============================================================================
# CẤU HÌNH GOONG.IO VÀ SHOP
# ==============================================================================
app.config['GOONG_API_KEY'] = os.environ.get('GOONG_API_KEY', 'G4lkVGSvEvLVRONYW2lLWAl20tXU2mzsBpNjoJzS') 
app.config['SHOP_CONFIG'] = {
    'NAME': 'Nguyễn Chung Barber Shop',
    'ADDRESS': '52 Tân Lập, Đông Hoà, Dĩ An, Bình Dương',
    'LATITUDE': 10.87600,  # Vĩ độ
    'LONGITUDE': 106.80968, # Kinh độ
}
# ==============================================================================


# ==============================================================================
# CẤU HÌNH SWAGGER UI ( <-- THÊM MỚI )
# ==============================================================================
app.config['SWAGGER'] = {
    'title': 'Barber Shop API',
    'uiversion': 3,
    'version': '1.0.0',
    'description': 'Tài liệu API cho ứng dụng Barber Shop',
    # Cấu hình "Authorize" button để test các API cần JWT
    'securityDefinitions': {
        'Bearer': {
            'type': 'apiKey',
            'name': 'Authorization',
            'in': 'header',
            'description': 'Nhập JWT token với tiền tố Bearer. Ví dụ: "Bearer {token}"'
        }
    },
    'security': [
        {'Bearer': []}
    ],
    'tags': [
        {'name': 'Authentication', 'description': 'Endpoints đăng nhập, đăng ký, quên mật khẩu'},
        {'name': 'Public Data', 'description': 'Endpoints công khai lấy danh sách (thợ, dịch vụ)'},
        {'name': 'Shop & Maps', 'description': 'Endpoints lấy thông tin cửa hàng và chỉ đường'},
        {'name': 'User Actions', 'description': 'Endpoints cho người dùng đã đăng nhập (đặt lịch, xem lịch...)'},
        {'name': 'Payment', 'description': 'Endpoints xử lý thanh toán'},
        {'name': 'Barber Actions', 'description': 'Endpoints dành riêng cho thợ cắt tóc'},
        {'name': 'Admin Actions', 'description': 'Endpoints quản trị (CRUD Barbers, Services...)'},
    ]
}
# ==============================================================================


# ==============================================================================
# CẤU HÌNH NGÂN HÀNG MÔ PHỎNG
# ==============================================================================
BANK_CONFIG = {
    'BANK_NAME': 'Ngân hàng ABC',
    'ACCOUNT_NUMBER': '1234567890',
    'ACCOUNT_NAME': 'BARBER SHOP',
    'BRANCH': 'Chi nhánh Hà Nội'
}

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
jwt = JWTManager(app)
swagger = Swagger(app) # <-- THÊM MỚI

# ==============================================================================
# MODELS
# ==============================================================================
# (Toàn bộ phần Models của bạn giữ nguyên, tôi sẽ rút gọn ở đây cho dễ nhìn)
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    phone_number = db.Column(db.String(15), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())
    role = db.Column(db.String(20), nullable=False, default='user')
    appointments = db.relationship('Appointment', backref='user', lazy=True)
    def __init__(self, full_name, phone_number, password):
        self.full_name = full_name
        self.phone_number = phone_number
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

class Barber(db.Model):
    __tablename__ = 'barbers'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    avatar_url = db.Column(db.String(255))
    rating = db.Column(db.Numeric(3, 2), default=0.0)
    phone_number = db.Column(db.String(15), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())
    appointments = db.relationship('Appointment', backref='barber', lazy=True)
    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
    def check_password(self, password):
        if not self.password_hash: return False
        return bcrypt.check_password_hash(self.password_hash, password)
    def update_rating(self):
        from sqlalchemy import func
        avg_rating = db.session.query(func.avg(Rating.rating_value)).filter(Rating.barber_id == self.id).scalar()
        if avg_rating is not None: self.rating = round(float(avg_rating), 2)
        else: self.rating = 0.0
        db.session.commit()

appointment_services = db.Table('appointment_services',
    db.Column('appointment_id', db.Integer, db.ForeignKey('appointments.id'), primary_key=True),
    db.Column('service_id', db.Integer, db.ForeignKey('services.id'), primary_key=True)
)

class Service(db.Model):
    __tablename__ = 'services'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False)

class Appointment(db.Model):
    __tablename__ = 'appointments'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    barber_id = db.Column(db.Integer, db.ForeignKey('barbers.id'), nullable=False)
    services = db.relationship('Service', secondary=appointment_services, lazy='subquery', backref=db.backref('appointments', lazy=True))
    start_time = db.Column(db.DateTime(timezone=True), nullable=False)
    end_time = db.Column(db.DateTime(timezone=True), nullable=False)
    status = db.Column(db.String(20), nullable=False, default='pending')
    total_price = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())
    payment = db.relationship('Payment', backref='appointment', uselist=False, lazy=True)
    rating = db.relationship('Rating', backref='appointment', uselist=False, lazy=True)

class Payment(db.Model):
    __tablename__ = 'payments'
    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointments.id'), unique=True, nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    payment_method = db.Column(db.String(50), default='vietqr')
    status = db.Column(db.String(20), nullable=False, default='pending')
    transaction_id = db.Column(db.String(255), unique=True, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())

class Rating(db.Model):
    __tablename__ = 'ratings'
    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointments.id'), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    barber_id = db.Column(db.Integer, db.ForeignKey('barbers.id'), nullable=False)
    rating_value = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())

class PasswordResetToken(db.Model):
    __tablename__ = 'password_reset_tokens'
    id = db.Column(db.Integer, primary_key=True)
    phone_number = db.Column(db.String(15), nullable=False, index=True)
    otp_hash = db.Column(db.String(255), nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())
    used = db.Column(db.Boolean, default=False, nullable=False)
    def __init__(self, phone_number, otp):
        self.phone_number = phone_number
        self.otp_hash = bcrypt.generate_password_hash(otp).decode('utf-8')
        self.expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
        self.used = False
    def check_otp(self, otp):
        return bcrypt.check_password_hash(self.otp_hash, otp)
# ...
# ==============================================================================
# HELPER FUNCTIONS & DECORATORS
# ==============================================================================
# (Giữ nguyên toàn bộ phần Helper Functions & Decorators)
def barber_to_dict(barber):
    rating_value = float(barber.rating) if barber.rating is not None else 0.0
    return {"id": barber.id, "name": barber.name, "avatar_url": barber.avatar_url, "rating": rating_value}

def service_to_dict(service):
    return {"id": service.id, "name": service.name, "description": service.description, "price": float(service.price) if service.price else 0.0, "duration_minutes": service.duration_minutes}

def appointment_to_dict(appointment):
    return {
        "id": appointment.id, "user_id": appointment.user_id,
        "start_time": appointment.start_time.isoformat(), "end_time": appointment.end_time.isoformat(),
        "status": appointment.status, "total_price": float(appointment.total_price),
        "created_at": appointment.created_at.isoformat(),
        "barber": barber_to_dict(appointment.barber) if appointment.barber else None,
        "user": {"id": appointment.user.id, "full_name": appointment.user.full_name, "phone_number": appointment.user.phone_number} if appointment.user else None,
        "services": [service_to_dict(service) for service in appointment.services] if appointment.services else []
    }

def user_to_dict(user):
    if not user: return None
    return {"id": user.id, "full_name": user.full_name, "phone_number": user.phone_number, "role": user.role, "created_at": user.created_at.isoformat() if user.created_at else None}

def admin_required():
    def wrapper(fn):
        @wraps(fn)
        @jwt_required()
        def decorator(*args, **kwargs):
            claims = get_jwt()
            if claims.get('role') != 'admin': return jsonify(msg="Yêu cầu quyền admin!"), 403
            else: return fn(*args, **kwargs)
        return decorator
    return wrapper

def barber_required():
    def wrapper(fn):
        @wraps(fn)
        @jwt_required()
        def decorator(*args, **kwargs):
            claims = get_jwt()
            if claims.get('role') != 'barber': return jsonify(msg="Yêu cầu quyền barber!"), 403
            else: return fn(*args, **kwargs)
        return decorator
    return wrapper
# ...
# ==============================================================================
# BANK PAYMENT SIMULATION FUNCTIONS
# ==============================================================================
# (Giữ nguyên toàn bộ phần Bank Payment Simulation Functions)
def generate_transaction_id():
    timestamp = int(time_module.time() * 1000)
    random_str = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"TXN{timestamp}{random_str}"
def create_bank_payment(amount, description, appointment_id, service_name):
    try:
        transaction_id = generate_transaction_id()
        transfer_content = f"BARBERSHOP {appointment_id}"
        print(f"Tạo yêu cầu thanh toán ngân hàng cho lịch hẹn #{appointment_id}")
        return {
            'success': True, 'transaction_id': transaction_id,
            'bank_info': {
                'bank_name': BANK_CONFIG['BANK_NAME'], 'account_number': BANK_CONFIG['ACCOUNT_NUMBER'],
                'account_name': BANK_CONFIG['ACCOUNT_NAME'], 'branch': BANK_CONFIG['BRANCH'],
                'amount': int(amount), 'transfer_content': transfer_content, 'description': description
            },
            'qr_code_url': f"https://img.vietqr.io/image/{BANK_CONFIG['ACCOUNT_NUMBER']}-{BANK_CONFIG['ACCOUNT_NUMBER']}-compact2.png?amount={int(amount)}&addInfo={transfer_content}"
        }
    except Exception as e:
        print(f"Lỗi khi tạo thanh toán ngân hàng: {str(e)}")
        import traceback; traceback.print_exc()
        return {'success': False, 'error': f'Exception: {str(e)}'}
def simulate_payment_check(transaction_id):
    try:
        last_char = transaction_id[-1]
        if last_char.isdigit(): return int(last_char) % 2 == 0
        return False
    except: return False
# ...
# ==============================================================================
# API ENDPOINTS
# ==============================================================================

# ---------- AUTHENTICATION ----------

@app.route('/api/auth/register', methods=['POST'])
def register():
    """[Authentication] Đăng ký user
    ---
    tags: [Authentication]
    parameters:
      - in: body
        name: body
        description: Thông tin đăng ký
        schema:
          id: UserRegister
          required: [full_name, phone_number, password]
          properties:
            full_name:
              type: string
              example: "Nguyen Van A"
            phone_number:
              type: string
              example: "0909123456"
            password:
              type: string
              example: "123456"
    """
    #... (Giữ nguyên code)
    data = request.get_json()
    if not data or not data.get('phone_number') or not data.get('password') or not data.get('full_name'):
        return jsonify({"msg": "Thiếu thông tin cần thiết"}), 400
    if User.query.filter_by(phone_number=data['phone_number']).first():
        return jsonify({"msg": "Số điện thoại đã được đăng ký"}), 409
    new_user = User(full_name=data['full_name'], phone_number=data['phone_number'], password=data['password'])
    db.session.add(new_user)
    db.session.commit()
    return jsonify({"msg": "Đăng ký thành công"}), 201

@app.route('/api/auth/login', methods=['POST'])
def login():
    """[Authentication] Đăng nhập cho User
    Endpoint này cho phép người dùng (user) đăng nhập bằng SĐT và mật khẩu.
    ---
    tags: [Authentication]
    consumes: [application/json]
    parameters:
      - in: body
        name: body
        description: Thông tin đăng nhập của user
        schema:
          id: UserLogin
          required: [phone_number, password]
          properties:
            phone_number:
              type: string
              example: "0909123456"
            password:
              type: string
              example: "123456"
    responses:
      200: {description: Đăng nhập thành công, trả về tokens}
      401: {description: Số điện thoại hoặc mật khẩu không đúng}
    """
    data = request.get_json()
    if not data or not data.get('phone_number') or not data.get('password'):
        return jsonify({"msg": "Thiếu số điện thoại hoặc mật khẩu"}), 400
    
    user = User.query.filter_by(phone_number=data['phone_number']).first()
    if user and user.check_password(data['password']):
        access_token = create_access_token(
            identity=str(user.id), 
            additional_claims={'role': user.role}
        )
        refresh_token = create_refresh_token(
            identity=str(user.id),
            additional_claims={'role': user.role}
        )
        return jsonify({
            'access_token': access_token,
            'refresh_token': refresh_token,
            'role': user.role
        })
    
    return jsonify({"msg": "Số điện thoại hoặc mật khẩu không đúng"}), 401

@app.route('/api/auth/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh_token():
    """[Authentication] Lấy access token mới (Refresh)
    Yêu cầu Refresh Token trong Header
    ---
    tags: [Authentication]
    security:
      - Bearer: []
    """
    identity = get_jwt_identity()
    claims = get_jwt()
    role = claims.get('role')

    if not role:
        return jsonify({"msg": "Refresh token không hợp lệ (thiếu role)"}), 401
    new_access_token = None
    if role == 'barber':
        barber = Barber.query.get(identity)
        if not barber: return jsonify({"msg": "Không tìm thấy tài khoản thợ cắt tóc"}), 404
        if not barber.is_active: return jsonify({"msg": "Tài khoản thợ cắt tóc đã bị khóa"}), 403
        new_access_token = create_access_token(identity=identity, additional_claims={'role': 'barber', 'name': barber.name})
    elif role in ['user', 'admin']:
        user = User.query.get(identity)
        if not user: return jsonify({"msg": "Không tìm thấy người dùng"}), 404
        new_access_token = create_access_token(identity=identity, additional_claims={'role': user.role})
    else:
        return jsonify({"msg": "Role không xác định"}), 401
    
    return jsonify({'access_token': new_access_token})


@app.route('/api/auth/promote-to-admin', methods=['POST'])
def promote_to_admin():
    """[Authentication] Nâng cấp user thành Admin (dùng key bí mật)
    ---
    tags: [Authentication]
    parameters:
      - in: body
        name: body
        schema:
          id: PromoteAdmin
          required: [phone_number, admin_secret]
          properties:
            phone_number:
              type: string
              example: "0909123456"
            admin_secret:
              type: string
              example: "MA_BI_MAT_CUA_BAN"
    """
    data = request.get_json()
    phone_number = data.get('phone_number')
    secret_key = data.get('admin_secret')
    if not secret_key or secret_key != app.config['ADMIN_SECRET_KEY']:
        return jsonify({"msg": "Không được phép"}), 403
    if not phone_number:
        return jsonify({"msg": "Cần cung cấp số điện thoại của user"}), 400
    user = User.query.filter_by(phone_number=phone_number).first()
    if not user:
        return jsonify({"msg": "Không tìm thấy người dùng"}), 404
    user.role = 'admin'
    db.session.commit()
    return jsonify({"msg": f"Người dùng {user.full_name} đã trở thành admin."})

@app.route('/api/auth/barber/login', methods=['POST'])
def barber_login():
    """[Authentication] Đăng nhập cho Barber
    ---
    tags: [Authentication]
    parameters:
      - in: body
        name: body
        description: Thông tin đăng nhập của barber
        schema:
          id: BarberLogin
          required: [phone_number, password]
          properties:
            phone_number:
              type: string
              example: "0909000111"
            password:
              type: string
              example: "123456"
    """
    data = request.get_json()
    if not data or not data.get('phone_number') or not data.get('password'):
        return jsonify({"msg": "Thiếu số điện thoại hoặc mật khẩu"}), 400
    
    barber = Barber.query.filter_by(phone_number=data['phone_number']).first()
    if barber and barber.check_password(data['password']):
        if not barber.is_active:
            return jsonify({"msg": "Tài khoản đã bị vô hiệu hóa"}), 403
        
        access_token = create_access_token(identity=str(barber.id), additional_claims={'role': 'barber', 'name': barber.name})
        refresh_token = create_refresh_token(identity=str(barber.id), additional_claims={'role': 'barber'})
        return jsonify({
            'access_token': access_token, 'refresh_token': refresh_token,
            'barber': barber_to_dict(barber), 'role': 'barber'
        })
    return jsonify({"msg": "Số điện thoại hoặc mật khẩu không đúng"}), 401


@app.route('/api/auth/forgot-password', methods=['POST'])
def forgot_password():
    """[Authentication] Quên mật khẩu (Bước 1: Gửi SĐT, nhận OTP)
    ---
    tags: [Authentication]
    parameters:
      - in: body
        name: body
        schema:
          id: ForgotPassword
          required: [phone_number]
          properties:
            phone_number:
              type: string
              example: "0909123456"
    """
    phone_number = request.get_json().get('phone_number')
    if not phone_number:
        return jsonify({"msg": "Cần có số điện thoại"}), 400
    user = User.query.filter_by(phone_number=phone_number).first()
    barber = Barber.query.filter_by(phone_number=phone_number).first()
    if not user and not barber:
        print(f"Password reset requested for non-existent account: {phone_number}")
        return jsonify({"msg": "Nếu SĐT tồn tại, một OTP đã được gửi (mô phỏng)."}), 200
    PasswordResetToken.query.filter_by(phone_number=phone_number, used=False).update({"used": True})
    otp = str(random.randint(100000, 999999))
    new_token_entry = PasswordResetToken(phone_number=phone_number, otp=otp)
    db.session.add(new_token_entry)
    db.session.commit()
    print("--------------------------------------------------")
    print(f"--- MÔ PHỎNG GỬI OTP CHO {phone_number}: {otp} ---")
    print("--------------------------------------------------")
    return jsonify({"msg": "Một mã OTP (mô phỏng) đã được tạo và có hiệu lực 5 phút.", "otp_simulation": otp }), 200

@app.route('/api/auth/verify-otp', methods=['POST'])
def verify_otp():
    """[Authentication] Quên mật khẩu (Bước 2: Xác thực OTP)
    ---
    tags: [Authentication]
    parameters:
      - in: body
        name: body
        schema:
          id: VerifyOTP
          required: [phone_number, otp]
          properties:
            phone_number:
              type: string
              example: "0909123456"
            otp:
              type: string
              example: "123456"
    """
    data = request.get_json()
    phone_number = data.get('phone_number')
    otp = data.get('otp')
    if not phone_number or not otp:
        return jsonify({"msg": "Thiếu số điện thoại hoặc OTP"}), 400
    token = PasswordResetToken.query.filter_by(phone_number=phone_number, used=False).order_by(PasswordResetToken.created_at.desc()).first()
    if not token:
        return jsonify({"msg": "OTP không hợp lệ hoặc đã hết hạn"}), 400
    if datetime.now(timezone.utc) > token.expires_at:
        token.used = True; db.session.commit()
        return jsonify({"msg": "OTP đã hết hạn"}), 400
    if not token.check_otp(otp):
        return jsonify({"msg": "OTP không chính xác"}), 400
    token.used = True; db.session.commit()
    user = User.query.filter_by(phone_number=phone_number).first()
    barber = Barber.query.filter_by(phone_number=phone_number).first()
    role = 'unknown'
    if user: role = user.role
    elif barber: role = 'barber'
    reset_token = create_access_token(identity=phone_number, expires_delta=timedelta(minutes=10), additional_claims={'purpose': 'password_reset', 'role': role})
    return jsonify({"msg": "OTP đã được xác thực.", "reset_token": reset_token, "role": role}), 200

@app.route('/api/auth/reset-password', methods=['POST'])
@jwt_required()
def reset_password():
    """[Authentication] Quên mật khẩu (Bước 3: Đặt mật khẩu mới)
    Yêu cầu Reset Token (nhận được từ /verify-otp)
    ---
    tags: [Authentication]
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        schema:
          id: ResetPassword
          required: [new_password]
          properties:
            new_password:
              type: string
              example: "matkhaumoi123"
    """
    claims = get_jwt()
    if claims.get('purpose') != 'password_reset':
        return jsonify({"msg": "Token không hợp lệ (sai mục đích)"}), 401
    phone_number = get_jwt_identity()
    role = claims.get('role')
    new_password = request.get_json().get('new_password')
    if not new_password or len(new_password) < 6:
        return jsonify({"msg": "Mật khẩu mới phải có ít nhất 6 ký tự"}), 400
    account = None
    if role in ['user', 'admin']: account = User.query.filter_by(phone_number=phone_number).first()
    elif role == 'barber': account = Barber.query.filter_by(phone_number=phone_number).first()
    if not account:
        return jsonify({"msg": "Không tìm thấy tài khoản để cập nhật"}), 404
    if role == 'barber': account.set_password(new_password)
    else: account.password_hash = bcrypt.generate_password_hash(new_password).decode('utf-8')
    db.session.commit()
    return jsonify({"msg": "Cập nhật mật khẩu thành công."}), 200

# ---------- PUBLIC DATA ----------
@app.route('/api/barbers', methods=['GET'])
def get_barbers():
    """[Public Data] Lấy danh sách thợ cắt tóc (Public)
    ---
    tags: [Public Data]
    """
    barbers = Barber.query.filter_by(is_active=True).all()
    return jsonify([barber_to_dict(b) for b in barbers])

@app.route('/api/services', methods=['GET'])
def get_services():
    """[Public Data] Lấy danh sách dịch vụ (Public)
    ---
    tags: [Public Data]
    """
    services = Service.query.all()
    return jsonify([service_to_dict(s) for s in services])

# ==============================================================================
# SHOP & MAPS DATA
# ==============================================================================

@app.route('/api/shop/info', methods=['GET'])
def get_shop_info():
    """[Shop & Maps] Lấy thông tin & tọa độ cửa hàng
    ---
    tags: [Shop & Maps]
    """
    try:
        shop_info = app.config['SHOP_CONFIG']
        if not shop_info or not shop_info.get('LATITUDE') or not shop_info.get('LONGITUDE'):
            return jsonify({"msg": "Thông tin cửa hàng chưa được cấu hình"}), 500
        return jsonify({"name": shop_info.get('NAME'), "address": shop_info.get('ADDRESS'), "latitude": shop_info.get('LATITUDE'), "longitude": shop_info.get('LONGITUDE')})
    except Exception as e:
        return jsonify({"msg": f"Lỗi server: {str(e)}"}), 500

@app.route('/api/directions', methods=['GET'])
@jwt_required()
def get_directions_to_shop():
    """[Shop & Maps] Lấy chỉ đường từ user đến shop (Goong.io)
    ---
    tags: [Shop & Maps]
    security:
      - Bearer: []
    parameters:
      - name: origin_lat
        in: query
        type: string
        required: true
        description: "Vĩ độ của user (vd: 10.875)"
      - name: origin_lng
        in: query
        type: string
        required: true
        description: "Kinh độ của user (vd: 106.805)"
    """
    try:
        origin_lat = request.args.get('origin_lat')
        origin_lng = request.args.get('origin_lng')
        if not origin_lat or not origin_lng:
            return jsonify({"msg": "Thiếu tọa độ của điểm xuất phát (origin_lat, origin_lng)"}), 400
        shop_config = app.config['SHOP_CONFIG']
        api_key = app.config['GOONG_API_KEY'] 
        dest_lat = shop_config.get('LATITUDE')
        dest_lng = shop_config.get('LONGITUDE')
        if not dest_lat or not dest_lng or not api_key or api_key == 'YOUR_GOONG_API_KEY_HERE':
            return jsonify({"msg": "Server chưa cấu hình tọa độ shop hoặc API key của Goong.io"}), 500
        goong_url = "https://rsapi.goong.io/Direction"
        params = {"origin": f"{origin_lat},{origin_lng}", "destination": f"{dest_lat},{dest_lng}", "vehicle": "bike", "api_key": api_key, "geometries": "geojson"}
        response = requests.get(goong_url, params=params)
        if response.status_code == 200:
            return jsonify(response.json())
        else:
            return jsonify({"msg": "Không thể lấy dữ liệu chỉ đường từ Goong.io", "goong_status": response.status_code, "goong_response": response.text }), 502
    except Exception as e:
        print(f"Lỗi khi lấy chỉ đường: {str(e)}"); import traceback; traceback.print_exc()
        return jsonify({"msg": f"Lỗi server: {str(e)}"}), 500

# ==============================================================================
# (Phần code còn lại được giữ nguyên)
# ==============================================================================


# ---------- USER ACTIONS ----------
@app.route('/api/barbers/<int:barber_id>/availability', methods=['GET'])
def get_availability(barber_id):
    """[User Actions] Lấy các khung giờ trống của thợ
    ---
    tags: [User Actions]
    parameters:
      - name: barber_id
        in: path
        type: integer
        required: true
        description: ID của thợ cắt tóc
      - name: date
        in: query
        type: string
        required: true
        example: "2025-11-02"
        description: Ngày cần kiểm tra (YYYY-MM-DD)
      - name: service_id
        in: query
        type: integer
        required: true
        description: ID của dịch vụ. (Có thể truyền nhiều lần: ?service_id=1&service_id=2)
    """
    try:
        date_str = request.args.get('date')
        service_ids_str = request.args.getlist('service_id')
        if not date_str or not service_ids_str:
            return jsonify({"msg": "Cần cung cấp 'date' và ít nhất một 'service_id'"}), 400
        try:
            req_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            service_ids = [int(sid) for sid in service_ids_str]
        except ValueError:
            return jsonify({"msg": "Định dạng ngày hoặc service_id không hợp lệ"}), 400
        services = Service.query.filter(Service.id.in_(service_ids)).all()
        if len(services) != len(service_ids):
            return jsonify({"msg": "Một hoặc nhiều dịch vụ không tồn tại"}), 404
        total_duration = sum(service.duration_minutes for service in services)
        work_start_time, work_end_time = dt_time(9, 0), dt_time(20, 0)
        lunch_start_time, lunch_end_time = dt_time(12, 0), dt_time(13, 0)
        tz = timezone(timedelta(hours=7))
        start_of_day = datetime.combine(req_date, dt_time.min, tz)
        end_of_day = datetime.combine(req_date, dt_time.max, tz)
        existing_appointments = Appointment.query.filter(
            Appointment.barber_id == barber_id, 
            Appointment.start_time.between(start_of_day, end_of_day),
            Appointment.status.in_(['pending', 'confirmed'])
        ).order_by(Appointment.start_time).all()
        available_slots = []
        current_time = datetime.combine(req_date, work_start_time, tz)
        end_time = datetime.combine(req_date, work_end_time, tz)
        now = datetime.now(tz)
        min_booking_time = now + timedelta(minutes=30)
        while current_time < end_time:
            slot_end = current_time + timedelta(minutes=total_duration)
            if slot_end > end_time: break
            if current_time < min_booking_time:
                current_time += timedelta(minutes=15); continue
            lunch_start = datetime.combine(req_date, lunch_start_time, tz)
            lunch_end = datetime.combine(req_date, lunch_end_time, tz)
            if (current_time < lunch_end and slot_end > lunch_start):
                current_time += timedelta(minutes=15); continue
            conflict = False
            for appt in existing_appointments:
                if (max(current_time, appt.start_time) < min(slot_end, appt.end_time)):
                    conflict = True; break
            if not conflict:
                available_slots.append(current_time.isoformat())
            current_time += timedelta(minutes=15)
        return jsonify(available_slots)
    except Exception as e:
        print(f"Error in get_availability for barber {barber_id}, date {request.args.get('date')}: {str(e)}"); import traceback; traceback.print_exc()
        return jsonify({"msg": f"Lỗi server: {str(e)}"}), 500

@app.route('/api/appointments', methods=['POST'])
@jwt_required()
def create_appointment():
    """[User Actions] Tạo lịch hẹn mới
    ---
    tags: [User Actions]
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        schema:
          id: CreateAppointment
          required: [barber_id, service_ids, start_time]
          properties:
            barber_id:
              type: integer
              example: 1
            service_ids:
              type: array
              items:
                type: integer
              example: [1, 2]
            start_time:
              type: string
              format: date-time
              example: "2025-11-02T17:30:00"
    """
    data = request.get_json()
    user_id = int(get_jwt_identity())
    barber_id = data.get('barber_id')
    service_ids = data.get('service_ids')
    start_time_str = data.get('start_time')
    if not all([barber_id, service_ids, start_time_str]):
        return jsonify({"msg": "Thiếu thông tin cần thiết"}), 400
    if not isinstance(service_ids, list) or len(service_ids) == 0:
        return jsonify({"msg": "service_ids phải là một mảng và không được rỗng"}), 400
    services = Service.query.filter(Service.id.in_(service_ids)).all()
    if len(services) != len(service_ids):
        return jsonify({"msg": "Một hoặc nhiều dịch vụ không tồn tại"}), 404
    total_duration = sum(service.duration_minutes for service in services)
    total_price = sum(service.price for service in services)
    tz = timezone(timedelta(hours=7))
    naive_start_time = datetime.fromisoformat(start_time_str)
    start_time = naive_start_time.replace(tzinfo=tz)
    end_time = start_time + timedelta(minutes=total_duration)
    conflicting = Appointment.query.filter(
        Appointment.barber_id == barber_id,
        Appointment.status.in_(['pending', 'confirmed']),
        or_(
            Appointment.start_time.between(start_time, end_time - timedelta(seconds=1)),
            Appointment.end_time.between(start_time + timedelta(seconds=1), end_time),
            db.and_(Appointment.start_time <= start_time, Appointment.end_time >= end_time)
        )
    ).first()
    if conflicting:
        return jsonify({"msg": "Khung giờ này đã có người đặt. Vui lòng chọn giờ khác."}), 409
    new_appointment = Appointment(user_id=user_id, barber_id=barber_id, start_time=start_time, end_time=end_time, total_price=total_price)
    new_appointment.services = services
    db.session.add(new_appointment)
    db.session.commit()
    return jsonify(appointment_to_dict(new_appointment)), 201

@app.route('/api/me/profile', methods=['GET'])
@jwt_required()
def get_my_profile():
    """[User Actions] Lấy thông tin profile của user
    Lấy thông tin profile của user (role='user' hoặc 'admin') đang đăng nhập.
    Yêu cầu JWT Token (Bearer) hợp lệ.
    ---
    tags: [User Actions]
    security:
      - Bearer: []
    responses:
      200: {description: Thông tin profile của user}
      401: {description: Chưa đăng nhập (Token thiếu hoặc không hợp lệ)}
      404: {description: Không tìm thấy người dùng}
    """
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        if not user: return jsonify({"msg": "Không tìm thấy người dùng"}), 404
        return jsonify(user_to_dict(user)), 200
    except Exception as e:
        print(f"Lỗi khi lấy user profile: {str(e)}")
        return jsonify({"msg": f"Lỗi server: {str(e)}"}), 500

@app.route('/api/me/appointments', methods=['GET'])
@jwt_required()
def get_my_appointments():
    """[User Actions] Lấy danh sách lịch hẹn của tôi
    ---
    tags: [User Actions]
    security:
      - Bearer: []
    parameters:
      - name: status
        in: query
        type: string
        required: false
        description: Lọc theo trạng thái (pending, confirmed, completed, cancelled)
    """
    user_id = int(get_jwt_identity())
    status = request.args.get('status')
    
    query = Appointment.query.filter_by(user_id=user_id)
    if status:
        query = query.filter_by(status=status)
        
    appointments = query.order_by(Appointment.start_time.desc()).all()
    return jsonify([appointment_to_dict(a) for a in appointments])

@app.route('/api/appointments/<int:appointment_id>/cancel', methods=['PUT'])
@jwt_required()
def cancel_appointment(appointment_id):
    """[User Actions] Hủy lịch hẹn
    ---
    tags: [User Actions]
    security:
      - Bearer: []
    parameters:
      - name: appointment_id
        in: path
        type: integer
        required: true
        description: ID của lịch hẹn cần hủy
    """
    user_id = int(get_jwt_identity())
    appointment = Appointment.query.filter_by(id=appointment_id, user_id=user_id).first()
    if not appointment:
        return jsonify({"msg": "Lịch hẹn không tồn tại hoặc không thuộc về bạn"}), 404
    if appointment.status == 'completed':
        return jsonify({"msg": "Không thể hủy lịch hẹn đã hoàn thành"}), 400
    if appointment.status == 'cancelled':
        return jsonify({"msg": "Lịch hẹn đã được hủy trước đó"}), 400
    time_diff = appointment.start_time - datetime.now(appointment.start_time.tzinfo)
    if time_diff.total_seconds() < 7200:
        return jsonify({"msg": "Chỉ có thể hủy lịch hẹn trước 2 giờ"}), 400
    appointment.status = 'cancelled'
    db.session.commit()
    return jsonify(appointment_to_dict(appointment))

# Rating endpoints
@app.route('/api/appointments/<int:appointment_id>/rate', methods=['POST'])
@jwt_required()
def rate_appointment(appointment_id):
    """[User Actions] Đánh giá lịch hẹn (Rating)
    ---
    tags: [User Actions]
    security:
      - Bearer: []
    parameters:
      - name: appointment_id
        in: path
        type: integer
        required: true
        description: ID của lịch hẹn cần đánh giá
      - in: body
        name: body
        schema:
          id: RateAppointment
          required: [rating]
          properties:
            rating:
              type: integer
              example: 5
              description: "Điểm đánh giá từ 1 đến 5"
            comment:
              type: string
              example: "Dịch vụ rất tốt!"
    """
    current_user_id = get_jwt_identity()
    user_role = get_jwt()['role']
    if user_role != 'user':
        return jsonify({"msg": "Chỉ user mới có thể đánh giá"}), 403
    appointment = Appointment.query.get(appointment_id)
    if not appointment: return jsonify({"msg": "Không tìm thấy lịch hẹn"}), 404
    if appointment.user_id != int(current_user_id):
        return jsonify({"msg": "Bạn không có quyền đánh giá lịch hẹn này"}), 403
    if appointment.status != 'completed':
        return jsonify({"msg": "Chỉ có thể đánh giá lịch hẹn đã hoàn thành"}), 400
    existing_rating = Rating.query.filter_by(appointment_id=appointment_id).first()
    if existing_rating:
        return jsonify({"msg": "Lịch hẹn này đã được đánh giá"}), 400
    data = request.get_json()
    rating_value = data.get('rating')
    comment = data.get('comment', '')
    if not rating_value or not isinstance(rating_value, int) or rating_value < 1 or rating_value > 5:
        return jsonify({"msg": "Rating phải là số nguyên từ 1 đến 5"}), 400
    new_rating = Rating(appointment_id=appointment_id, user_id=current_user_id, barber_id=appointment.barber_id, rating_value=rating_value, comment=comment)
    db.session.add(new_rating)
    db.session.commit()
    barber = Barber.query.get(appointment.barber_id)
    if barber: barber.update_rating()
    return jsonify({"msg": "Đánh giá thành công", "rating": {"id": new_rating.id, "rating_value": new_rating.rating_value, "comment": new_rating.comment, "created_at": new_rating.created_at.isoformat()}, "barber_new_rating": float(barber.rating)}), 201

@app.route('/api/appointments/<int:appointment_id>/rating', methods=['GET'])
@jwt_required()
def get_appointment_rating(appointment_id):
    """[User Actions] Lấy thông tin đánh giá của 1 lịch hẹn
    ---
    tags: [User Actions]
    security:
      - Bearer: []
    parameters:
      - name: appointment_id
        in: path
        type: integer
        required: true
        description: ID của lịch hẹn
    """
    current_user_id = get_jwt_identity()
    appointment = Appointment.query.get(appointment_id)
    if not appointment:
        return jsonify({"msg": "Không tìm thấy lịch hẹn"}), 404
    user_role = get_jwt()['role']
    if user_role == 'user' and appointment.user_id != int(current_user_id):
        return jsonify({"msg": "Bạn không có quyền xem đánh giá này"}), 403
    rating = Rating.query.filter_by(appointment_id=appointment_id).first()
    if not rating:
        return jsonify({"has_rating": False, "can_rate": appointment.status == 'completed' and appointment.user_id == int(current_user_id)})
    return jsonify({"has_rating": True, "rating": {"id": rating.id, "rating_value": rating.rating_value, "comment": rating.comment, "created_at": rating.created_at.isoformat(), "user_id": rating.user_id, "barber_id": rating.barber_id}})

@app.route('/api/appointments/<int:appointment_id>/pay', methods=['POST'])
@jwt_required()
def pay_appointment(appointment_id):
    """[Payment] Thanh toán lịch hẹn
    ---
    tags: [Payment]
    security:
      - Bearer: []
    parameters:
      - name: appointment_id
        in: path
        type: integer
        required: true
        description: ID của lịch hẹn cần thanh toán
      - in: body
        name: body
        schema:
          id: PayAppointment
          properties:
            payment_method:
              type: string
              example: "cash"
              description: "'cash' hoặc 'vietqr'"
    """
    try:
        print(f"Processing payment for appointment {appointment_id}")
        user_id = int(get_jwt_identity())
        appointment = Appointment.query.filter_by(id=appointment_id, user_id=user_id).first()
        if not appointment:
            print(f"Appointment {appointment_id} not found for user {user_id}"); return jsonify({"msg": "Lịch hẹn không tồn tại hoặc không thuộc về bạn"}), 404
        if appointment.status != 'pending':
            print(f"Appointment {appointment_id} status is {appointment.status}, not pending"); return jsonify({"msg": "Chỉ có thể thanh toán lịch hẹn đang chờ xác nhận"}), 400
        data = request.get_json()
        payment_method = data.get('payment_method', 'cash')
        print(f"Payment method: {payment_method}")
        if payment_method in ['vietqr', 'bank_transfer']:
            existing_payment = Payment.query.filter_by(appointment_id=appointment_id).first()
            if existing_payment:
                if existing_payment.status == 'completed':
                    print(f"Payment already completed for appointment {appointment_id}"); return jsonify({"msg": "Lịch hẹn này đã được thanh toán thành công"}), 400
                else:
                    print(f"Payment already exists for appointment {appointment_id} with status {existing_payment.status}")
                    bank_info = {'bank_name': BANK_CONFIG['BANK_NAME'], 'account_number': BANK_CONFIG['ACCOUNT_NUMBER'], 'account_name': BANK_CONFIG['ACCOUNT_NAME'], 'branch': BANK_CONFIG['BRANCH'], 'amount': float(existing_payment.amount), 'transfer_content': f"BARBERSHOP {appointment_id}",}
                    return jsonify({"msg": "Lịch hẹn này đã có yêu cầu thanh toán", "payment": {"id": existing_payment.id, "amount": float(existing_payment.amount), "payment_method": existing_payment.payment_method, "status": existing_payment.status, "transaction_id": existing_payment.transaction_id, "bank_info": bank_info, "qr_code_url": f"https://img.vietqr.io/image/{BANK_CONFIG['ACCOUNT_NUMBER']}-{BANK_CONFIG['ACCOUNT_NUMBER']}-compact2.png?amount={int(existing_payment.amount)}&addInfo=BARBERSHOP{appointment_id}"}}), 200
            service_names = ', '.join([service.name for service in appointment.services]) if appointment.services else 'Dịch vụ cắt tóc'
            description = f"Thanh toan lich hen #{appointment_id}"; print(f"Creating bank payment with description: {description}")
            bank_result = create_bank_payment(amount=appointment.total_price, description=description, appointment_id=appointment_id, service_name=service_names)
            if not bank_result['success']:
                print(f"Bank payment creation failed: {bank_result['error']}"); return jsonify({"msg": "Không thể tạo yêu cầu thanh toán", "error": bank_result['error']}), 500
            print("Creating payment record in database")
            payment = Payment(appointment_id=appointment_id, amount=appointment.total_price, payment_method=payment_method, status='pending', transaction_id=bank_result['transaction_id'])
            db.session.add(payment); db.session.commit(); print(f"Payment record created with ID: {payment.id}")
            return jsonify({"appointment": appointment_to_dict(appointment), "payment": {"id": payment.id, "amount": float(payment.amount), "payment_method": payment.payment_method, "status": payment.status, "transaction_id": payment.transaction_id, "bank_info": bank_result['bank_info'], "qr_code_url": bank_result.get('qr_code_url')}, "message": "Vui lòng chuyển khoản theo thông tin bên dưới"})
        elif payment_method == 'cash':
            existing_payment = Payment.query.filter_by(appointment_id=appointment_id).first()
            if existing_payment:
                if existing_payment.status == 'completed':
                    print(f"Payment already completed for appointment {appointment_id}"); return jsonify({"msg": "Lịch hẹn này đã được thanh toán thành công"}), 400
                else:
                    print(f"Payment already exists for appointment {appointment_id} with status {existing_payment.status}"); return jsonify({"msg": "Lịch hẹn này đã có yêu cầu thanh toán"}), 400
            print("Processing cash payment")
            payment = Payment(appointment_id=appointment_id, amount=appointment.total_price, payment_method=payment_method, status='completed')
            db.session.add(payment); appointment.status = 'confirmed'; db.session.commit()
            return jsonify({"appointment": appointment_to_dict(appointment), "payment": {"id": payment.id, "amount": float(payment.amount), "payment_method": payment.payment_method, "status": payment.status}, "message": "Thanh toán tiền mặt thành công"})
        else:
            print(f"Unsupported payment method: {payment_method}"); return jsonify({"msg": "Phương thức thanh toán không hỗ trợ"}), 400
    except Exception as e:
        print(f"Exception in pay_appointment: {str(e)}"); import traceback; traceback.print_exc(); return jsonify({"msg": f"Lỗi server: {str(e)}"}), 500

@app.route('/api/webhooks/bank-payment', methods=['POST'])
def bank_payment_webhook():
    """[Payment] Webhook nhận xác nhận từ ngân hàng (Mô phỏng)
    Đây là endpoint "bí mật" để ngân hàng gọi vào, không cần tài liệu
    ---
    tags: [Payment]
    parameters:
      - in: body
        name: body
        schema:
          id: WebhookPayload
          properties:
            transaction_id:
              type: string
            amount:
              type: number
    """
    try:
        webhook_data = request.get_json(); print(f"Received bank payment webhook: {webhook_data}")
        transaction_id = webhook_data.get('transaction_id'); amount = webhook_data.get('amount')
        if not transaction_id or not amount:
            return jsonify({"error": 1, "message": "Missing required fields"}), 400
        print(f"Webhook data: transaction_id={transaction_id}, amount={amount}")
        payment = Payment.query.filter_by(transaction_id=transaction_id).first()
        if payment and payment.status == 'pending':
            if abs(float(payment.amount) - float(amount)) < 0.01:
                payment.status = 'completed'; payment.appointment.status = 'confirmed'; db.session.commit()
                print(f"Payment completed for appointment {payment.appointment_id}")
                return jsonify({"error": 0, "message": "Payment confirmed successfully", "data": {"transaction_id": transaction_id, "amount": amount}}), 200
            else:
                print(f"Amount mismatch: expected {payment.amount}, got {amount}"); return jsonify({"error": 1, "message": "Amount mismatch"}), 400
        else:
            print(f"Payment not found or already completed: transaction_id={transaction_id}"); return jsonify({"error": 1, "message": "Payment not found or already completed"}), 404
    except Exception as e:
        print(f"Webhook error: {str(e)}"); import traceback; traceback.print_exc(); return jsonify({"error": 1, "message": f"Internal server error: {str(e)}"}), 500

@app.route('/api/payments/<transaction_id>/status', methods=['GET'])
@jwt_required()
def check_payment_status(transaction_id):
    """[Payment] Kiểm tra trạng thái thanh toán (cho user)
    ---
    tags: [Payment]
    security:
      - Bearer: []
    parameters:
      - name: transaction_id
        in: path
        type: string
        required: true
        description: Transaction ID nhận được khi tạo thanh toán
    """
    user_id = int(get_jwt_identity())
    payment = Payment.query.filter_by(transaction_id=transaction_id).first()
    if not payment:
        return jsonify({"msg": "Không tìm thấy thanh toán"}), 404
    if payment.appointment.user_id != user_id:
        return jsonify({"msg": "Không có quyền truy cập"}), 403
    if payment.status == 'pending' and payment.payment_method in ['vietqr', 'bank_transfer']:
        is_paid = simulate_payment_check(transaction_id)
        if is_paid:
            payment.status = 'completed'; payment.appointment.status = 'confirmed'; db.session.commit()
            print(f"Payment status updated to completed for transaction {transaction_id}")
    return jsonify({"transaction_id": payment.transaction_id, "status": payment.status, "amount": float(payment.amount), "payment_method": payment.payment_method, "appointment_status": payment.appointment.status, "created_at": payment.created_at.isoformat() if payment.created_at else None})

@app.route('/api/payments/<transaction_id>/confirm', methods=['POST'])
@jwt_required()
def confirm_payment_manual(transaction_id):
    """[Payment] Xác nhận thanh toán thủ công (Chỉ để TEST)
    ---
    tags: [Payment]
    security:
      - Bearer: []
    parameters:
      - name: transaction_id
        in: path
        type: string
        required: true
        description: Transaction ID
    """
    user_id = int(get_jwt_identity())
    payment = Payment.query.filter_by(transaction_id=transaction_id).first()
    if not payment:
        return jsonify({"msg": "Không tìm thấy thanh toán"}), 404
    if payment.appointment.user_id != user_id:
        return jsonify({"msg": "Không có quyền truy cập"}), 403
    if payment.status == 'pending':
        payment.status = 'completed'; payment.appointment.status = 'confirmed'; db.session.commit()
        print(f"Payment manually confirmed for transaction {transaction_id}")
        return jsonify({"msg": "Thanh toán đã được xác nhận", "payment": {"transaction_id": payment.transaction_id, "status": payment.status, "amount": float(payment.amount), "appointment_status": payment.appointment.status}})
    else:
        return jsonify({"msg": f"Thanh toán đã ở trạng thái: {payment.status}"}), 400

# ---------- BARBER ACTIONS ----------
@app.route('/api/barber/appointments', methods=['GET'])
@barber_required()
def get_barber_appointments():
    """[Barber Actions] Lấy danh sách lịch hẹn của Barber
    ---
    tags: [Barber Actions]
    security:
      - Bearer: []
    parameters:
      - name: status
        in: query
        type: string
        required: false
        description: Lọc theo trạng thái (pending, confirmed, completed, cancelled)
      - name: date
        in: query
        type: string
        required: false
        description: Lọc theo ngày (YYYY-MM-DD)
    """
    barber_id = int(get_jwt_identity())
    status = request.args.get('status')
    date_str = request.args.get('date')
    query = Appointment.query.filter_by(barber_id=barber_id)
    if status:
        query = query.filter_by(status=status)
    if date_str:
        try:
            req_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            tz = timezone(timedelta(hours=7))
            start_of_day = datetime.combine(req_date, dt_time.min, tz)
            end_of_day = datetime.combine(req_date, dt_time.max, tz)
            query = query.filter(Appointment.start_time.between(start_of_day, end_of_day))
        except ValueError:
            return jsonify({"msg": "Định dạng ngày không hợp lệ"}), 400
    appointments = query.order_by(Appointment.start_time.asc()).all()
    return jsonify([appointment_to_dict(a) for a in appointments])

@app.route('/api/barber/appointments/<int:appointment_id>/complete', methods=['PUT'])
@barber_required()
def complete_appointment(appointment_id):
    """[Barber Actions] Đánh dấu lịch hẹn đã hoàn thành
    ---
    tags: [Barber Actions]
    security:
      - Bearer: []
    parameters:
      - name: appointment_id
        in: path
        type: integer
        required: true
        description: ID của lịch hẹn cần hoàn thành
    """
    barber_id = int(get_jwt_identity())
    appointment = Appointment.query.filter_by(id=appointment_id, barber_id=barber_id).first()
    if not appointment:
        return jsonify({"msg": "Lịch hẹn không tồn tại hoặc không thuộc về bạn"}), 404
    current_time = datetime.now(appointment.start_time.tzinfo)
    if current_time < appointment.end_time:
        return jsonify({"msg": "Chưa đến giờ hẹn, không thể hoàn thành"}), 400
    if appointment.status == 'completed':
        return jsonify({"msg": "Lịch hẹn đã được hoàn thành trước đó"}), 400
    if appointment.status == 'cancelled':
        return jsonify({"msg": "Không thể hoàn thành lịch hẹn đã bị hủy"}), 400
    if appointment.status == 'pending':
        return jsonify({"msg": "Khách hàng chưa thanh toán, không thể hoàn thành"}), 400
    appointment.status = 'completed'; db.session.commit()
    return jsonify({"msg": "Đã hoàn thành lịch hẹn", "appointment": appointment_to_dict(appointment)})

@app.route('/api/barber/info', methods=['GET'])
@barber_required()
def get_barber_info():
    """[Barber Actions] Lấy thông tin cơ bản của Barber (cho biometric)
    ---
    tags: [Barber Actions]
    security:
      - Bearer: []
    """
    barber_id = int(get_jwt_identity())
    barber = Barber.query.get_or_404(barber_id)
    return jsonify(barber_to_dict(barber))

@app.route('/api/barber/profile', methods=['GET'])
@barber_required()
def get_barber_profile():
    """[Barber Actions] Lấy thông tin profile của Barber (gồm thống kê)
    ---
    tags: [Barber Actions]
    security:
      - Bearer: []
    """
    barber_id = int(get_jwt_identity())
    barber = Barber.query.get_or_404(barber_id)
    total_appointments = Appointment.query.filter_by(barber_id=barber_id).count()
    completed_appointments = Appointment.query.filter_by(barber_id=barber_id, status='completed').count()
    return jsonify({"barber": barber_to_dict(barber), "statistics": {"total_appointments": total_appointments, "completed_appointments": completed_appointments}})

@app.route('/api/barbers/<int:barber_id>/ratings', methods=['GET'])
@barber_required()
def get_barber_ratings(barber_id):
    """[Barber Actions] Lấy tất cả đánh giá của Barber
    ---
    tags: [Barber Actions]
    security:
      - Bearer: []
    parameters:
      - name: barber_id
        in: path
        type: integer
        required: true
        description: ID của thợ cắt tóc
    """
    current_barber_id = get_jwt_identity()
    if int(current_barber_id) != barber_id:
        return jsonify({"msg": "Bạn không có quyền xem đánh giá của barber khác"}), 403
    ratings = Rating.query.filter_by(barber_id=barber_id).order_by(Rating.created_at.desc()).all()
    total_ratings = len(ratings)
    if total_ratings > 0:
        avg_rating = sum(r.rating_value for r in ratings) / total_ratings
        rating_distribution = {1: len([r for r in ratings if r.rating_value == 1]), 2: len([r for r in ratings if r.rating_value == 2]), 3: len([r for r in ratings if r.rating_value == 3]), 4: len([r for r in ratings if r.rating_value == 4]), 5: len([r for r in ratings if r.rating_value == 5]),}
    else:
        avg_rating = 0.0; rating_distribution = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    ratings_list = []
    for rating in ratings:
        user = User.query.get(rating.user_id)
        appointment = Appointment.query.get(rating.appointment_id)
        rating_dict = {
            "id": rating.id, "rating_value": rating.rating_value, "comment": rating.comment, "created_at": rating.created_at.isoformat(),
            "user": {"id": user.id if user else None, "full_name": user.full_name if user else "Unknown", "phone_number": user.phone_number if user else "Unknown"} if user else None,
            "appointment": {"id": appointment.id if appointment else None, "services": [service_to_dict(s) for s in appointment.services] if appointment and appointment.services else [], "start_time": appointment.start_time.isoformat() if appointment else None} if appointment else None
        }
        ratings_list.append(rating_dict)
    return jsonify({"statistics": {"total_ratings": total_ratings, "average_rating": round(avg_rating, 2), "rating_distribution": rating_distribution}, "ratings": ratings_list})

# ==============================================================================
# ADMIN ACTIONS
# ==============================================================================
# ---------- Barbers Management ----------
@app.route('/api/admin/barbers', methods=['POST'])
@admin_required()
def add_barber():
    """[Admin Actions] Thêm một Barber mới
    ---
    tags: [Admin Actions]
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        schema:
          id: AddBarber
          required: [name]
          properties:
            name:
              type: string
              example: "Barber C"
            avatar_url:
              type: string
              example: "https://example.com/avatar.png"
            phone_number:
              type: string
              example: "0909999888"
            password:
              type: string
              example: "123456"
            is_active:
              type: boolean
              example: true
    """
    data = request.get_json()
    phone_number = data.get('phone_number')
    if phone_number:
        existing = Barber.query.filter_by(phone_number=phone_number).first()
        if existing:
            return jsonify({"msg": "Số điện thoại đã được sử dụng"}), 409
    new_barber = Barber(name=data['name'], avatar_url=data.get('avatar_url'), rating=data.get('rating', 0.0), phone_number=phone_number, is_active=data.get('is_active', True))
    password = data.get('password')
    if password and phone_number:
        new_barber.set_password(password)
    db.session.add(new_barber); db.session.commit()
    return jsonify(barber_to_dict(new_barber)), 201

@app.route('/api/admin/barbers/<int:barber_id>', methods=['PUT'])
@admin_required()
def update_barber(barber_id):
    """[Admin Actions] Cập nhật thông tin Barber
    ---
    tags: [Admin Actions]
    security:
      - Bearer: []
    parameters:
      - name: barber_id
        in: path
        type: integer
        required: true
      - in: body
        name: body
        schema:
          id: UpdateBarber
          properties:
            name:
              type: string
              example: "Barber C (Updated)"
            avatar_url:
              type: string
            phone_number:
              type: string
            password:
              type: string
              description: "Chỉ điền nếu muốn đổi mật khẩu"
            is_active:
              type: boolean
    """
    barber = Barber.query.get_or_404(barber_id)
    data = request.get_json()
    barber.name = data.get('name', barber.name)
    barber.avatar_url = data.get('avatar_url', barber.avatar_url)
    barber.rating = data.get('rating', barber.rating)
    barber.is_active = data.get('is_active', barber.is_active)
    new_phone = data.get('phone_number')
    if new_phone and new_phone != barber.phone_number:
        existing = Barber.query.filter_by(phone_number=new_phone).first()
        if existing:
            return jsonify({"msg": "Số điện thoại đã được sử dụng"}), 409
        barber.phone_number = new_phone
    new_password = data.get('password')
    if new_password:
        barber.set_password(new_password)
    db.session.commit()
    return jsonify(barber_to_dict(barber))

@app.route('/api/admin/barbers/<int:barber_id>', methods=['DELETE'])
@admin_required()
def delete_barber(barber_id):
    """[Admin Actions] Xóa (Vô hiệu hóa) Barber
    ---
    tags: [Admin Actions]
    security:
      - Bearer: []
    parameters:
      - name: barber_id
        in: path
        type: integer
        required: true
    """
    barber = Barber.query.get_or_404(barber_id)
    pending_appointments = Appointment.query.filter(Appointment.barber_id == barber_id, Appointment.status.in_(['pending', 'confirmed'])).count()
    if pending_appointments > 0:
        return jsonify({'msg': f'Không thể xóa. Barber này còn {pending_appointments} lịch hẹn đang chờ.'}), 400
    barber.is_active = False; barber.phone_number = None; db.session.commit()
    return jsonify({'msg': 'Đã vô hiệu hóa thợ cắt tóc thành công'}), 200

# ---------- Services Management ----------
@app.route('/api/admin/services', methods=['POST'])
@admin_required()
def add_service():
    """[Admin Actions] Thêm một dịch vụ mới
    ---
    tags: [Admin Actions]
    security:
      - Bearer: []
    parameters:
      - in: body
        name: body
        schema:
          id: AddService
          required: [name, price, duration_minutes]
          properties:
            name:
              type: string
              example: "Nhuộm tóc"
            description:
              type: string
              example: "Nhuộm màu thời trang"
            price:
              type: number
              example: 500000
            duration_minutes:
              type: integer
              example: 90
    """
    data = request.get_json()
    new_service = Service(name=data['name'], description=data.get('description'), price=data['price'], duration_minutes=data['duration_minutes'])
    db.session.add(new_service); db.session.commit()
    return jsonify(service_to_dict(new_service)), 201

@app.route('/api/admin/services/<int:service_id>', methods=['PUT'])
@admin_required()
def update_service(service_id):
    """[Admin Actions] Cập nhật thông tin dịch vụ
    ---
    tags: [Admin Actions]
    security:
      - Bearer: []
    parameters:
      - name: service_id
        in: path
        type: integer
        required: true
      - in: body
        name: body
        schema:
          id: UpdateService
          properties:
            name:
              type: string
            description:
              type: string
            price:
              type: number
            duration_minutes:
              type: integer
    """
    service = Service.query.get_or_404(service_id)
    data = request.get_json()
    service.name = data.get('name', service.name)
    service.description = data.get('description', service.description)
    service.price = data.get('price', service.price)
    service.duration_minutes = data.get('duration_minutes', service.duration_minutes)
    db.session.commit()
    return jsonify(service_to_dict(service))

@app.route('/api/admin/services/<int:service_id>', methods=['DELETE'])
@admin_required()
def delete_service(service_id):
    """[Admin Actions] Xóa một dịch vụ
    ---
    tags: [Admin Actions]
    security:
      - Bearer: []
    parameters:
      - name: service_id
        in: path
        type: integer
        required: true
    """
    service = Service.query.get_or_404(service_id)
    db.session.delete(service); db.session.commit()
    return jsonify({'msg': 'Xóa dịch vụ thành công'}), 200
    
# ---------- Appointments Management ----------
@app.route('/api/admin/appointments', methods=['GET'])
@admin_required()
def get_all_appointments():
    """[Admin Actions] Lấy tất cả lịch hẹn (của mọi user)
    ---
    tags: [Admin Actions]
    security:
      - Bearer: []
    parameters:
      - name: status
        in: query
        type: string
        required: false
        description: "Lọc theo trạng thái (pending, confirmed, completed, cancelled)"
      - name: date
        in: query
        type: string
        required: false
        description: "Lọc theo ngày (YYYY-MM-DD)"
      - name: barber_id
        in: query
        type: integer
        required: false
        description: "Lọc theo ID thợ cắt tóc"
      - name: user_id
        in: query
        type: integer
        required: false
        description: "Lọc theo ID người dùng"
    """
    # Lấy các tham số từ query string
    status = request.args.get('status')
    date_str = request.args.get('date')
    barber_id = request.args.get('barber_id')
    user_id = request.args.get('user_id')

    # Bắt đầu truy vấn
    query = Appointment.query
    
    # Áp dụng các bộ lọc nếu chúng tồn tại
    if status:
        query = query.filter_by(status=status)
    
    if barber_id:
        try:
            query = query.filter_by(barber_id=int(barber_id))
        except ValueError:
            return jsonify({"msg": "barber_id phải là một số nguyên"}), 400
            
    if user_id:
        try:
            query = query.filter_by(user_id=int(user_id))
        except ValueError:
            return jsonify({"msg": "user_id phải là một số nguyên"}), 400

    if date_str:
        try:
            req_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            tz = timezone(timedelta(hours=7)) # Giả định múi giờ là UTC+7
            start_of_day = datetime.combine(req_date, dt_time.min, tz)
            end_of_day = datetime.combine(req_date, dt_time.max, tz)
            # Lọc các lịch hẹn có start_time nằm trong ngày được chọn
            query = query.filter(Appointment.start_time.between(start_of_day, end_of_day))
        except ValueError:
            return jsonify({"msg": "Định dạng ngày không hợp lệ. Vui lòng dùng YYYY-MM-DD"}), 400

    # Sắp xếp và thực thi truy vấn
    appointments = query.order_by(Appointment.start_time.desc()).all()
    return jsonify([appointment_to_dict(a) for a in appointments])


@app.route('/api/admin/appointments/<int:appointment_id>/status', methods=['PUT'])
@admin_required()
def update_appointment_status(appointment_id):
    """[Admin Actions] Cập nhật trạng thái lịch hẹn
    ---
    tags: [Admin Actions]
    security:
      - Bearer: []
    parameters:
      - name: appointment_id
        in: path
        type: integer
        required: true
      - in: body
        name: body
        schema:
          id: UpdateStatus
          required: [status]
          properties:
            status:
              type: string
              example: "confirmed"
              description: "pending, confirmed, completed, hoặc cancelled"
    """
    appointment = Appointment.query.get_or_404(appointment_id)
    data = request.get_json()
    new_status = data.get('status')
    allowed_statuses = ['pending', 'confirmed', 'completed', 'cancelled']
    if new_status not in allowed_statuses:
        return jsonify({'msg': 'Trạng thái không hợp lệ'}), 400
    appointment.status = new_status; db.session.commit()
    return jsonify(appointment_to_dict(appointment))


# ==============================================================================
# CHẠY ỨNG DỤNG
# ==============================================================================
if __name__ == '__main__':
    # with app.app_context():
    #     db.create_all()
    app.run(debug=True, port=5001, host='0.0.0.0')