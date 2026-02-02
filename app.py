import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import os

# ==========================================
# CONFIGURAÇÃO INICIAL DO SISTEMA ÁGUIA
# ==========================================

app = Flask(__name__)
app.secret_key = 'chave_secreta_aguia'

# Lista global de salas
SALAS_DISPONIVEIS = [
    'Sala 01', 'Sala 02', 'Sala 03', 
    'Lab-Informática 01', 'Lab-Informática 02', 
    'Sala 04', 'Sala 05', 'Sala 06'
]

# ==========================================
# GERENCIAMENTO DO BANCO DE DADOS
# ==========================================

def get_db_connection():
    conn = sqlite3.connect('banco_dados.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """ Inicializa as tabelas e garante a coluna 'role' para permissões. """
    conn = get_db_connection()
    # Tabela de Usuários com coluna 'role' (admin ou user)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            senha TEXT NOT NULL,
            role TEXT DEFAULT 'user'
        )
    ''')
    
    # Tabela de Agendamentos
    conn.execute('''
        CREATE TABLE IF NOT EXISTS agendamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            professor TEXT NOT NULL,
            sala TEXT NOT NULL,
            data TEXT NOT NULL,
            turno TEXT NOT NULL,
            FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
        )
    ''')
    
    # Verifica se a coluna 'role' existe (caso o banco já exista de versões anteriores)
    cursor = conn.execute('PRAGMA table_info(usuarios)')
    colunas = [col[1] for col in cursor.fetchall()]
    if 'role' not in colunas:
        conn.execute('ALTER TABLE usuarios ADD COLUMN role TEXT DEFAULT "user"')
    
    # Criar um administrador padrão se não existir
    admin_exists = conn.execute('SELECT * FROM usuarios WHERE email = ?', ('admin@aguia.com',)).fetchone()
    if not admin_exists:
        conn.execute('INSERT INTO usuarios (nome, email, senha, role) VALUES (?, ?, ?, ?)',
                     ('Administrador Águia', 'admin@aguia.com', 'admin123', 'admin'))
    
    conn.commit()
    conn.close()

init_db()

# ==========================================
# ROTAS DE AUTENTICAÇÃO
# ==========================================

@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return redirect(url_for('home'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        senha = request.form.get('senha')
        
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM usuarios WHERE email = ? AND senha = ?', (email, senha)).fetchone()
        conn.close()
        
        if user:
            session['user_id'] = user['id']
            session['user_nome'] = user['nome']
            session['user_role'] = user['role'] # Salva se é admin ou user
            return redirect(url_for('home'))
        else:
            flash("Login falhou. Verifique suas credenciais.")
            return redirect(url_for('login'))
            
    return render_template('bombalisonlogin.html')

@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro():
    if request.method == 'POST':
        nome = request.form.get('nome')
        email = request.form.get('email')
        senha = request.form.get('senha')
        
        conn = get_db_connection()
        try:
            conn.execute('INSERT INTO usuarios (nome, email, senha, role) VALUES (?, ?, ?, ?)', 
                         (nome, email, senha, 'user'))
            conn.commit()
            return redirect(url_for('login'))
        except:
            flash("Erro ao cadastrar. O email pode já estar em uso.")
            return redirect(url_for('cadastro'))
        finally:
            conn.close()
    return render_template('bombalisoncadastro.html')

# ==========================================
# ROTAS DO SISTEMA
# ==========================================

@app.route('/home')
def home():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('trabalhison.html', nome=session['user_nome'], role=session.get('user_role'))

@app.route('/api/salas-disponiveis', methods=['POST'])
def api_salas_disponiveis():
    data = request.form.get('data')
    turno = request.form.get('turno')
    if not data or not turno:
        return jsonify({'erro': 'Dados incompletos'}), 400
    
    conn = get_db_connection()
    reservas = conn.execute('SELECT sala, professor FROM agendamentos WHERE data = ? AND turno = ?', (data, turno)).fetchall()
    conn.close()
    
    ocupadas_dict = {r['sala']: r['professor'] for r in reservas}
    resultado = []
    for sala in SALAS_DISPONIVEIS:
        status = 'ocupada' if sala in ocupadas_dict else 'livre'
        resultado.append({'nome': sala, 'status': status, 'professor': ocupadas_dict.get(sala)})
            
    return jsonify({'salas': resultado})

@app.route('/reservar', methods=['POST'])
def reservar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    professor = request.form.get('professor')
    sala = request.form.get('sala')
    data = request.form.get('data')
    turno = request.form.get('turno')
    usuario_id = request.form.get('usuario_id', session['user_id']) # Admin pode escolher o usuário

    conn = get_db_connection()
    # Verifica se a sala está livre
    existente = conn.execute('SELECT * FROM agendamentos WHERE sala = ? AND data = ? AND turno = ?', (sala, data, turno)).fetchone()
    if existente:
        conn.close()
        flash("Esta sala já está ocupada!")
        return redirect(url_for('home'))
    
    conn.execute('INSERT INTO agendamentos (usuario_id, professor, sala, data, turno) VALUES (?, ?, ?, ?, ?)',
                 (usuario_id, professor, sala, data, turno))
    conn.commit()
    conn.close()
    return redirect(url_for('meus_agendamentos'))

@app.route('/meus-agendamentos')
def meus_agendamentos():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    if session.get('user_role') == 'admin':
        # Admin vê TUDO
        reservas = conn.execute('SELECT * FROM agendamentos').fetchall()
    else:
        # Usuário comum vê apenas as dele
        reservas = conn.execute('SELECT * FROM agendamentos WHERE usuario_id = ?', (session['user_id'],)).fetchall()
    conn.close()
    return render_template('bombalisonreservas.html', reservas=reservas, role=session.get('user_role'))

# ==========================================
# FUNÇÕES EXCLUSIVAS DE ADMIN
# ==========================================

@app.route('/admin/painel')
def admin_painel():
    """ Painel central do Administrador. """
    if session.get('user_role') != 'admin':
        flash("Acesso negado!")
        return redirect(url_for('home'))
    
    conn = get_db_connection()
    usuarios = conn.execute('SELECT id, nome, email FROM usuarios WHERE role = "user"').fetchall()
    reservas = conn.execute('SELECT * FROM agendamentos').fetchall()
    conn.close()
    
    return render_template('admin_painel.html', usuarios=usuarios, reservas=reservas, salas=SALAS_DISPONIVEIS, nome=session['user_nome'])

@app.route('/admin/cancelar/<int:id>')
def admin_cancelar(id):
    """ Admin pode cancelar qualquer reserva. """
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))
    
    conn = get_db_connection()
    conn.execute('DELETE FROM agendamentos WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    flash("Reserva cancelada com sucesso!")
    return redirect(url_for('admin_painel'))

@app.route('/admin/editar-reserva', methods=['POST'])
def admin_editar_reserva():
    """ Admin pode mudar a sala ou data de uma reserva. """
    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))
    
    reserva_id = request.form.get('reserva_id')
    nova_sala = request.form.get('sala')
    nova_data = request.form.get('data')
    novo_turno = request.form.get('turno')
    
    conn = get_db_connection()
    conn.execute('UPDATE agendamentos SET sala = ?, data = ?, turno = ? WHERE id = ?',
                 (nova_sala, nova_data, novo_turno, reserva_id))
    conn.commit()
    conn.close()
    flash("Reserva atualizada!")
    return redirect(url_for('admin_painel'))

@app.route('/modulo-ia')
def modulo_ia():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = get_db_connection()
    turnos_data = conn.execute('SELECT turno, COUNT(*) as total FROM agendamentos GROUP BY turno ORDER BY total DESC').fetchall()
    salas_data = conn.execute('SELECT sala, COUNT(*) as total FROM agendamentos GROUP BY sala ORDER BY total DESC').fetchall()
    professores_data = conn.execute('SELECT professor, COUNT(*) as total FROM agendamentos GROUP BY professor ORDER BY total DESC').fetchall()
    conn.close()
    
    insights = []
    if turnos_data:
        insights.append(f"O turno de pico é o da <strong>{turnos_data[0]['turno']}</strong>.")
    if salas_data:
        insights.append(f"A sala <strong>{salas_data[0]['sala']}</strong> é a mais requisitada.")

    return render_template('modulo_ia.html', turnos=turnos_data, salas=salas_data, professores=professores_data, insights=insights, nome=session['user_nome'])

@app.route('/cancelar/<int:id>')
def cancelar(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = get_db_connection()
    # Usuário só cancela a própria, Admin cancela qualquer uma
    if session.get('user_role') == 'admin':
        conn.execute('DELETE FROM agendamentos WHERE id = ?', (id,))
    else:
        conn.execute('DELETE FROM agendamentos WHERE id = ? AND usuario_id = ?', (id, session['user_id']))
    conn.commit()
    conn.close()
    return redirect(url_for('meus_agendamentos'))

@app.route('/sair')
def sair():
    session.clear()
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True, port=12345)
