import sys
sys.path.insert(0, '.')
from app import create_app, db
from app.models import Category

app = create_app()

NEW_CATEGORIES = [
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
    # Get existing category names
    existing = {c.name.lower(): c for c in Category.query.all()}
    added = 0
    for name in NEW_CATEGORIES:
        if name.lower() not in existing:
            db.session.add(Category(name=name))
            added += 1
            print(f"  Added: {name}")
        else:
            print(f"  Exists: {name}")
    db.session.commit()
    print(f"\nDone. Added {added} new categories.")
    print(f"Total categories: {Category.query.count()}")
    for c in Category.query.order_by(Category.id).all():
        print(f"  [{c.id}] {c.name}")
