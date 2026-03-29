import json
from functools import wraps
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, request, make_response, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy import func, cast, Date
from app import db, bcrypt
from app.models import User, Order, MenuItem, Table, Payment, OrderItem, Category

admin_bp = Blueprint('admin', __name__)

def admin_required(fn):
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        identity = json.loads(get_jwt_identity())
        if identity['role'] != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        return fn(*args, **kwargs)
    return wrapper

def to_ist(dt):
    """Convert UTC datetime to IST string."""
    if dt is None:
        return None
    ist = dt + timedelta(hours=5, minutes=30)
    return ist.strftime('%d %b %Y %I:%M %p')

def parse_date_range(args):
    """Parse date range from request args. Returns (start_utc, end_utc)."""
    period = args.get('period', 'today')
    now_utc = datetime.utcnow()

    if period == 'today':
        start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=5, minutes=30)
        end   = start + timedelta(days=1)
    elif period == 'yesterday':
        start = (now_utc - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=5, minutes=30)
        end   = start + timedelta(days=1)
    elif period == 'week':
        start = (now_utc - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
        end   = now_utc
    elif period == 'month':
        start = (now_utc - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)
        end   = now_utc
    elif period == 'custom':
        try:
            start = datetime.strptime(args.get('start'), '%Y-%m-%d')
            end   = datetime.strptime(args.get('end'),   '%Y-%m-%d') + timedelta(days=1)
        except Exception:
            start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
            end   = now_utc
    else:
        start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
        end   = now_utc

    return start, end

# ── Dashboard stats ───────────────────────────────────────────────────────────
@admin_bp.route('/dashboard', methods=['GET'])
@admin_required
def dashboard():
    total_orders   = Order.query.count()
    total_revenue  = db.session.query(func.sum(Payment.amount)).filter_by(status='paid').scalar() or 0
    active_tables  = Table.query.filter_by(status='occupied').count()
    pending_orders = Order.query.filter_by(status='pending').count()
    return jsonify({
        'total_orders':   total_orders,
        'total_revenue':  float(total_revenue),
        'active_tables':  active_tables,
        'pending_orders': pending_orders
    })

# ── Reports data ──────────────────────────────────────────────────────────────
@admin_bp.route('/reports', methods=['GET'])
@admin_required
def get_reports():
    start, end = parse_date_range(request.args)
    category_id = request.args.get('category_id', type=int)
    order_type  = request.args.get('order_type')   # qr | counter | all

    # Base order query
    q = Order.query.filter(
        Order.created_at >= start,
        Order.created_at <  end,
        Order.status.notin_(['cancelled'])
    )
    if order_type and order_type != 'all':
        q = q.filter(Order.order_type == order_type)

    orders = q.order_by(Order.created_at.desc()).all()

    # Revenue from paid payments in range
    paid_q = db.session.query(func.sum(Payment.amount)).join(Order).filter(
        Payment.status == 'paid',
        Order.created_at >= start,
        Order.created_at <  end
    )
    total_revenue = float(paid_q.scalar() or 0)

    # Orders by day (for chart)
    daily = db.session.query(
        cast(Order.created_at, Date).label('day'),
        func.count(Order.id).label('orders'),
        func.sum(Order.total_amount).label('revenue')
    ).filter(
        Order.created_at >= start,
        Order.created_at <  end,
        Order.status.notin_(['cancelled'])
    ).group_by(cast(Order.created_at, Date)).order_by(cast(Order.created_at, Date)).all()

    # Top selling items (with optional category filter)
    item_q = db.session.query(
        MenuItem.name,
        Category.name.label('category'),
        func.sum(OrderItem.quantity).label('qty'),
        func.sum(OrderItem.quantity * OrderItem.price).label('revenue')
    ).join(OrderItem, MenuItem.id == OrderItem.menu_item_id)\
     .join(Order, Order.id == OrderItem.order_id)\
     .join(Category, Category.id == MenuItem.category_id)\
     .filter(
        Order.created_at >= start,
        Order.created_at <  end,
        Order.status.notin_(['cancelled'])
     )
    if category_id:
        item_q = item_q.filter(MenuItem.category_id == category_id)
    top_items = item_q.group_by(MenuItem.name, Category.name)\
                      .order_by(func.sum(OrderItem.quantity).desc()).limit(10).all()

    # Payment method breakdown
    pay_breakdown = db.session.query(
        Payment.payment_method,
        func.count(Payment.id).label('count'),
        func.sum(Payment.amount).label('total')
    ).join(Order).filter(
        Payment.status == 'paid',
        Order.created_at >= start,
        Order.created_at <  end
    ).group_by(Payment.payment_method).all()

    # Category revenue
    cat_revenue = db.session.query(
        Category.name,
        func.sum(OrderItem.quantity * OrderItem.price).label('revenue'),
        func.sum(OrderItem.quantity).label('qty')
    ).join(MenuItem, MenuItem.category_id == Category.id)\
     .join(OrderItem, OrderItem.menu_item_id == MenuItem.id)\
     .join(Order, Order.id == OrderItem.order_id)\
     .filter(
        Order.created_at >= start,
        Order.created_at <  end,
        Order.status.notin_(['cancelled'])
     ).group_by(Category.name).order_by(func.sum(OrderItem.quantity * OrderItem.price).desc()).all()

    # Order type split
    type_split = db.session.query(
        Order.order_type,
        func.count(Order.id).label('count'),
        func.sum(Order.total_amount).label('revenue')
    ).filter(
        Order.created_at >= start,
        Order.created_at <  end,
        Order.status.notin_(['cancelled'])
    ).group_by(Order.order_type).all()

    return jsonify({
        'period':        {'start': start.isoformat(), 'end': end.isoformat()},
        'summary': {
            'total_orders':    len(orders),
            'total_revenue':   round(total_revenue, 2),
            'completed_orders': sum(1 for o in orders if o.status == 'completed'),
            'avg_order_value': round(total_revenue / len(orders), 2) if orders else 0,
        },
        'daily': [
            {'date': str(r.day), 'orders': r.orders, 'revenue': round(float(r.revenue or 0), 2)}
            for r in daily
        ],
        'top_items': [
            {'name': r.name, 'category': r.category, 'qty': int(r.qty), 'revenue': round(float(r.revenue or 0), 2)}
            for r in top_items
        ],
        'payment_breakdown': [
            {'method': r.payment_method or 'unknown', 'count': r.count, 'total': round(float(r.total or 0), 2)}
            for r in pay_breakdown
        ],
        'category_revenue': [
            {'category': r.name, 'revenue': round(float(r.revenue or 0), 2), 'qty': int(r.qty)}
            for r in cat_revenue
        ],
        'order_type_split': [
            {'type': r.order_type, 'count': r.count, 'revenue': round(float(r.revenue or 0), 2)}
            for r in type_split
        ],
        'orders': [
            {
                'order_number': o.order_number,
                'table':        o.table.table_number if o.table else '-',
                'type':         o.order_type,
                'status':       o.status,
                'items':        len(o.items),
                'total':        float(o.total_amount),
                'created_at':   to_ist(o.created_at),
            }
            for o in orders[:100]  # cap at 100 for JSON
        ]
    })

# ── Download PDF report ───────────────────────────────────────────────────────
@admin_bp.route('/reports/pdf', methods=['GET'])
@admin_required
def download_report_pdf():
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table as RLTable, TableStyle, Paragraph, Spacer, HRFlowable
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    import io as _io

    start, end = parse_date_range(request.args)
    period_label = request.args.get('period', 'today').capitalize()

    # Fetch same data
    orders = Order.query.filter(
        Order.created_at >= start, Order.created_at < end,
        Order.status.notin_(['cancelled'])
    ).order_by(Order.created_at.desc()).all()

    total_revenue = float(db.session.query(func.sum(Payment.amount)).join(Order).filter(
        Payment.status == 'paid', Order.created_at >= start, Order.created_at < end
    ).scalar() or 0)

    top_items = db.session.query(
        MenuItem.name, func.sum(OrderItem.quantity).label('qty'),
        func.sum(OrderItem.quantity * OrderItem.price).label('rev')
    ).join(OrderItem, MenuItem.id == OrderItem.menu_item_id)\
     .join(Order, Order.id == OrderItem.order_id)\
     .filter(Order.created_at >= start, Order.created_at < end, Order.status.notin_(['cancelled']))\
     .group_by(MenuItem.name).order_by(func.sum(OrderItem.quantity).desc()).limit(10).all()

    hotel_name = current_app.config.get('HOTEL_NAME', 'Hotel POS')
    now_str    = (datetime.utcnow() + timedelta(hours=5, minutes=30)).strftime('%d %b %Y %I:%M %p IST')
    start_ist  = (start + timedelta(hours=5, minutes=30)).strftime('%d %b %Y')
    end_ist    = (end   + timedelta(hours=5, minutes=30) - timedelta(seconds=1)).strftime('%d %b %Y')

    buf = _io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=15*mm, leftMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    story  = []

    # Header
    story.append(Paragraph(f'<b>{hotel_name}</b>', styles['Title']))
    story.append(Paragraph(f'Sales Report — {period_label} ({start_ist} to {end_ist})', styles['Heading2']))
    story.append(Paragraph(f'Generated: {now_str}', styles['Normal']))
    story.append(Spacer(1, 5*mm))
    story.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#1e3a5f')))
    story.append(Spacer(1, 4*mm))

    # Summary cards
    completed = sum(1 for o in orders if o.status == 'completed')
    avg_val   = round(total_revenue / len(orders), 2) if orders else 0
    summary_data = [
        ['Total Orders', 'Completed', 'Total Revenue', 'Avg Order Value'],
        [str(len(orders)), str(completed), f'Rs.{total_revenue:.2f}', f'Rs.{avg_val:.2f}']
    ]
    st = RLTable(summary_data, colWidths=[42*mm, 42*mm, 42*mm, 42*mm])
    st.setStyle(TableStyle([
        ('BACKGROUND',  (0,0), (-1,0), colors.HexColor('#1e3a5f')),
        ('TEXTCOLOR',   (0,0), (-1,0), colors.white),
        ('FONTNAME',    (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTNAME',    (0,1), (-1,1), 'Helvetica-Bold'),
        ('FONTSIZE',    (0,0), (-1,-1), 10),
        ('ALIGN',       (0,0), (-1,-1), 'CENTER'),
        ('BACKGROUND',  (0,1), (-1,1), colors.HexColor('#f0fdf4')),
        ('TEXTCOLOR',   (0,1), (-1,1), colors.HexColor('#16a34a')),
        ('FONTSIZE',    (0,1), (-1,1), 13),
        ('GRID',        (0,0), (-1,-1), 0.5, colors.HexColor('#e5e7eb')),
        ('PADDING',     (0,0), (-1,-1), 8),
    ]))
    story.append(st)
    story.append(Spacer(1, 6*mm))

    # Top selling items
    story.append(Paragraph('<b>Top Selling Items</b>', styles['Heading3']))
    story.append(Spacer(1, 2*mm))
    item_rows = [['#', 'Item Name', 'Qty Sold', 'Revenue']]
    for i, r in enumerate(top_items, 1):
        item_rows.append([str(i), r.name, str(int(r.qty)), f'Rs.{float(r.rev or 0):.2f}'])
    it = RLTable(item_rows, colWidths=[10*mm, 100*mm, 30*mm, 40*mm])
    it.setStyle(TableStyle([
        ('BACKGROUND',    (0,0), (-1,0), colors.HexColor('#1e3a5f')),
        ('TEXTCOLOR',     (0,0), (-1,0), colors.white),
        ('FONTNAME',      (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE',      (0,0), (-1,-1), 9),
        ('ROWBACKGROUNDS',(0,1), (-1,-1), [colors.white, colors.HexColor('#f9fafb')]),
        ('GRID',          (0,0), (-1,-1), 0.5, colors.HexColor('#e5e7eb')),
        ('ALIGN',         (2,0), (-1,-1), 'RIGHT'),
        ('PADDING',       (0,0), (-1,-1), 5),
    ]))
    story.append(it)
    story.append(Spacer(1, 6*mm))

    # Order list
    story.append(Paragraph('<b>Order Details</b>', styles['Heading3']))
    story.append(Spacer(1, 2*mm))
    order_rows = [['Order No', 'Table', 'Type', 'Status', 'Items', 'Total', 'Time']]
    for o in orders[:50]:
        order_rows.append([
            o.order_number,
            o.table.table_number if o.table else '-',
            o.order_type,
            o.status,
            str(len(o.items)),
            f'Rs.{float(o.total_amount):.2f}',
            to_ist(o.created_at) or '-'
        ])
    ot = RLTable(order_rows, colWidths=[28*mm, 15*mm, 18*mm, 22*mm, 12*mm, 22*mm, 43*mm])
    ot.setStyle(TableStyle([
        ('BACKGROUND',    (0,0), (-1,0), colors.HexColor('#1e3a5f')),
        ('TEXTCOLOR',     (0,0), (-1,0), colors.white),
        ('FONTNAME',      (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE',      (0,0), (-1,-1), 8),
        ('ROWBACKGROUNDS',(0,1), (-1,-1), [colors.white, colors.HexColor('#f9fafb')]),
        ('GRID',          (0,0), (-1,-1), 0.5, colors.HexColor('#e5e7eb')),
        ('ALIGN',         (4,0), (5,-1), 'RIGHT'),
        ('PADDING',       (0,0), (-1,-1), 4),
    ]))
    story.append(ot)

    doc.build(story)
    buf.seek(0)
    resp = make_response(buf.read())
    resp.headers['Content-Type'] = 'application/pdf'
    resp.headers['Content-Disposition'] = f'attachment; filename=report-{period_label}-{start_ist}.pdf'
    return resp

# ── Download CSV report ───────────────────────────────────────────────────────
@admin_bp.route('/reports/csv', methods=['GET'])
@admin_required
def download_report_csv():
    import csv, io as _io
    start, end = parse_date_range(request.args)
    period_label = request.args.get('period', 'today')

    orders = Order.query.filter(
        Order.created_at >= start, Order.created_at < end,
        Order.status.notin_(['cancelled'])
    ).order_by(Order.created_at.desc()).all()

    output = _io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Order Number', 'Table', 'Type', 'Status', 'Items', 'Subtotal', 'Tax', 'Discount', 'Total', 'Date & Time (IST)'])
    for o in orders:
        writer.writerow([
            o.order_number,
            o.table.table_number if o.table else '-',
            o.order_type,
            o.status,
            len(o.items),
            float(o.subtotal),
            float(o.tax),
            float(o.discount),
            float(o.total_amount),
            to_ist(o.created_at)
        ])

    resp = make_response(output.getvalue())
    resp.headers['Content-Type'] = 'text/csv'
    resp.headers['Content-Disposition'] = f'attachment; filename=orders-{period_label}.csv'
    return resp

# ── Categories list ───────────────────────────────────────────────────────────
@admin_bp.route('/categories', methods=['GET'])
@admin_required
def get_categories():
    return jsonify([{'id': c.id, 'name': c.name} for c in Category.query.all()])

# ── Users ─────────────────────────────────────────────────────────────────────
@admin_bp.route('/users', methods=['GET'])
@admin_required
def get_users():
    return jsonify([u.to_dict() for u in User.query.all()])

@admin_bp.route('/users', methods=['POST'])
@admin_required
def create_user():
    data = request.get_json()
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'error': 'Email already exists'}), 409
    hashed = bcrypt.generate_password_hash(data['password']).decode('utf-8')
    user = User(name=data['name'], email=data['email'], password_hash=hashed, role=data['role'])
    db.session.add(user)
    db.session.commit()
    return jsonify(user.to_dict()), 201

@admin_bp.route('/users/<int:user_id>', methods=['PUT'])
@admin_required
def update_user(user_id):
    user = User.query.get_or_404(user_id)
    data = request.get_json()
    for field in ['name', 'role', 'is_active']:
        if field in data:
            setattr(user, field, data[field])
    db.session.commit()
    return jsonify(user.to_dict())

@admin_bp.route('/analytics', methods=['GET'])
@admin_required
def analytics():
    top_items = db.session.query(
        MenuItem.name, func.sum(OrderItem.quantity).label('total_qty')
    ).join(OrderItem, MenuItem.id == OrderItem.menu_item_id)\
     .group_by(MenuItem.name).order_by(func.sum(OrderItem.quantity).desc()).limit(5).all()
    return jsonify({'top_items': [{'name': n, 'quantity': int(q)} for n, q in top_items]})
