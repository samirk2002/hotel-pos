import sys, os
sys.path.insert(0, '.')
from app import create_app, db
from app.models import Table
import qrcode, base64
from io import BytesIO

app = create_app()

FRONTEND_URL = os.getenv('FRONTEND_URL', 'http://10.104.253.185:3000')

def gen_qr(table_id):
    url = f"{FRONTEND_URL}/table/{table_id}"
    print(f"  Generating QR for: {url}")
    qr = qrcode.make(url)
    buf = BytesIO()
    qr.save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode()

with app.app_context():
    tables = Table.query.all()
    for t in tables:
        t.qr_code = gen_qr(t.id)
    db.session.commit()
    print(f"Regenerated QR codes for {len(tables)} tables using {FRONTEND_URL}")
