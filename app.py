from flask import Flask, render_template, request, jsonify, redirect, url_for
from database import init_db, get_db
from datetime import datetime, date
import json

app = Flask(__name__)

@app.before_request
def setup():
    pass

# ─── PÁGINAS ────────────────────────────────────────────────────────────────

@app.route('/')
def dashboard():
    db = get_db()
    today = date.today().isoformat()
    
    # Totales del día
    ingresos = db.execute(
        "SELECT COALESCE(SUM(total), 0) as total FROM movimientos WHERE fecha=? AND tipo='ingreso'", (today,)
    ).fetchone()['total']
    
    egresos = db.execute(
        "SELECT COALESCE(SUM(total), 0) as total FROM movimientos WHERE fecha=? AND tipo='egreso'", (today,)
    ).fetchone()['total']

    ventas = db.execute(
        "SELECT COALESCE(SUM(total), 0) as total FROM movimientos WHERE fecha=? AND categoria='venta'", (today,)
    ).fetchone()['total']

    honorarios = db.execute(
        "SELECT COALESCE(SUM(total), 0) as total FROM movimientos WHERE fecha=? AND categoria='honorario'", (today,)
    ).fetchone()['total']

    ultimos = db.execute(
        "SELECT * FROM movimientos ORDER BY id DESC LIMIT 8"
    ).fetchall()

    productos_bajos = db.execute(
        "SELECT * FROM productos WHERE stock_actual <= stock_minimo ORDER BY stock_actual ASC LIMIT 5"
    ).fetchall()

    db.close()
    return render_template('dashboard.html',
        ingresos=ingresos, egresos=egresos,
        ventas=ventas, honorarios=honorarios,
        ultimos=ultimos, productos_bajos=productos_bajos,
        today=today)

@app.route('/caja')
def caja():
    db = get_db()
    fecha = request.args.get('fecha', date.today().isoformat())
    movimientos = db.execute(
        "SELECT * FROM movimientos WHERE fecha=? ORDER BY id DESC", (fecha,)
    ).fetchall()
    productos = db.execute("SELECT * FROM productos ORDER BY nombre").fetchall()
    db.close()
    return render_template('caja.html', movimientos=movimientos, fecha=fecha, productos=productos)

@app.route('/arqueo')
def arqueo():
    db = get_db()
    fecha = request.args.get('fecha', date.today().isoformat())
    
    movs = db.execute("SELECT * FROM movimientos WHERE fecha=?", (fecha,)).fetchall()
    
    ventas = sum(m['total'] for m in movs if m['categoria'] == 'venta')
    honorarios = sum(m['total'] for m in movs if m['categoria'] == 'honorario')
    sueldo = sum(m['total'] for m in movs if m['categoria'] == 'sueldo')
    egresos = sum(m['total'] for m in movs if m['tipo'] == 'egreso')
    
    por_metodo = {}
    for m in movs:
        if m['tipo'] == 'ingreso':
            met = m['metodo_pago'] or 'efectivo'
            por_metodo[met] = por_metodo.get(met, 0) + m['total']
    
    arqueo_guardado = db.execute(
        "SELECT * FROM arqueos WHERE fecha=?", (fecha,)
    ).fetchone()
    
    db.close()
    return render_template('arqueo.html',
        fecha=fecha, ventas=ventas, honorarios=honorarios,
        sueldo=sueldo, egresos=egresos, por_metodo=por_metodo,
        subtotal=ventas+honorarios+sueldo-egresos,
        arqueo=arqueo_guardado)

@app.route('/stock')
def stock():
    db = get_db()
    productos = db.execute(
        "SELECT p.*, c.nombre as cat_nombre FROM productos p LEFT JOIN categorias c ON p.categoria_id=c.id ORDER BY c.nombre, p.nombre"
    ).fetchall()
    categorias = db.execute("SELECT * FROM categorias ORDER BY nombre").fetchall()
    db.close()
    return render_template('stock.html', productos=productos, categorias=categorias)

@app.route('/mercaderia')
def mercaderia():
    db = get_db()
    proveedores = db.execute("SELECT * FROM proveedores ORDER BY nombre").fetchall()
    productos = db.execute("SELECT * FROM productos ORDER BY nombre").fetchall()
    ingresos = db.execute(
        "SELECT im.*, pr.nombre as proveedor_nombre FROM ingresos_mercaderia im LEFT JOIN proveedores pr ON im.proveedor_id=pr.id ORDER BY im.fecha DESC LIMIT 20"
    ).fetchall()
    db.close()
    return render_template('mercaderia.html', proveedores=proveedores, productos=productos, ingresos=ingresos)

@app.route('/proveedores')
def proveedores():
    db = get_db()
    provs = db.execute("SELECT * FROM proveedores ORDER BY nombre").fetchall()
    db.close()
    return render_template('proveedores.html', proveedores=provs)

# ─── API ─────────────────────────────────────────────────────────────────────

