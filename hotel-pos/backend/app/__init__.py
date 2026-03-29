from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_socketio import SocketIO
from flask_cors import CORS
from flask_bcrypt import Bcrypt
from config import config

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()
socketio = SocketIO()
bcrypt = Bcrypt()

def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    bcrypt.init_app(app)
    CORS(app, origins=['http://localhost:3000', 'http://localhost:3001', f'http://10.104.253.185:3000', f'http://10.104.253.185:3001'], supports_credentials=True)
    socketio.init_app(
        app, 
        cors_allowed_origins=['http://localhost:3000', 'http://localhost:3001', 'http://10.104.253.185:3000', 'http://10.104.253.185:3001'], 
        async_mode='threading',
        logger=True,
        engineio_logger=True
    )

    from app.routes.auth import auth_bp
    from app.routes.menu import menu_bp
    from app.routes.tables import tables_bp
    from app.routes.orders import orders_bp
    from app.routes.kitchen import kitchen_bp
    from app.routes.billing import billing_bp
    from app.routes.admin import admin_bp

    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(menu_bp, url_prefix='/api')
    app.register_blueprint(tables_bp, url_prefix='/api')
    app.register_blueprint(orders_bp, url_prefix='/api')
    app.register_blueprint(kitchen_bp, url_prefix='/api/kitchen')
    app.register_blueprint(billing_bp, url_prefix='/api/billing')
    app.register_blueprint(admin_bp, url_prefix='/api/admin')

    return app
