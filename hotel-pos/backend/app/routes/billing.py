import hmac
import hashlib
import uuid
from datetime import datetime
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required
from app import db, socketio
from app.models import Order, Payment, Receipt, Table

billing_bp = Blueprint('billing', __name__)

def get_razorpay_client():
    import razorpay
    return razorpay.Client(auth=(
        current_app.config['RAZORPAY_KEY_ID'],
        current_app.config['RAZORPAY_KEY_SECRET']
    ))

def _build_table_bill(table_id):
    """Return all active (non-completed, non-cancelled) orders for a table merged into one bill."""
    orders = Order.query.filter_by(table_id=table_id).filter(
        Order.status.in_(['pending', 'preparing', 'ready', 'served'])
    ).order_by(Order.created_at.asc()).all()
    if not orders:
        return None

    # Use the earliest order's created_at as session start
    session_start = orders[0].created_at

    all_items = []
    for order in orders:
        for item in order.items:
            all_items.append({
                'order_number': order.order_number,
                'name': item.menu_item.name if item.menu_item else 'Unknown',
                'quantity': item.quantity,
                'price': float(item.price),
                'subtotal': float(item.price) * item.quantity,
            })

    subtotal = sum(float(o.subtotal) for o in orders)
    tax      = sum(float(o.tax) for o in orders)
    discount = sum(float(o.discount) for o in orders)
    total    = subtotal + tax - discount

    return {
        'table_id': table_id,
        'table_number': orders[0].table.table_number if orders[0].table else str(table_id),
        'order_ids': [o.id for o in orders],
        'order_numbers': [o.order_number for o in orders],
        'session_start': session_start.isoformat(),
        'items': all_items,
        'subtotal': round(subtotal, 2),
        'tax': round(tax, 2),
        'discount': round(discount, 2),
        'total': round(total, 2),
    }

# ── Get merged bill for a table ───────────────────────────────────────────────
@billing_bp.route('/table/<int:table_id>/bill', methods=['GET'])
@jwt_required()
def get_table_bill(table_id):
    bill = _build_table_bill(table_id)
    if not bill:
        return jsonify({'error': 'No active orders for this table'}), 404
    return jsonify(bill)

# ── Get all tables that have billable orders ──────────────────────────────────
@billing_bp.route('/tables/pending', methods=['GET'])
@jwt_required()
def get_pending_tables():
    orders = Order.query.filter(
        Order.status.in_(['ready', 'served']),
        Order.table_id.isnot(None)
    ).all()

    # Group by table
    table_map = {}
    for order in orders:
        tid = order.table_id
        if tid not in table_map:
            table_map[tid] = {
                'table_id': tid,
                'table_number': order.table.table_number if order.table else str(tid),
                'order_count': 0,
                'total': 0.0,
                'statuses': set(),
            }
        table_map[tid]['order_count'] += 1
        table_map[tid]['total'] += float(order.total_amount)
        table_map[tid]['statuses'].add(order.status)

    result = []
    for t in table_map.values():
        t['statuses'] = list(t['statuses'])
        t['total'] = round(t['total'], 2)
        result.append(t)

    return jsonify(result)

