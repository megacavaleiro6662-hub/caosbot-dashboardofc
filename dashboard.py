import os
import json
from flask import Flask, render_template, redirect, url_for, session, request
import requests
from functools import wraps

app = Flask(__name__)
app.secret_key = os.urandom(24)  # Chave secreta para sessões

# ========================================
# CONFIGURAÇÕES DO DISCORD OAUTH2
# ========================================

CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "1417623469184516096")
CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "1yVL1ezvnlCabgljygymvzq6Hl7OfC6b")
REDIRECT_URI = os.getenv("REDIRECT_URI", "http://localhost:5000/callback")
DISCORD_API_URL = "https://discord.com/api/v10"
OAUTH2_URL = f"{DISCORD_API_URL}/oauth2/authorize"
TOKEN_URL = f"{DISCORD_API_URL}/oauth2/token"

# ========================================
# FUNÇÕES AUXILIARES
# ========================================

def login_required(f):
    """Decorator para verificar se o usuário está logado"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def get_user_guilds(access_token):
    """Busca os servidores do usuário"""
    headers = {"Authorization": f"Bearer {access_token}"}
    response = requests.get(f"{DISCORD_API_URL}/users/@me/guilds", headers=headers)
    if response.status_code == 200:
        return response.json()
    return []

def get_bot_guilds():
    """Busca os servidores onde o bot está"""
    # Aqui você pode implementar uma forma de buscar os servidores do bot
    # Por enquanto, vamos retornar uma lista vazia
    # Você pode salvar os IDs dos servidores em um arquivo JSON
    try:
        with open('bot_guilds.json', 'r') as f:
            return json.load(f)
    except:
        return []

def save_ticket_config(guild_id, config):
    """Salva configuração de ticket"""
    try:
        with open('ticket_config.json', 'r') as f:
            data = json.load(f)
    except:
        data = {}
    
    data[str(guild_id)] = config
    
    with open('ticket_config.json', 'w') as f:
        json.dump(data, f, indent=4)

def load_ticket_config(guild_id):
    """Carrega configuração de ticket"""
    try:
        with open('ticket_config.json', 'r') as f:
            data = json.load(f)
            return data.get(str(guild_id), {})
    except:
        return {}

# ========================================
# ROTAS
# ========================================

@app.route('/')
def index():
    """Página inicial"""
    return render_template('index.html', logged_in='user' in session)

@app.route('/login')
def login():
    """Redireciona para o OAuth2 do Discord"""
    oauth_url = f"{OAUTH2_URL}?client_id={CLIENT_ID}&redirect_uri={REDIRECT_URI}&response_type=code&scope=identify%20guilds"
    return redirect(oauth_url)

@app.route('/callback')
def callback():
    """Callback do OAuth2"""
    code = request.args.get('code')
    
    if not code:
        return "Erro: Código não fornecido", 400
    
    # Trocar código por token
    data = {
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': REDIRECT_URI
    }
    
    headers = {'Content-Type': 'application/x-www-form-urlencoded'}
    response = requests.post(TOKEN_URL, data=data, headers=headers)
    
    if response.status_code != 200:
        return f"Erro ao obter token: {response.text}", 400
    
    token_data = response.json()
    access_token = token_data['access_token']
    
    # Buscar informações do usuário
    headers = {"Authorization": f"Bearer {access_token}"}
    user_response = requests.get(f"{DISCORD_API_URL}/users/@me", headers=headers)
    
    if user_response.status_code != 200:
        return "Erro ao buscar informações do usuário", 400
    
    user_data = user_response.json()
    
    # Salvar na sessão
    session['user'] = user_data
    session['access_token'] = access_token
    
    return redirect(url_for('dashboard'))

@app.route('/dashboard')
@login_required
def dashboard():
    """Dashboard principal - lista de servidores"""
    access_token = session.get('access_token')
    user_guilds = get_user_guilds(access_token)
    bot_guilds = get_bot_guilds()
    
    # Filtrar apenas servidores onde o usuário tem permissão de administrador
    # e onde o bot está presente
    admin_guilds = []
    for guild in user_guilds:
        # Verificar se tem permissão de administrador (bit 0x8)
        if int(guild.get('permissions', 0)) & 0x8:
            # Verificar se o bot está no servidor
            if str(guild['id']) in [str(g) for g in bot_guilds]:
                admin_guilds.append(guild)
    
    return render_template('dashboard.html', 
                         user=session['user'], 
                         guilds=admin_guilds)

@app.route('/server/<guild_id>')
@login_required
def server_config(guild_id):
    """Configuração de um servidor específico"""
    config = load_ticket_config(guild_id)
    return render_template('server.html', 
                         user=session['user'], 
                         guild_id=guild_id,
                         config=config)

@app.route('/server/<guild_id>/save', methods=['POST'])
@login_required
def save_config(guild_id):
    """Salva configuração do servidor"""
    config = {
        'ticket_category_id': request.form.get('ticket_category_id'),
        'ticket_channel_id': request.form.get('ticket_channel_id'),
        'staff_role_ids': request.form.get('staff_role_ids', '').split(','),
        'ticket_message': request.form.get('ticket_message'),
        'enabled': request.form.get('enabled') == 'on'
    }
    
    save_ticket_config(guild_id, config)
    
    return redirect(url_for('server_config', guild_id=guild_id))

@app.route('/logout')
def logout():
    """Logout"""
    session.clear()
    return redirect(url_for('index'))

# ========================================
# INICIAR SERVIDOR
# ========================================

if __name__ == '__main__':
    # Criar arquivos JSON se não existirem
    if not os.path.exists('ticket_config.json'):
        with open('ticket_config.json', 'w') as f:
            json.dump({}, f)
    
    if not os.path.exists('bot_guilds.json'):
        with open('bot_guilds.json', 'w') as f:
            json.dump([], f)
    
    # Pegar porta do ambiente (Render usa variável PORT)
    port = int(os.getenv('PORT', 5000))
    
    print(f"🚀 Dashboard iniciado na porta {port}")
    print("📋 Faça login com sua conta do Discord!")
    app.run(debug=False, host='0.0.0.0', port=port)
