import qrcode
import base64
import json
import os
from io import BytesIO
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import Table

tables_bp = Blueprint('tables', __name__)

def generate_qr_base64(table_id, frontend_url=None):
    if frontend_url is None:
        frontend_url = os.getenv('FRONTEND_URL', 'http://localhost:3000')
    url = f"{frontend_url}/table/{table_id}"
    qr = qrcode.make(url)
    buffer = BytesIO()
    qr.save(buffer, format='PNG')
    return base64.b64encode(buffer.getvalue()).decode()

@tables_bp.route('/tables', methods=['GET'])
@jwt_required()
def get_tables():
    return jsonify([t.to_dict() for t in Table.query.all()])

@tables_bp.route('/tables/<int:table_id>', methods=['GET'])
def get_table(table_id):
    table = Table.query.get_or_404(table_id)
    return jsonify(table.to_dict())

@tables_bp.route('/tables', methods=['POST'])
@jwt_required()
def create_table():
    identity = json.loads(get_jwt_identity())
    if identity['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    data = request.get_json()
    table = Table(table_number=data['table_number'], capacity=data['capacity'])
    db.session.add(table)
    db.session.flush()
    table.qr_code = generate_qr_base64(table.id)
    db.session.commit()
    return jsonify(table.to_dict()), 201

@tables_bp.route('/tables/<int:table_id>', methods=['PUT'])
@jwt_required()
def update_table(table_id):
    identity = json.loads(get_jwt_identity())
    if identity['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    table = Table.query.get_or_404(table_id)
    data = request.get_json()
    for field in ['table_number', 'capacity', 'status']:
        if field in data:
            setattr(table, field, data[field])
    db.session.commit()
    return jsonify(table.to_dict())

@tables_bp.route('/tables/<int:table_id>', methods=['DELETE'])
@jwt_required()
def delete_table(table_id):
    identity = json.loads(get_jwt_identity())
    if identity['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    table = Table.query.get_or_404(table_id)
    db.session.delete(table)
    db.session.commit()
    return jsonify({'message': 'Deleted'})

@tables_bp.route('/tables/<int:table_id>/qr', methods=['GET'])
def get_qr(table_id):
    table = Table.query.get_or_404(table_id)
    return jsonify({'qr_code': table.qr_code})

@tables_bp.route('/tables/<int:table_id>/status', methods=['GET'])
def get_table_status(table_id):
    table = Table.query.get_or_404(table_id)
    return jsonify({
        'id': table.id,
        'table_number': table.table_number,
        'status': table.status,
        'current_session_id': table.current_session_id
    })