# ── Process payment for entire table ─────────────────────────────────────────
@billing_bp.route('/table/<int:table_id>/pay', methods=['POST'])
def pay_table(table_id):
    data = request.get_json()
    bill = _build_table_bill(table_id)
    if not bill:
        return jsonify({'error': 'No active orders for this table'}), 404

    orders = Order.query.filter(
        Order.id.in_(bill['order_ids'])
    ).all()

    if data.get('payment_method') == 'cash':
        # Mark all orders completed and create one payment per order
        for order in orders:
            payment = Payment(
                order_id=order.id,
                amount=order.total_amount,
                payment_method='cash',
                status='paid',
                paid_at=datetime.utcnow()
            )
            order.status = 'completed'
            db.session.add(payment)

        # Free the table and clear session
        table = db.session.get(Table, table_id)
        if table:
            table.status = 'available'
            table.current_session_id = None

        db.session.commit()

        # Generate one receipt for the whole table
        receipt_number = f"RCP-{uuid.uuid4().hex[:8].upper()}"
        receipts = []
        for order in orders:
            r = Receipt(order_id=order.id, receipt_number=f"{receipt_number}-{order.id}")
            db.session.add(r)
            receipts.append(r)
        db.session.commit()

        try:
            socketio.emit('table_paid', {'table_id': table_id})
            socketio.emit('order_status_update', {'table_id': table_id, 'status': 'completed'})
            socketio.emit('table_status_update', {'table_id': table_id, 'status': 'available'})
        except Exception:
            pass

        return jsonify({
            'message': 'Payment successful',
            'receipt_number': receipt_number,
            'total_paid': bill['total'],
            'payment_method': 'cash'
        })

    # Razorpay — create one payment order for the full table total
    if not current_app.config.get('RAZORPAY_KEY_ID') or \
       current_app.config.get('RAZORPAY_KEY_ID') == 'rzp_test_YourActualKeyId' or \
       not current_app.config.get('RAZORPAY_KEY_SECRET') or \
       current_app.config.get('RAZORPAY_KEY_SECRET') == 'YourActualKeySecret':
        return jsonify({'error': 'Online payment is not configured. Please pay by cash or contact staff.'}), 503

    try:
        client = get_razorpay_client()
        rz_order = client.order.create({
            'amount': int(bill['total'] * 100),
            'currency': 'INR',
            'receipt': f"TABLE-{table_id}-{uuid.uuid4().hex[:4].upper()}"
        })
    except Exception as e:
        return jsonify({'error': f'Payment gateway error: {str(e)}'}), 502

    # Store razorpay order id on the first order for verification
    first_order = orders[0]
    payment = Payment(
        order_id=first_order.id,
        amount=bill['total'],
        payment_method='razorpay',
        razorpay_order_id=rz_order['id']
    )
    db.session.add(payment)
    db.session.commit()

    return jsonify({
        'razorpay_order_id': rz_order['id'],
        'amount': rz_order['amount'],
        'key': current_app.config['RAZORPAY_KEY_ID'],
        'table_id': table_id,
        'all_order_ids': bill['order_ids']
    })

# ── Verify Razorpay payment for table ────────────────────────────────────────
@billing_bp.route('/table/payment/verify', methods=['POST'])
def verify_table_payment():
    data = request.get_json()
    payment = Payment.query.filter_by(razorpay_order_id=data['razorpay_order_id']).first_or_404()

    sig = hmac.new(
        current_app.config['RAZORPAY_KEY_SECRET'].encode(),
        f"{data['razorpay_order_id']}|{data['razorpay_payment_id']}".encode(),
        hashlib.sha256
    ).hexdigest()

    if sig != data['razorpay_signature']:
        return jsonify({'error': 'Invalid signature'}), 400

    payment.razorpay_payment_id = data['razorpay_payment_id']
    payment.razorpay_signature  = data['razorpay_signature']
    payment.status   = 'paid'
    payment.paid_at  = datetime.utcnow()

    # Complete all orders for this table
    table_id = payment.order.table_id
    orders = Order.query.filter(
        Order.table_id == table_id,
        Order.status.in_(['pending', 'preparing', 'ready', 'served'])
    ).all()

    receipt_number = f"RCP-{uuid.uuid4().hex[:8].upper()}"
    for order in orders:
        order.status = 'completed'
        r = Receipt(order_id=order.id, receipt_number=f"{receipt_number}-{order.id}")
        db.session.add(r)

    table = db.session.get(Table, table_id)
    if table:
        table.status = 'available'
        table.current_session_id = None

    db.session.commit()

    try:
        socketio.emit('table_paid', {'table_id': table_id})
        socketio.emit('table_status_update', {'table_id': table_id, 'status': 'available'})
    except Exception:
        pass

    return jsonify({'message': 'Payment verified', 'receipt_number': receipt_number})

