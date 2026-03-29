import sys
sys.path.insert(0, '.')
from app import create_app, db
from app.models import Category, MenuItem

app = create_app()

with app.app_context():
    starter_cat = Category.query.filter_by(name='Starter').first()
    main_cat    = Category.query.filter_by(name='Main Course').first()
    bev_cat     = Category.query.filter_by(name='Beverages').first()
    dessert_cat = Category.query.filter_by(name='Desserts').first()

    # Items that should be in Starter
    starter_items = ['Veg Spring Rolls', 'Chicken Tikka', 'Paneer Tikka']
    for name in starter_items:
        item = MenuItem.query.filter_by(name=name).first()
        if item and starter_cat:
            item.category_id = starter_cat.id
            print(f"  Moved '{name}' -> Starter")

    db.session.commit()

    print("\nFinal state:")
    for c in Category.query.order_by(Category.id).all():
        count = MenuItem.query.filter_by(category_id=c.id).count()
        items = [i.name for i in MenuItem.query.filter_by(category_id=c.id).all()]
        print(f"  [{c.id}] {c.name} ({count} items): {', '.join(items) if items else '-'}")