@app.route('/api/movimiento', methods=['POST'])
def agregar_movimiento():
    data = request.json
    db = get_db()
    
    fecha = data.get('fecha', date.today().isoformat())
    tipo = data['tipo']
    categoria = data.get('categoria', '')
    concepto = data['concepto']
    cantidad = data.get('cantidad', 1)
    precio_unitario = data.get('precio_unitario', 0)
    total = data['total']
    metodo_pago = data.get('metodo_pago', 'efectivo')
    producto_id = data.get('producto_id')
    
    db.execute("""
        INSERT INTO movimientos (fecha, tipo, categoria, concepto, cantidad, precio_unitario, total, metodo_pago, producto_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (fecha, tipo, categoria, concepto, cantidad, precio_unitario, total, metodo_pago, producto_id))
    
    # Descontar stock si es venta de producto
    if categoria == 'venta' and producto_id:
        db.execute("UPDATE productos SET stock_actual = stock_actual - ? WHERE id=?", (cantidad, producto_id))
    
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/movimiento/<int:mid>', methods=['DELETE'])
def eliminar_movimiento(mid):
    db = get_db()
    mov = db.execute("SELECT * FROM movimientos WHERE id=?", (mid,)).fetchone()
    if mov and mov['categoria'] == 'venta' and mov['producto_id']:
        db.execute("UPDATE productos SET stock_actual = stock_actual + ? WHERE id=?", (mov['cantidad'], mov['producto_id']))
    db.execute("DELETE FROM movimientos WHERE id=?", (mid,))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/arqueo', methods=['POST'])
def guardar_arqueo():
    data = request.json
    db = get_db()
    fecha = data['fecha']
    efectivo_real = data['efectivo_real']
    subtotal = data['subtotal']
    diferencia = efectivo_real - subtotal
    
    db.execute("DELETE FROM arqueos WHERE fecha=?", (fecha,))
    db.execute("""
        INSERT INTO arqueos (fecha, efectivo_real, subtotal, diferencia, observaciones)
        VALUES (?, ?, ?, ?, ?)
    """, (fecha, efectivo_real, subtotal, diferencia, data.get('observaciones', '')))
    db.commit()
    db.close()
    return jsonify({'ok': True, 'diferencia': diferencia})

@app.route('/api/producto', methods=['POST'])
def agregar_producto():
    data = request.json
    db = get_db()
    db.execute("""
        INSERT INTO productos (nombre, categoria_id, precio_venta, stock_actual, stock_minimo, unidad)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (data['nombre'], data['categoria_id'], data['precio_venta'],
          data['stock_actual'], data.get('stock_minimo', 5), data.get('unidad', 'unidad')))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/producto/<int:pid>', methods=['PUT'])
def editar_producto(pid):
    data = request.json
    db = get_db()
    db.execute("""
        UPDATE productos SET nombre=?, categoria_id=?, precio_venta=?, stock_minimo=?, unidad=?
        WHERE id=?
    """, (data['nombre'], data['categoria_id'], data['precio_venta'],
          data.get('stock_minimo', 5), data.get('unidad', 'unidad'), pid))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/ingreso_mercaderia', methods=['POST'])
def ingreso_mercaderia():
    data = request.json
    db = get_db()
    
    cursor = db.execute("""
        INSERT INTO ingresos_mercaderia (fecha, proveedor_id, observaciones)
        VALUES (?, ?, ?)
    """, (data.get('fecha', date.today().isoformat()), data['proveedor_id'], data.get('observaciones', '')))
    ingreso_id = cursor.lastrowid
    
    for item in data['items']:
        db.execute("""
            INSERT INTO detalle_ingreso (ingreso_id, producto_id, cantidad, precio_costo)
            VALUES (?, ?, ?, ?)
        """, (ingreso_id, item['producto_id'], item['cantidad'], item.get('precio_costo', 0)))
        db.execute("UPDATE productos SET stock_actual = stock_actual + ? WHERE id=?",
                   (item['cantidad'], item['producto_id']))
    
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/proveedor', methods=['POST'])
def agregar_proveedor():
    data = request.json
    db = get_db()
    db.execute("""
        INSERT INTO proveedores (nombre, rubro, telefono, email, notas)
        VALUES (?, ?, ?, ?, ?)
    """, (data['nombre'], data.get('rubro', ''), data.get('telefono', ''),
          data.get('email', ''), data.get('notas', '')))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/proveedor/<int:pid>', methods=['PUT'])
def editar_proveedor(pid):
    data = request.json
    db = get_db()
    db.execute("""
        UPDATE proveedores SET nombre=?, rubro=?, telefono=?, email=?, notas=? WHERE id=?
    """, (data['nombre'], data.get('rubro', ''), data.get('telefono', ''),
          data.get('email', ''), data.get('notas', ''), pid))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/producto/<int:pid>/precio')
def get_precio(pid):
    db = get_db()
    p = db.execute("SELECT * FROM productos WHERE id=?", (pid,)).fetchone()
    db.close()
    if p:
        return jsonify({'precio': p['precio_venta'], 'unidad': p['unidad'], 'stock': p['stock_actual']})
    return jsonify({'error': 'no encontrado'}), 404

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
