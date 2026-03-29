from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import MenuItem, Category
import json

menu_bp = Blueprint('menu', __name__)

@menu_bp.route('/menu', methods=['GET'])
def get_menu():
    category_id  = request.args.get('category_id')
    show_all     = request.args.get('show_all', 'false').lower() == 'true'
    query = MenuItem.query if show_all else MenuItem.query.filter_by(is_available=True)
    if category_id:
        query = query.filter_by(category_id=category_id)
    return jsonify([item.to_dict() for item in query.all()])

@menu_bp.route('/menu/<int:item_id>', methods=['GET'])
def get_menu_item(item_id):
    item = MenuItem.query.get_or_404(item_id)
    return jsonify(item.to_dict())

@menu_bp.route('/menu', methods=['POST'])
@jwt_required()
def create_menu_item():
    identity = json.loads(get_jwt_identity())
    if identity['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    data = request.get_json()
    item = MenuItem(
        name=data['name'], description=data.get('description'),
        price=data['price'], category_id=data.get('category_id'),
        image_url=data.get('image_url'), prep_time=data.get('prep_time')
    )
    db.session.add(item)
    db.session.commit()
    return jsonify(item.to_dict()), 201

@menu_bp.route('/menu/<int:item_id>', methods=['PUT'])
@jwt_required()
def update_menu_item(item_id):
    identity = json.loads(get_jwt_identity())
    if identity['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    item = MenuItem.query.get_or_404(item_id)
    data = request.get_json()
    for field in ['name', 'description', 'price', 'category_id', 'image_url', 'is_available', 'prep_time']:
        if field in data:
            setattr(item, field, data[field])
    db.session.commit()
    return jsonify(item.to_dict())

@menu_bp.route('/menu/<int:item_id>', methods=['DELETE'])
@jwt_required()
def delete_menu_item(item_id):
    identity = json.loads(get_jwt_identity())
    if identity['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    item = MenuItem.query.get_or_404(item_id)
    from app.models import OrderItem
    has_orders = OrderItem.query.filter_by(menu_item_id=item_id).first()
    if has_orders:
        # Item has order history — just mark unavailable to preserve records
        item.is_available = False
        item.name = f"{item.name} (Removed)"
        db.session.commit()
        return jsonify({'message': 'Item marked as unavailable (has order history)', 'action': 'deactivated'})
    else:
        # No order history — safe to fully delete
        db.session.delete(item)
        db.session.commit()
        return jsonify({'message': 'Deleted', 'action': 'deleted'})

@menu_bp.route('/categories', methods=['GET'])
def get_categories():
    return jsonify([c.to_dict() for c in Category.query.all()])

@menu_bp.route('/categories', methods=['POST'])
@jwt_required()
def create_category():
    identity = json.loads(get_jwt_identity())
    if identity['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    data = request.get_json()
    cat = Category(name=data['name'], description=data.get('description'))
    db.session.add(cat)
    db.session.commit()
    return jsonify(cat.to_dict()), 201
