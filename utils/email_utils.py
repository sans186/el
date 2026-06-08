import random
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import redis

# 邮件配置
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "resend")  # 'resend' 或 'smtp'
EMAIL_FROM = os.environ.get("EMAIL_FROM", "Tazume <noreply@tazume-sans.cn>")
SITE_NAME = os.environ.get("SITE_NAME", "Tazume")

# SMTP 配置（EMAIL_BACKEND=smtp 时使用）
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.qq.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")

# Resend 配置（EMAIL_BACKEND=resend 时使用）
_resend_api_key = os.environ.get("RESEND_API_KEY", "")
_resend_available = False
if _resend_api_key and EMAIL_BACKEND == "resend":
    try:
        import resend
        resend.api_key = _resend_api_key
        _resend_available = True
    except ImportError:
        pass

# Redis 连接（用于存储验证码）
REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))
redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    decode_responses=True,
    socket_connect_timeout=3,
)


class EmailVerification:
    """邮件验证码工具类"""

    @staticmethod
    def generate_code():
        """生成6位数字验证码"""
        return str(random.randint(100000, 999999))

    @staticmethod
    def send_verification_email(to_email, code):
        """发送验证码邮件（根据 EMAIL_BACKEND 自动选择 resend 或 smtp）"""
        if EMAIL_BACKEND == "resend" and _resend_available:
            return EmailVerification._send_resend(to_email, code)
        else:
            return EmailVerification._send_smtp(to_email, code)

    @staticmethod
    def _send_resend(to_email, code):
        try:
            r = resend.Emails.send({
                "from": EMAIL_FROM,
                "to": [to_email],
                "subject": f"【{SITE_NAME}】邮箱验证码",
                "html": EmailVerification._email_html(code),
            })
            print(f"[email] Resend 发送成功, id={r['id']}")
            return True, "发送成功"
        except Exception as e:
            print(f"[email] Resend 发送失败: {e}")
            return False, str(e)

    @staticmethod
    def _send_smtp(to_email, code):
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = f"【{SITE_NAME}】邮箱验证码"
            msg["From"] = EMAIL_FROM
            msg["To"] = to_email
            msg.attach(MIMEText(EmailVerification._email_html(code), "html", "utf-8"))

            if SMTP_PORT == 465:
                server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=10)
            else:
                server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10)
                server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, to_email, msg.as_string())
            server.quit()
            print(f"[email] SMTP 发送成功 ({SMTP_HOST})")
            return True, "发送成功"
        except Exception as e:
            print(f"[email] SMTP 发送失败: {e}")
            return False, str(e)

    @staticmethod
    def _email_html(code):
        return f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #eee; border-radius: 10px;">
            <h2 style="color: #333;">邮箱验证码</h2>
            <p>您好，</p>
            <p>您正在使用邮箱进行验证，验证码是：</p>
            <div style="font-size: 32px; font-weight: bold; color: #4F46E5; padding: 15px; background: #F3F4F6; border-radius: 8px; text-align: center; letter-spacing: 5px;">
                {code}
            </div>
            <p style="color: #666; font-size: 14px;">验证码5分钟内有效，请勿泄露给他人。</p>
            <p style="color: #999; font-size: 12px;">如果不是您本人操作，请忽略此邮件。</p>
            <hr style="border: none; border-top: 1px solid #eee;">
            <p style="color: #999; font-size: 12px;">&copy; 2026 {SITE_NAME}</p>
        </div>
        """

    @staticmethod
    def save_code(email, code):
        """保存验证码到Redis（5分钟过期）"""
        key = f"email_code:{email}"
        redis_client.setex(key, 300, code)  # 300秒 = 5分钟

    @staticmethod
    def verify_code(email, code):
        """验证验证码是否正确"""
        key = f"email_code:{email}"
        stored_code = redis_client.get(key)

        if stored_code and stored_code == code:
            # 验证成功后立即删除，防止重复使用
            redis_client.delete(key)
            return True
        return False

    @staticmethod
    def is_rate_limited(email):
        """检查发送频率限制（每分钟最多1次，每小时最多5次）"""
        minute_key = f"rate_limit_minute:{email}"
        hour_key = f"rate_limit_hour:{email}"

        minute_count = redis_client.get(minute_key) or 0
        hour_count = redis_client.get(hour_key) or 0

        if int(minute_count) >= 1:
            return True, "请等待60秒后再试"
        if int(hour_count) >= 5:
            return True, "每小时最多发送5次验证码"

        return False, ""

    @staticmethod
    def increment_rate_limit(email):
        """增加发送频率计数"""
        minute_key = f"rate_limit_minute:{email}"
        hour_key = f"rate_limit_hour:{email}"

        # 分钟计数（60秒过期）
        redis_client.incr(minute_key)
        redis_client.expire(minute_key, 60)

        # 小时计数（3600秒过期）
        redis_client.incr(hour_key)
        redis_client.expire(hour_key, 3600)