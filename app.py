from flask import Flask, request, jsonify, session, send_from_directory
from flask_cors import CORS
import sqlite3
import os
import xml.etree.ElementTree as ET
from datetime import datetime
from functools import wraps
import jwt
from datetime import timedelta

app = Flask(__name__, static_folder='.', static_url_path='')
app.config['SECRET_KEY'] = 'sistema-livros-jwt-secret-2026-secure'
CORS(app)

DB_PATH = os.path.join(os.path.dirname(__file__), 'livros.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        role TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS books (
        isbn TEXT PRIMARY KEY,
        title TEXT,
        author TEXT,
        price REAL,
        stock INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        seller TEXT,
        total REAL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS sale_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_id INTEGER,
        isbn TEXT,
        title TEXT,
        price REAL,
        qty INTEGER
    )''')
    c.execute("SELECT COUNT(*) FROM users")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", ('admin', 'admin', 'admin'))
        c.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", ('vendedor', '123', 'seller'))
    c.execute("SELECT COUNT(*) FROM books")
    if c.fetchone()[0] == 0:
        books = [
            ('9788535902778', 'O Pequeno Príncipe', 'Antoine de Saint-Exupéry', 29.90, 15),
            ('9788535914849', 'Dom Casmurro', 'Machado de Assis', 34.90, 8),
            ('9788571648465', 'Harry Potter e a Pedra Filosofal', 'J.K. Rowling', 49.90, 22)
        ]
        c.executemany("INSERT INTO books (isbn, title, author, price, stock) VALUES (?, ?, ?, ?, ?)", books)
    conn.commit()
    conn.close()

init_db()

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        if 'Authorization' in request.headers:
            auth = request.headers['Authorization']
            if auth.startswith('Bearer '):
                token = auth.split(' ')[1]
        if not token:
            return jsonify({'error': 'Token ausente'}), 401
        try:
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            request.current_user = data['user']
            request.current_role = data['role']
        except jwt.ExpiredSignatureError:
            return jsonify({'error': 'Token expirado'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'error': 'Token inválido'}), 401
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session or getattr(request, 'current_role', None) != 'admin':
            return jsonify({'error': 'Acesso restrito'}), 403
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '')
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password)).fetchone()
    conn.close()
    if user:
        request.current_user = user['username']
        session['role'] = user['role']
        return jsonify({'success': True, 'user': user['username'], 'role': user['role']})
    return jsonify({'error': 'Usuário ou senha inválidos'}), 401

@app.route('/api/logout', methods=['POST'])
def logout():
    return jsonify({'success': True})

@app.route('/api/books', methods=['GET'])
@login_required
def get_books():
    conn = get_db()
    books = [dict(row) for row in conn.execute("SELECT * FROM books ORDER BY title").fetchall()]
    conn.close()
    return jsonify(books)

@app.route('/api/books', methods=['POST'])
@login_required
def add_book():
    data = request.json
    isbn = data.get('isbn', '').strip()
    title = data.get('title', '').strip()
    author = data.get('author', '').strip()
    price = float(data.get('price', 0))
    stock = int(data.get('stock', 0))
    if not isbn or not title:
        return jsonify({'error': 'ISBN e título obrigatórios'}), 400
    conn = get_db()
    try:
        conn.execute("INSERT INTO books (isbn, title, author, price, stock) VALUES (?, ?, ?, ?, ?)",
                     (isbn, title, author, price, stock))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'ISBN já cadastrado'}), 400

@app.route('/api/books/<isbn>', methods=['PUT'])
@login_required
def update_book(isbn):
    data = request.json
    conn = get_db()
    book = conn.execute("SELECT * FROM books WHERE isbn=?", (isbn,)).fetchone()
    if not book:
        conn.close()
        return jsonify({'error': 'Livro não encontrado'}), 404
    if data.get('stock') is not None:
        conn.execute("UPDATE books SET stock=? WHERE isbn=?", (int(data['stock']), isbn))
    if data.get('price') is not None:
        conn.execute("UPDATE books SET price=? WHERE isbn=?", (float(data['price']), isbn))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/sales', methods=['GET'])
@login_required
def get_sales():
    start = request.args.get('start')
    end = request.args.get('end')
    conn = get_db()
    query = "SELECT * FROM sales WHERE 1=1"
    params = []
    if getattr(request, 'current_role', None) != 'admin':
        query += " AND seller=?"
        params.append(request.current_user)
    if start:
        query += " AND date >= ?"
        params.append(start)
    if end:
        query += " AND date <= ?"
        params.append(end + 'T23:59:59')
    query += " ORDER BY date DESC"
    sales = conn.execute(query, params).fetchall()
    result = []
    for s in sales:
        items = [dict(row) for row in conn.execute("SELECT * FROM sale_items WHERE sale_id=?", (s['id'],)).fetchall()]
        result.append({'id': s['id'], 'date': s['date'], 'seller': s['seller'], 'total': s['total'], 'items': items})
    conn.close()
    return jsonify(result)

@app.route('/api/sales', methods=['POST'])
@login_required
def create_sale():
    data = request.json
    items = data.get('items', [])
    if not items:
        return jsonify({'error': 'Carrinho vazio'}), 400
    conn = get_db()
    total = 0
    for item in items:
        book = conn.execute("SELECT * FROM books WHERE isbn=?", (item['isbn'],)).fetchone()
        if not book or book['stock'] < item['qty']:
            conn.close()
            return jsonify({'error': f'Estoque insuficiente para {item.get("title", item["isbn"])}'}), 400
        total += item['price'] * item['qty']
    cursor = conn.cursor()
    cursor.execute("INSERT INTO sales (date, seller, total) VALUES (?, ?, ?)",
                   (datetime.now().isoformat(), request.current_user, total))
    sale_id = cursor.lastrowid
    for item in items:
        cursor.execute("UPDATE books SET stock = stock - ? WHERE isbn=?", (item['qty'], item['isbn']))
        cursor.execute("INSERT INTO sale_items (sale_id, isbn, title, price, qty) VALUES (?, ?, ?, ?, ?)",
                       (sale_id, item['isbn'], item['title'], item['price'], item['qty']))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'sale_id': sale_id, 'total': total})

@app.route('/api/low-stock', methods=['GET'])
@login_required
def low_stock():
    conn = get_db()
    books = [dict(row) for row in conn.execute("SELECT * FROM books WHERE stock < 5 ORDER BY stock ASC").fetchall()]
    conn.close()
    return jsonify(books)

@app.route('/api/users', methods=['GET'])
@admin_required
def get_users():
    conn = get_db()
    users = [dict(row) for row in conn.execute("SELECT id, username, role FROM users").fetchall()]
    conn.close()
    return jsonify(users)

@app.route('/api/users', methods=['POST'])
@admin_required
def add_user():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '')
    role = data.get('role', 'seller')
    if not username or not password:
        return jsonify({'error': 'Usuário e senha obrigatórios'}), 400
    conn = get_db()
    try:
        conn.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", (username, password, role))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'Usuário já existe'}), 400

@app.route('/api/xml-entry', methods=['POST'])
@login_required
def xml_entry():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo'}), 400
    file = request.files['file']
    try:
        tree = ET.parse(file)
        root = tree.getroot()
        ns = {'nfe': 'http://www.portalfiscal.inf.br/nfe'}
        dets = root.findall('.//nfe:det', ns) or root.findall('.//det')
        added = updated = 0
        conn = get_db()
        for det in dets:
            prod = det.find('nfe:prod', ns) or det.find('prod')
            if prod is None: continue
            cEAN = prod.findtext('nfe:cEAN', default='', namespaces=ns) or prod.findtext('cEAN', default='') or ''
            cProd = prod.findtext('nfe:cProd', default='', namespaces=ns) or prod.findtext('cProd', default='') or ''
            xProd = prod.findtext('nfe:xProd', default='', namespaces=ns) or prod.findtext('xProd', default='') or ''
            qCom = float(prod.findtext('nfe:qCom', default='0', namespaces=ns) or prod.findtext('qCom', default='0') or 0)
            vUnCom = float(prod.findtext('nfe:vUnCom', default='0', namespaces=ns) or prod.findtext('vUnCom', default='0') or 0)
            code = cEAN if cEAN and cEAN != 'SEM GTIN' else cProd
            if not code or not xProd or qCom <= 0: continue
            qty = int(round(qCom))
            book = conn.execute("SELECT * FROM books WHERE isbn=?", (code,)).fetchone()
            if book:
                conn.execute("UPDATE books SET stock = stock + ?, price = ? WHERE isbn=?",
                             (qty, vUnCom if vUnCom > 0 else book['price'], code))
                updated += 1
            else:
                conn.execute("INSERT INTO books (isbn, title, author, price, stock) VALUES (?, ?, ?, ?, ?)",
                             (code, xProd, '', vUnCom, qty))
                added += 1
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'added': added, 'updated': updated})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

if __name__ == '__main__':
    print("\n" + "="*50)
    print("  SISTEMA DE LIVROS RODANDO")
    print("  Acesse: http://localhost:5000")
    print("  Login: admin / admin")
    print("="*50 + "\n")
    app.run(host='0.0.0.0', port=5000, debug=False)