# ── Customer requests bill with payment method choice ────────────────────────
@billing_bp.route('/table/<int:table_id>/request', methods=['POST'])
def customer_request_bill(table_id):
    data = request.get_json()
    payment_method = data.get('payment_method', 'cash')  # cash | online
    bill = _build_table_bill(table_id)
    if not bill:
        return jsonify({'error': 'No active orders for this table'}), 404
    try:
        socketio.emit('bill_requested', {
            'table_id': table_id,
            'table_number': bill['table_number'],
            'payment_method': payment_method,
            'total': bill['total'],
            'order_numbers': bill['order_numbers'],
        })
    except Exception:
        pass
    return jsonify({'message': 'Bill request sent', 'bill': bill})

# ── Generate PDF receipt for table ───────────────────────────────────────────
@billing_bp.route('/table/<int:table_id>/receipt/pdf', methods=['GET'])
def get_table_receipt_pdf(table_id):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table as RLTable, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from flask import make_response
    from app.models import Table as TableModel
    import io as _io

    # Get the table to find the last completed session
    table_obj = db.session.get(TableModel, table_id)
    table_number = table_obj.table_number if table_obj else str(table_id)

    # Find the most recent completed session for this table
    # Get the last paid order for this table to identify the session
    last_paid = Order.query.filter_by(table_id=table_id, status='completed')\
        .order_by(Order.updated_at.desc()).first()

    if not last_paid:
        return jsonify({'error': 'No completed orders found for this table'}), 404

    # Use session_id if available, otherwise fall back to orders completed at same time
    if last_paid.session_id:
        orders = Order.query.filter_by(
            table_id=table_id,
            session_id=last_paid.session_id,
            status='completed'
        ).order_by(Order.created_at.asc()).all()
    else:
        # Fallback for old orders without session_id: group by completion time (within 10 mins)
        from datetime import timedelta
        cutoff = last_paid.updated_at - timedelta(minutes=10)
        orders = Order.query.filter_by(table_id=table_id, status='completed')\
            .filter(Order.updated_at >= cutoff)\
            .order_by(Order.created_at.asc()).all()

    if not orders:
        return jsonify({'error': 'No orders found for this session'}), 404

    all_items = []
    subtotal = tax = discount = 0
    for order in orders:
        for item in order.items:
            all_items.append([
                item.menu_item.name if item.menu_item else 'Item',
                str(item.quantity),
                f"Rs.{float(item.price):.2f}",
                f"Rs.{float(item.price) * item.quantity:.2f}"
            ])
        subtotal += float(order.subtotal)
        tax      += float(order.tax)
        discount += float(order.discount)

    total = subtotal + tax - discount

    buf = _io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            rightMargin=20*mm, leftMargin=20*mm,
                            topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    story  = []

    # Hotel header
    hotel_name    = current_app.config.get('HOTEL_NAME', 'Hotel POS')
    hotel_address = current_app.config.get('HOTEL_ADDRESS', '')
    hotel_phone   = current_app.config.get('HOTEL_PHONE', '')
    hotel_email   = current_app.config.get('HOTEL_EMAIL', '')
    hotel_gstin   = current_app.config.get('HOTEL_GSTIN', '')
    now_str = (datetime.utcnow() + __import__('datetime').timedelta(hours=5, minutes=30)).strftime('%d %b %Y  %I:%M %p') + ' IST'
    receipt_no    = f"RCP-{orders[0].session_id[:8].upper() if orders[0].session_id else uuid.uuid4().hex[:8].upper()}"

    title_style = styles['Title']
    center_style = styles['Normal']
    center_style.alignment = 1  # center

    story.append(Paragraph(f'<b>{hotel_name}</b>', title_style))
    if hotel_address:
        story.append(Paragraph(hotel_address, center_style))
    if hotel_phone or hotel_email:
        contact = ' | '.join(filter(None, [hotel_phone, hotel_email]))
        story.append(Paragraph(contact, center_style))
    if hotel_gstin:
        story.append(Paragraph(f'GSTIN: {hotel_gstin}', center_style))
    story.append(Spacer(1, 4*mm))

    # Receipt info box
    info_data = [
        ['Receipt No:', receipt_no, 'Date & Time:', now_str],
        ['Table:', table_number, 'Orders:', ', '.join(o.order_number for o in orders)],
    ]
    info_table = RLTable(info_data, colWidths=[30*mm, 65*mm, 30*mm, 55*mm])
    info_table.setStyle(TableStyle([
        ('FONTSIZE',   (0,0), (-1,-1), 9),
        ('FONTNAME',   (0,0), (0,-1), 'Helvetica-Bold'),
        ('FONTNAME',   (2,0), (2,-1), 'Helvetica-Bold'),
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f9fafb')),
        ('BOX',        (0,0), (-1,-1), 0.5, colors.HexColor('#e5e7eb')),
        ('PADDING',    (0,0), (-1,-1), 5),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 5*mm))

    # Items table
    header = [['Item', 'Qty', 'Unit Price', 'Amount']]
    data_rows = header + all_items
    t = RLTable(data_rows, colWidths=[85*mm, 20*mm, 40*mm, 35*mm])
    t.setStyle(TableStyle([
        ('BACKGROUND',    (0, 0), (-1, 0), colors.HexColor('#1e3a5f')),
        ('TEXTCOLOR',     (0, 0), (-1, 0), colors.white),
        ('FONTNAME',      (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE',      (0, 0), (-1,-1), 10),
        ('ROWBACKGROUNDS',(0, 1), (-1,-1), [colors.white, colors.HexColor('#f9fafb')]),
        ('GRID',          (0, 0), (-1,-1), 0.5, colors.HexColor('#e5e7eb')),
        ('ALIGN',         (1, 0), (-1,-1), 'RIGHT'),
        ('PADDING',       (0, 0), (-1,-1), 6),
    ]))
    story.append(t)
    story.append(Spacer(1, 4*mm))

    # Totals
    totals_data = [
        ['', 'Subtotal', f'Rs.{subtotal:.2f}'],
        ['', 'GST (5%)', f'Rs.{tax:.2f}'],
    ]
    if discount > 0:
        totals_data.append(['', 'Discount', f'- Rs.{discount:.2f}'])
    totals_data.append(['', 'GRAND TOTAL', f'Rs.{total:.2f}'])

    totals = RLTable(totals_data, colWidths=[90*mm, 50*mm, 40*mm])
    totals.setStyle(TableStyle([
        ('FONTNAME',  (1, -1), (-1,-1), 'Helvetica-Bold'),
        ('FONTSIZE',  (1, -1), (-1,-1), 12),
        ('FONTSIZE',  (0,  0), (-1,-2), 10),
        ('ALIGN',     (1,  0), (-1,-1), 'RIGHT'),
        ('LINEABOVE', (1, -1), (-1,-1), 1.5, colors.HexColor('#1e3a5f')),
        ('PADDING',   (0,  0), (-1,-1), 5),
        ('TEXTCOLOR', (1, -1), (-1,-1), colors.HexColor('#16a34a')),
    ]))
    story.append(totals)
    story.append(Spacer(1, 8*mm))
    story.append(Paragraph('<i>Thank you for dining with us! We hope to see you again.</i>', styles['Normal']))

    doc.build(story)
    buf.seek(0)

    response = make_response(buf.read())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename=receipt-table-{table_number}.pdf'
    return response

# ── Keep old single-order endpoints for backward compat ──────────────────────
@billing_bp.route('/order/<int:order_id>', methods=['GET'])
@jwt_required()
def get_bill(order_id):
    order = Order.query.get_or_404(order_id)
    return jsonify(order.to_dict())

# ── Hotel info (public) ───────────────────────────────────────────────────────
@billing_bp.route('/hotel-info', methods=['GET'])
def get_hotel_info():
    return jsonify({
        'name': current_app.config['HOTEL_NAME'],
        'address': current_app.config['HOTEL_ADDRESS'],
        'phone': current_app.config['HOTEL_PHONE'],
        'email': current_app.config['HOTEL_EMAIL'],
        'gstin': current_app.config['HOTEL_GSTIN'],
    })
