import sys
sys.path.insert(0, '.')
from app import create_app, db
from app.models import Category, MenuItem, Table
import qrcode, base64
from io import BytesIO

app = create_app()

def gen_qr(table_id):
    url = f"http://localhost:3000/order/table/{table_id}"
    qr = qrcode.make(url)
    buf = BytesIO()
    qr.save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode()

with app.app_context():
    # Categories
    cats = [
        Category(name='Starters', description='Appetizers and starters'),
        Category(name='Main Course', description='Main dishes'),
        Category(name='Beverages', description='Drinks and beverages'),
        Category(name='Desserts', description='Sweet dishes'),
    ]
    for c in cats:
        if not Category.query.filter_by(name=c.name).first():
            db.session.add(c)
    db.session.commit()

    starters = Category.query.filter_by(name='Starters').first()
    main = Category.query.filter_by(name='Main Course').first()
    bev = Category.query.filter_by(name='Beverages').first()
    desserts = Category.query.filter_by(name='Desserts').first()

    # Menu Items
    items = [
        MenuItem(name='Veg Spring Rolls', description='Crispy fried spring rolls with vegetables', price=120, category_id=starters.id, prep_time=10),
        MenuItem(name='Chicken Tikka', description='Grilled chicken marinated in spices', price=220, category_id=starters.id, prep_time=15),
        MenuItem(name='Paneer Tikka', description='Grilled cottage cheese with spices', price=180, category_id=starters.id, prep_time=12),
        MenuItem(name='Butter Chicken', description='Creamy tomato-based chicken curry', price=320, category_id=main.id, prep_time=20),
        MenuItem(name='Paneer Butter Masala', description='Cottage cheese in rich tomato gravy', price=280, category_id=main.id, prep_time=18),
        MenuItem(name='Dal Tadka', description='Yellow lentils tempered with spices', price=180, category_id=main.id, prep_time=15),
        MenuItem(name='Veg Biryani', description='Fragrant basmati rice with vegetables', price=250, category_id=main.id, prep_time=25),
        MenuItem(name='Chicken Biryani', description='Fragrant basmati rice with chicken', price=320, category_id=main.id, prep_time=25),
        MenuItem(name='Naan', description='Soft leavened flatbread', price=40, category_id=main.id, prep_time=8),
        MenuItem(name='Steamed Rice', description='Plain steamed basmati rice', price=80, category_id=main.id, prep_time=10),
        MenuItem(name='Mango Lassi', description='Sweet yogurt drink with mango', price=80, category_id=bev.id, prep_time=5),
        MenuItem(name='Masala Chai', description='Spiced Indian tea', price=40, category_id=bev.id, prep_time=5),
        MenuItem(name='Fresh Lime Soda', description='Refreshing lime soda', price=60, category_id=bev.id, prep_time=3),
        MenuItem(name='Cold Coffee', description='Chilled coffee with milk', price=100, category_id=bev.id, prep_time=5),
        MenuItem(name='Gulab Jamun', description='Soft milk dumplings in sugar syrup', price=80, category_id=desserts.id, prep_time=5),
        MenuItem(name='Ice Cream', description='Vanilla/Chocolate/Strawberry scoop', price=100, category_id=desserts.id, prep_time=3),
    ]
    for item in items:
        if not MenuItem.query.filter_by(name=item.name).first():
            db.session.add(item)
    db.session.commit()

    # Tables
    for i in range(1, 11):
        tnum = str(i)
        if not Table.query.filter_by(table_number=tnum).first():
            t = Table(table_number=tnum, capacity=4)
            db.session.add(t)
            db.session.flush()
            t.qr_code = gen_qr(t.id)
    db.session.commit()

    print("Seed complete!")
    print(f"   Categories: {Category.query.count()}")
    print(f"   Menu Items: {MenuItem.query.count()}")
    print(f"   Tables: {Table.query.count()}")
