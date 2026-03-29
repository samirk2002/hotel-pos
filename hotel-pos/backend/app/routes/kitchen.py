from datetime import datetime
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from app import db, socketio
from app.models import Order

kitchen_bp = Blueprint('kitchen', __name__)

@kitchen_bp.route('/orders', methods=['GET'])
@jwt_required()
def get_kitchen_orders():
    orders = Order.query.filter(
        Order.status.in_(['pending', 'preparing'])
    ).order_by(Order.created_at.asc()).all()
    return jsonify([o.to_dict() for o in orders])

@kitchen_bp.route('/orders/<int:order_id>', methods=['PATCH'])
@jwt_required()
def update_kitchen_order(order_id):
    order = Order.query.get_or_404(order_id)
    data = request.get_json()
    allowed = ['preparing', 'ready']
    if data['status'] not in allowed:
        return jsonify({'error': f'Kitchen can only set status to: {allowed}'}), 400
    order.status = data['status']
    order.updated_at = datetime.utcnow()
    db.session.commit()
    socketio.emit('order_status_update', {'order_id': order_id, 'status': data['status']})
    if data['status'] == 'ready':
        socketio.emit('order_ready', {'order_id': order_id, 'order_number': order.order_number}, room='billing')
    return jsonify(order.to_dict())
