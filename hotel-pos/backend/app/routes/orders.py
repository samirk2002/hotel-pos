import uuid
import json
from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, verify_jwt_in_request
from app import db, socketio
from app.models import Order, OrderItem, MenuItem, Table

orders_bp = Blueprint('orders', __name__)

TAX_RATE = 0.05

def recalc_order(order):
    subtotal = sum(float(i.price) * i.quantity for i in order.items)
    tax = round(subtotal * TAX_RATE, 2)
    order.subtotal = subtotal
    order.tax = tax
    order.total_amount = subtotal + tax - float(order.discount)

@orders_bp.route('/orders', methods=['POST'])
def create_order():
    data = request.get_json()
    user_id = None
    try:
        verify_jwt_in_request(optional=True)
        raw = get_jwt_identity()
        if raw:
            user_id = json.loads(raw)['id']
    except Exception:
        pass

    items_data = []
    for item in data['items']:
        menu_item = MenuItem.query.get_or_404(item['menu_item_id'])
        items_data.append({
            'menu_item_id': item['menu_item_id'],
            'quantity': item['quantity'],
            'price': float(menu_item.price),
            'special_instructions': item.get('special_instructions')
        })

    subtotal = sum(i['price'] * i['quantity'] for i in items_data)
    tax = round(subtotal * TAX_RATE, 2)
    discount = float(data.get('discount', 0))

    order = Order(
        order_number=f"ORD-{uuid.uuid4().hex[:8].upper()}",
        table_id=data.get('table_id'),
        user_id=user_id,
        order_type=data.get('order_type', 'qr'),
        subtotal=subtotal, tax=tax, discount=discount,
        total_amount=subtotal + tax - discount,
        special_notes=data.get('special_notes')
    )
    db.session.add(order)
    db.session.flush()

    for item in items_data:
        db.session.add(OrderItem(order_id=order.id, **item))

    if data.get('table_id'):
        table = db.session.get(Table, data['table_id'])
        if table:
            if table.status == 'available' or not table.current_session_id:
                # New customer - generate fresh session
                import uuid as _uuid
                table.current_session_id = str(_uuid.uuid4())
            # Always mark occupied and attach session to order
            table.status = 'occupied'
            order.session_id = table.current_session_id

    db.session.commit()
    try:
        socketio.emit('new_order', order.to_dict(), room='kitchen')
    except Exception:
        pass
    return jsonify(order.to_dict()), 201


@orders_bp.route('/orders', methods=['GET'])
@jwt_required()
def get_orders():
    identity = json.loads(get_jwt_identity())
    if identity['role'] == 'customer':
        orders = Order.query.filter_by(user_id=identity['id']).order_by(Order.created_at.desc()).all()
    else:
        orders = Order.query.order_by(Order.created_at.desc()).all()
    return jsonify([o.to_dict() for o in orders])


@orders_bp.route('/orders/<int:order_id>', methods=['GET'])
def get_order(order_id):
    order = Order.query.get_or_404(order_id)
    return jsonify(order.to_dict())


# No JWT required — customer can update status without login
@orders_bp.route('/orders/<int:order_id>/status', methods=['PATCH'])
def update_order_status(order_id):
    order = Order.query.get_or_404(order_id)
    data = request.get_json()
    new_status = data['status']

    # Only staff/admin can set completed — check JWT if present
    staff_only = ['completed']
    if new_status in staff_only:
        try:
            verify_jwt_in_request()
        except Exception:
            return jsonify({'error': 'Authentication required'}), 401

    order.status = new_status
    order.updated_at = datetime.utcnow()

    if new_status == 'completed' and order.table:
        # Check if ALL orders for this table are now completed/cancelled
        active = Order.query.filter_by(table_id=order.table_id).filter(
            Order.status.in_(['pending', 'preparing', 'ready', 'served']),
            Order.id != order.id
        ).first()
        if not active:
            order.table.status = 'available'
            order.table.current_session_id = None

    db.session.commit()
    try:
        socketio.emit('order_status_update', {'order_id': order_id, 'status': new_status})
    except Exception:
        pass
    return jsonify(order.to_dict())


@orders_bp.route('/orders/<int:order_id>', methods=['DELETE'])
@jwt_required()
def cancel_order(order_id):
    order = Order.query.get_or_404(order_id)
    if order.status not in ['pending']:
        return jsonify({'error': 'Only pending orders can be cancelled'}), 400
    order.status = 'cancelled'
    if order.table:
        order.table.status = 'available'
    db.session.commit()
    return jsonify({'message': 'Order cancelled'})


# Add items to existing order — no JWT needed (customer flow)
@orders_bp.route('/orders/<int:order_id>/add-items', methods=['POST'])
def add_items_to_order(order_id):
    order = Order.query.get_or_404(order_id)
    if order.status in ['completed', 'cancelled']:
        return jsonify({'error': 'Cannot add items to a completed or cancelled order'}), 400

    data = request.get_json()
    new_items_data = []
    for item in data['items']:
        menu_item = MenuItem.query.get_or_404(item['menu_item_id'])
        new_items_data.append({
            'menu_item_id': item['menu_item_id'],
            'quantity': item['quantity'],
            'price': float(menu_item.price),
            'special_instructions': item.get('special_instructions')
        })

    new_order_items = []
    for item in new_items_data:
        oi = OrderItem(order_id=order.id, **item)
        db.session.add(oi)
        new_order_items.append(oi)

    db.session.flush()

    # Recalculate totals from all items
    recalc_order(order)
    order.updated_at = datetime.utcnow()

    db.session.commit()

    # Emit only the NEW items to kitchen — not the full order
    new_items_payload = {
        'order_id': order.id,
        'order_number': order.order_number,
        'table': order.table.to_dict() if order.table else None,
        'new_items': [
            {
                'name': MenuItem.query.get(i['menu_item_id']).name,
                'quantity': i['quantity'],
                'special_instructions': i.get('special_instructions')
            }
            for i in new_items_data
        ],
        'type': 'additional_items'
    }
    try:
        socketio.emit('additional_items', new_items_payload, room='kitchen')
        # Also update billing with new total
        socketio.emit('order_updated', order.to_dict())
    except Exception:
        pass

    return jsonify(order.to_dict()), 200


@orders_bp.route('/orders/table/<int:table_id>', methods=['GET'])
def get_orders_by_table(table_id):
    orders = Order.query.filter_by(table_id=table_id).filter(
        Order.status.notin_(['completed', 'cancelled'])
    ).order_by(Order.created_at.asc()).all()
    return jsonify([o.to_dict() for o in orders])
