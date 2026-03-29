from app import db
from datetime import datetime

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.Enum('customer', 'counter_staff', 'kitchen_staff', 'billing_staff', 'admin', name='user_roles'), nullable=False, default='customer')
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    orders = db.relationship('Order', backref='user', lazy=True)

    def to_dict(self):
        return {'id': self.id, 'name': self.name, 'email': self.email, 'role': self.role, 'is_active': self.is_active}


class Table(db.Model):
    __tablename__ = 'tables'
    id = db.Column(db.Integer, primary_key=True)
    table_number = db.Column(db.String(10), unique=True, nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    qr_code = db.Column(db.Text)
    status = db.Column(db.Enum('available', 'occupied', 'reserved', 'unavailable', name='table_status'), default='available')
    current_session_id = db.Column(db.String(36), nullable=True)  # active session UUID
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    orders = db.relationship('Order', backref='table', lazy=True)

    def to_dict(self):
        return {'id': self.id, 'table_number': self.table_number, 'capacity': self.capacity, 'status': self.status, 'qr_code': self.qr_code, 'current_session_id': self.current_session_id}


class Category(db.Model):
    __tablename__ = 'categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    menu_items = db.relationship('MenuItem', backref='category', lazy=True)

    def to_dict(self):
        return {'id': self.id, 'name': self.name, 'description': self.description}


class MenuItem(db.Model):
    __tablename__ = 'menu_items'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    image_url = db.Column(db.Text)
    is_available = db.Column(db.Boolean, default=True)
    prep_time = db.Column(db.Integer)  # minutes
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    order_items = db.relationship('OrderItem', backref='menu_item', lazy=True)

    def to_dict(self):
        return {
            'id': self.id, 'name': self.name, 'description': self.description,
            'price': float(self.price), 'category_id': self.category_id,
            'image_url': self.image_url, 'is_available': self.is_available,
            'prep_time': self.prep_time,
            'category': self.category.to_dict() if self.category else None
        }


class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(50), unique=True, nullable=False)
    table_id = db.Column(db.Integer, db.ForeignKey('tables.id'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    session_id = db.Column(db.String(36), nullable=True)  # dining session UUID
    order_type = db.Column(db.Enum('qr', 'counter', name='order_type'), nullable=False)
    status = db.Column(db.Enum('pending', 'preparing', 'ready', 'served', 'completed', 'cancelled', name='order_status'), default='pending')
    subtotal = db.Column(db.Numeric(10, 2), default=0)
    tax = db.Column(db.Numeric(10, 2), default=0)
    discount = db.Column(db.Numeric(10, 2), default=0)
    total_amount = db.Column(db.Numeric(10, 2), default=0)
    special_notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items = db.relationship('OrderItem', backref='order', lazy=True, cascade='all, delete-orphan')
    payment = db.relationship('Payment', backref='order', uselist=False)
    receipt = db.relationship('Receipt', backref='order', uselist=False)

    def to_dict(self):
        return {
            'id': self.id, 'order_number': self.order_number,
            'table_id': self.table_id, 'order_type': self.order_type,
            'session_id': self.session_id,
            'status': self.status, 'subtotal': float(self.subtotal),
            'tax': float(self.tax), 'discount': float(self.discount),
            'total_amount': float(self.total_amount),
            'special_notes': self.special_notes,
            'created_at': self.created_at.isoformat(),
            'items': [i.to_dict() for i in self.items],
            'table': self.table.to_dict() if self.table else None
        }


class OrderItem(db.Model):
    __tablename__ = 'order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_items.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    special_instructions = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'menu_item_id': self.menu_item_id,
            'quantity': self.quantity, 'price': float(self.price),
            'special_instructions': self.special_instructions,
            'menu_item': self.menu_item.to_dict() if self.menu_item else None
        }


class Payment(db.Model):
    __tablename__ = 'payments'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    payment_method = db.Column(db.String(50))  # razorpay, cash
    razorpay_order_id = db.Column(db.String(255))
    razorpay_payment_id = db.Column(db.String(255))
    razorpay_signature = db.Column(db.String(255))
    status = db.Column(db.Enum('pending', 'paid', 'failed', 'refunded', name='payment_status'), default='pending')
    paid_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'order_id': self.order_id, 'amount': float(self.amount),
            'payment_method': self.payment_method, 'status': self.status,
            'razorpay_order_id': self.razorpay_order_id,
            'paid_at': self.paid_at.isoformat() if self.paid_at else None
        }


class Receipt(db.Model):
    __tablename__ = 'receipts'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    receipt_number = db.Column(db.String(50), unique=True, nullable=False)
    pdf_url = db.Column(db.Text)
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'order_id': self.order_id,
            'receipt_number': self.receipt_number, 'pdf_url': self.pdf_url,
            'generated_at': self.generated_at.isoformat()
        }
