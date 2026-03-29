import sys
sys.path.insert(0, '.')
from app import create_app, db
from app.models import Table, Order

app = create_app()
with app.app_context():
    tables = Table.query.all()
    fixed = 0
    for table in tables:
        active = Order.query.filter_by(table_id=table.id).filter(
            Order.status.in_(['pending', 'preparing', 'ready', 'served'])
        ).first()
        if not active and table.status == 'occupied':
            table.status = 'available'
            table.current_session_id = None
            fixed += 1
    db.session.commit()
    print(f"Fixed {fixed} stuck tables")
    for t in Table.query.all():
        print(f"  Table {t.table_number}: {t.status} | session: {t.current_session_id}")
