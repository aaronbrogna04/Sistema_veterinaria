import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'veterinaria.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS categorias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS proveedores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            rubro TEXT,
            telefono TEXT,
            email TEXT,
            notas TEXT
        );

        CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            categoria_id INTEGER REFERENCES categorias(id),
            precio_venta REAL DEFAULT 0,
            stock_actual REAL DEFAULT 0,
            stock_minimo REAL DEFAULT 5,
            unidad TEXT DEFAULT 'unidad'
        );

        CREATE TABLE IF NOT EXISTS movimientos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            tipo TEXT NOT NULL,
            categoria TEXT,
            concepto TEXT NOT NULL,
            cantidad REAL DEFAULT 1,
            precio_unitario REAL DEFAULT 0,
            total REAL NOT NULL,
            metodo_pago TEXT DEFAULT 'efectivo',
            producto_id INTEGER REFERENCES productos(id)
        );

        CREATE TABLE IF NOT EXISTS arqueos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT UNIQUE NOT NULL,
            efectivo_real REAL,
            subtotal REAL,
            diferencia REAL,
            observaciones TEXT
        );

        CREATE TABLE IF NOT EXISTS ingresos_mercaderia (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            proveedor_id INTEGER REFERENCES proveedores(id),
            observaciones TEXT
        );

        CREATE TABLE IF NOT EXISTS detalle_ingreso (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ingreso_id INTEGER REFERENCES ingresos_mercaderia(id),
            producto_id INTEGER REFERENCES productos(id),
            cantidad REAL,
            precio_costo REAL
        );
    """)

    # Categorías por defecto
    categorias_default = ['Medicamento', 'Alimento / Piedritas', 'Accesorios', 'Ropa']
    for cat in categorias_default:
        db.execute("INSERT OR IGNORE INTO categorias (nombre) VALUES (?)", (cat,))

    db.commit()
    db.close()
    print("✅ Base de datos lista.")
