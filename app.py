import os
import sqlite3
import secrets
from functools import wraps
from flask import Flask, request, jsonify, g, render_template_string
from werkzeug.security import generate_password_hash, check_password_hash

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "nexus.db")
app = Flask(__name__)

PAGE = r"""<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#101116"><title>NEXUS</title>
<style>
:root{color-scheme:dark;--bg:#101116;--line:#292d3a;--muted:#9298aa;--a:#8b6cff;--b:#5e8bff}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 20% 0%,#25203e 0,transparent 38%),var(--bg);color:#f4f5fb;font-family:system-ui,Arial,sans-serif;min-height:100vh}
button,input{font:inherit}.app{max-width:1100px;min-height:100vh;margin:auto;padding:16px;display:flex;flex-direction:column}
header{height:60px;display:flex;align-items:center;gap:12px;border-bottom:1px solid var(--line);padding-bottom:12px}
.logo{width:40px;height:40px;border-radius:13px;background:linear-gradient(135deg,var(--a),var(--b));display:grid;place-items:center;font-size:23px;font-weight:900}.brand{font-weight:900;letter-spacing:2px}.small{font-size:11px;color:var(--muted)}
#logout{margin-left:auto;background:#202330;color:white;border:1px solid var(--line);border-radius:10px;padding:8px 12px}
.auth{width:min(420px,100%);margin:8vh auto;text-align:center}.orb{margin:auto;width:70px;height:70px;border-radius:24px;background:#28213f;color:#c7baff;display:grid;place-items:center;font-size:34px}
h1{font-size:29px;margin:18px 0 6px}.muted{color:var(--muted);font-size:14px}.card{margin-top:24px;padding:20px;text-align:left;background:#191b25;border:1px solid var(--line);border-radius:18px}
.tabs{display:flex;background:#101116;border-radius:10px;padding:4px}.tab{width:50%;border:0;background:none;color:var(--muted);padding:10px;border-radius:8px}.tab.active{background:#302849;color:white}
label{display:block;color:#bbc0ce;font-size:12px;margin:15px 0 7px}input{width:100%;padding:13px;background:#101219;border:1px solid #303444;border-radius:10px;color:white;outline:none}
.primary{width:100%;margin-top:20px;padding:13px;border:0;border-radius:10px;background:linear-gradient(110deg,var(--a),var(--b));color:white;font-weight:700}
#error{color:#ff858e;font-size:12px;min-height:18px;margin-top:10px}
.chat{flex:1;min-height:calc(100vh - 110px);margin:16px 0;display:grid;grid-template-columns:125px 1fr;border:1px solid var(--line);border-radius:16px;overflow:hidden;background:#171922}
.side{padding:12px 7px;background:#191b25;border-right:1px solid var(--line)}.caption{font-size:9px;color:var(--muted);letter-spacing:1px;margin:4px 4px 12px}
.person{padding:10px 6px;border-radius:10px;cursor:pointer;overflow:hidden}.person.active,.person:hover{background:#302849}.avatar{width:32px;height:32px;border-radius:11px;background:linear-gradient(135deg,#6653a8,#315b83);display:grid;place-items:center;font-weight:bold;margin-bottom:5px}.pname{font-size:11px;overflow:hidden;text-overflow:ellipsis}
.main{min-width:0;display:flex;flex-direction:column}.empty{margin:auto;text-align:center;color:var(--muted)}.head{padding:15px;border-bottom:1px solid var(--line);font-weight:bold}.messages{flex:1;overflow:auto;padding:14px;display:flex;flex-direction:column;gap:10px}
.msg{max-width:85%;padding:10px 12px;border-radius:13px;background:#292d3a;font-size:13px;white-space:pre-wrap;overflow-wrap:anywhere}.mine{align-self:flex-end;background:linear-gradient(130deg,#6854ad,#4e68a5)}.time{font-size:9px;opacity:.65;text-align:right;margin-top:4px}
form.send{display:flex;gap:8px;padding:10px;border-top:1px solid var(--line)}form.send input{min-width:0}.send button{border:0;border-radius:10px;padding:0 16px;background:linear-gradient(135deg,var(--a),var(--b));color:white}
.hidden{display:none!important}.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#292d3a;padding:10px 15px;border-radius:10px;opacity:0;pointer-events:none}.toast.show{opacity:1}
@media(min-width:650px){.chat{grid-template-columns:260px 1fr}.person{display:flex;align-items:center;gap:10px}.avatar{margin:0}.pname{font-size:13px}}
</style></head><body><div class="app">
<header><div class="logo">N</div><div><div class="brand">NEXUS</div><div class="small">твой круг общения</div></div><button id="logout" class="hidden">Выйти</button></header>
<section id="auth" class="auth"><div class="orb">✦</div><h1>Связь без границ.</h1><p class="muted">Создай аккаунт или войди.</p>
<div class="card"><div class="tabs"><button id="loginTab" class="tab active">Вход</button><button id="regTab" class="tab">Регистрация</button></div>
<form id="authForm"><label>Имя пользователя</label><input id="username" minlength="3" maxlength="20" placeholder="Например, player_01" required>
<label>Пароль</label><input id="password" type="password" minlength="6" placeholder="Минимум 6 символов" required>
<button id="authBtn" class="primary">Войти</button><div id="error"></div></form></div></section>
<section id="chat" class="chat hidden"><aside class="side"><div class="caption">СОБЕСЕДНИКИ</div><div id="users"></div></aside>
<main class="main"><div id="empty" class="empty">✧<h3>Выбери собеседника</h3><div class="small">Твои диалоги появятся здесь</div></div>
<div id="dialog" class="hidden" style="display:flex;flex-direction:column;flex:1;min-height:0"><div class="head" id="chatName">Чат</div><div id="messages" class="messages"></div>
<form id="sendForm" class="send"><input id="message" maxlength="2000" placeholder="Написать сообщение..." autocomplete="off"><button>➤</button></form></div></main></section>
<div id="toast" class="toast"></div></div>
<script>
const $=id=>document.getElementById(id);let token=localStorage.getItem('nx_token')||'',me=JSON.parse(localStorage.getItem('nx_user')||'null'),selected=null,register=false,lastId=0,timer=null;
async function api(url,opt={}){let h={'Content-Type':'application/json'};if(token)h.Authorization='Bearer '+token;let r=await fetch(url,{...opt,headers:h});let d=await r.json().catch(()=>({error:'Ошибка сервера'}));if(!r.ok)throw Error(d.error||'Ошибка');return d}
function toast(s){$('toast').textContent=s;$('toast').classList.add('show');setTimeout(()=>$('toast').classList.remove('show'),2200)}
function mode(v){register=v;$('loginTab').classList.toggle('active',!v);$('regTab').classList.toggle('active',v);$('authBtn').textContent=v?'Создать аккаунт':'Войти';$('error').textContent=''}
$('loginTab').onclick=()=>mode(false);$('regTab').onclick=()=>mode(true);
$('authForm').onsubmit=async e=>{e.preventDefault();try{let d=await api(register?'/api/register':'/api/login',{method:'POST',body:JSON.stringify({username:$('username').value.trim(),password:$('password').value})});token=d.token;me=d.user;localStorage.setItem('nx_token',token);localStorage.setItem('nx_user',JSON.stringify(me));await enter()}catch(x){$('error').textContent=x.message}};
async function enter(){$('auth').classList.add('hidden');$('chat').classList.remove('hidden');$('logout').classList.remove('hidden');try{await loadUsers()}catch(e){toast(e.message);logoutLocal();return}if(timer)clearInterval(timer);timer=setInterval(()=>{if(selected)loadMessages(true).catch(()=>{})},2000)}
async function loadUsers(){let d=await api('/api/users');$('users').innerHTML='';if(!d.users.length){$('users').textContent='Пока нет других пользователей';return}d.users.forEach(u=>{let el=document.createElement('div');el.className='person'+(selected&&selected.id===u.id?' active':'');let av=document.createElement('div');av.className='avatar';av.textContent=u.username[0].toUpperCase();let nm=document.createElement('div');nm.className='pname';nm.textContent=u.username;el.append(av,nm);el.onclick=()=>openUser(u);$('users').append(el)})}
async function openUser(u){selected=u;lastId=0;$('empty').classList.add('hidden');$('dialog').classList.remove('hidden');$('chatName').textContent=u.username;await loadUsers();await loadMessages()}
async function loadMessages(silent=false){if(!selected)return;let d=await api('/api/messages/'+selected.id),box=$('messages'),newest=d.messages.length?d.messages[d.messages.length-1].id:0;if(silent&&newest===lastId)return;let bottom=box.scrollHeight-box.scrollTop-box.clientHeight<100;box.innerHTML='';d.messages.forEach(m=>{let el=document.createElement('div');el.className='msg '+(m.sender_id===me.id?'mine':'');let txt=document.createElement('div');txt.textContent=m.body;let tm=document.createElement('div');tm.className='time';tm.textContent=m.created_at;el.append(txt,tm);box.append(el)});lastId=newest;if(!silent||bottom)box.scrollTop=box.scrollHeight}
$('sendForm').onsubmit=async e=>{e.preventDefault();if(!selected)return;let input=$('message'),body=input.value.trim();if(!body)return;input.value='';try{await api('/api/messages',{method:'POST',body:JSON.stringify({receiver_id:selected.id,body})});await loadMessages()}catch(x){input.value=body;toast(x.message)}};
function logoutLocal(){token='';me=null;selected=null;localStorage.removeItem('nx_token');localStorage.removeItem('nx_user');$('chat').classList.add('hidden');$('auth').classList.remove('hidden');$('logout').classList.add('hidden');if(timer)clearInterval(timer)}
$('logout').onclick=async()=>{try{await api('/api/logout',{method:'POST'})}catch(e){}logoutLocal()};
if(token&&me)enter();
</script></body></html>"""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      username TEXT NOT NULL UNIQUE COLLATE NOCASE,
      password_hash TEXT NOT NULL, token TEXT UNIQUE,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS messages(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      body TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """)
    conn.commit()
    conn.close()

# Инициализация БД при импорте модуля — работает и с `gunicorn app:app`, и с `python app.py`
init_db()

def auth_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        token = header[7:] if header.startswith("Bearer ") else ""
        user = db().execute("SELECT id,username FROM users WHERE token=?", (token,)).fetchone()
        if not user:
            return jsonify(error="Войди в аккаунт заново"), 401
        g.user = user
        return fn(*args, **kwargs)
    return wrapped

@app.get("/")
def home():
    return render_template_string(PAGE)

@app.post("/api/register")
def register():
    data=request.get_json(silent=True) or {}
    username=str(data.get("username","")).strip()
    password=str(data.get("password",""))
    if not 3<=len(username)<=20 or not username.replace("_","").isalnum():
        return jsonify(error="Имя: 3–20 символов, буквы, цифры и _"),400
    if len(password)<6:
        return jsonify(error="Пароль должен быть не короче 6 символов"),400
    token=secrets.token_urlsafe(32)
    try:
        cur=db().execute("INSERT INTO users(username,password_hash,token) VALUES(?,?,?)",
                         (username,generate_password_hash(password),token))
        db().commit()
        return jsonify(token=token,user={"id":cur.lastrowid,"username":username})
    except sqlite3.IntegrityError:
        return jsonify(error="Это имя уже занято"),409

@app.post("/api/login")
def login():
    data=request.get_json(silent=True) or {}
    username=str(data.get("username","")).strip()
    password=str(data.get("password",""))
    user=db().execute("SELECT * FROM users WHERE username=?",(username,)).fetchone()
    if not user or not check_password_hash(user["password_hash"],password):
        return jsonify(error="Неверное имя или пароль"),401
    token=secrets.token_urlsafe(32)
    db().execute("UPDATE users SET token=? WHERE id=?",(token,user["id"]))
    db().commit()
    return jsonify(token=token,user={"id":user["id"],"username":user["username"]})

@app.post("/api/logout")
@auth_required
def logout():
    db().execute("UPDATE users SET token=NULL WHERE id=?",(g.user["id"],));db().commit()
    return jsonify(ok=True)

@app.get("/api/users")
@auth_required
def users():
    rows=db().execute("SELECT id,username FROM users WHERE id!=? ORDER BY username LIMIT 200",(g.user["id"],)).fetchall()
    return jsonify(users=[dict(r) for r in rows])

@app.get("/api/messages/<int:other_id>")
@auth_required
def get_messages(other_id):
    rows=db().execute("""SELECT id,sender_id,receiver_id,body,created_at FROM messages
      WHERE (sender_id=? AND receiver_id=?) OR (sender_id=? AND receiver_id=?)
      ORDER BY id DESC LIMIT 100""",(g.user["id"],other_id,other_id,g.user["id"])).fetchall()
    return jsonify(messages=[dict(r) for r in reversed(rows)])

@app.post("/api/messages")
@auth_required
def send_message():
    data=request.get_json(silent=True) or {}
    receiver=data.get("receiver_id");body=str(data.get("body","")).strip()
    if not isinstance(receiver,int) or receiver==g.user["id"]:
        return jsonify(error="Некорректный собеседник"),400
    if not body or len(body)>2000:
        return jsonify(error="Сообщение должно быть от 1 до 2000 символов"),400
    if not db().execute("SELECT id FROM users WHERE id=?",(receiver,)).fetchone():
        return jsonify(error="Пользователь не найден"),404
    db().execute("INSERT INTO messages(sender_id,receiver_id,body) VALUES(?,?,?)",(g.user["id"],receiver,body))
    db().commit()
    return jsonify(ok=True),201

if __name__ == "__main__":
    app.run(host="0.0.0.0",port=5000,debug=False)
