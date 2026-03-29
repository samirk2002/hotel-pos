import sys
sys.path.insert(0, '.')
from app import create_app, db
from app.models import Category, MenuItem

app = create_app()

FINAL_CATEGORIES = [
    'Starter',
    'Tandoor',
    'Paneer Special',
    'Fry',
    'Main Course',
    'Mushroom',
    'Daal',
    'Handi Special',
    'Rice',
    'Beverages',
    'Desserts',
]

with app.app_context():
    # Old categories to remove (duplicates/renamed)
    old_names = ['Starters']  # old name replaced by 'Starter'

    for old_name in old_names:
        old_cat = Category.query.filter_by(name=old_name).first()
        if old_cat:
            # Move any menu items from old category to new one
            new_cat = Category.query.filter_by(name='Starter').first()
            if new_cat:
                moved = MenuItem.query.filter_by(category_id=old_cat.id).all()
                for item in moved:
                    item.category_id = new_cat.id
                    print(f"  Moved '{item.name}' from '{old_name}' to 'Starter'")
            db.session.delete(old_cat)
            print(f"  Deleted old category: {old_name}")

    db.session.commit()

    print("\nFinal categories:")
    for c in Category.query.order_by(Category.id).all():
        count = MenuItem.query.filter_by(category_id=c.id).count()
        print(f"  [{c.id}] {c.name} ({count} items)")
