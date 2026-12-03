
from flask import Flask
from config import Config
from app.models import db, User
from flask_login import LoginManager

login_manager = LoginManager()
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Temporary endpoint: Check Render outbound IP
    @app.route('/debug-ip')
    def debug_ip():
        import requests
        try:
            response = requests.get(
                'https://ipinfo.io/json',
                timeout=10
            )
            return response.json()
        except Exception as e:
            return {'error': str(e)}, 500

    # Temporary endpoint: Test Gemini API
    @app.route('/debug-gemini')
    def debug_gemini():
        from google import genai
        import os

        try:
            api_key = os.environ.get('GEMINI_API_KEY')
            model = os.environ.get('GEMINI_MODEL')

            if not api_key:
                return {
                    'status': 'error',
                    'error': 'GEMINI_API_KEY is not configured'
                }, 500

            if not model:
                return {
                    'status': 'error',
                    'error': 'GEMINI_MODEL is not configured'
                }, 500

            client = genai.Client(api_key=api_key)

            response = client.models.generate_content(
                model=model,
                contents="Reply with exactly: OK"
            )

            return {
                'status': 'success',
                'model': model,
                'response': response.text
            }

        except Exception as e:
            return {
                'status': 'error',
                'error': str(e)
            }, 500

    db.init_app(app)
    login_manager.init_app(app)

    with app.app_context():
        import sys, importlib
        if 'app.routes' in sys.modules:
            importlib.reload(sys.modules['app.routes'])
        else:
            from app import routes

        from app.ai_routes import ai_bp, ai_ui_bp
        if 'ai' not in app.blueprints:
            app.register_blueprint(ai_bp)
        if 'ai_ui' not in app.blueprints:
            app.register_blueprint(ai_ui_bp)

        # Automatically create tables if they do not exist
        db.create_all()

        # In production and normal runs, automatically seed system vocabulary on startup
        if not app.config.get('TESTING', False):
            from seed import auto_init_and_seed
            auto_init_and_seed(app)

        # Clean up session and dispose engine connections from startup so that
        # Gunicorn worker forks do not inherit pre-existing open TCP/SSL sockets (PostgreSQL)
        try:
            db.session.remove()
            if db.engine.dialect.name in ('postgresql', 'postgres'):
                db.engine.dispose()
        except Exception:
            pass

    return app
