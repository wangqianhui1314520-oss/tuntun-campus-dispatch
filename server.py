import os,sys,json,sqlite3,secrets,hashlib,time,uuid,threading,webbrowser,datetime,re,traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from http.cookies import SimpleCookie
import engine,ai_routes,market
WEB=Path(__file__).resolve().parent/'web'
ROOT=Path(os.getenv('TUN_HOME') or Path(os.getenv('LOCALAPPDATA',Path.home()))/'TunTunLife2');ROOT.mkdir(parents=True,exist_ok=True)
DB=ROOT/'dispatch.db'; lock=threading.RLock();sessions={};fails=[]
def dump(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
def stamp():return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def hashpw(s,salt):return hashlib.pbkdf2_hmac('sha256',s.encode(),salt.encode(),300000).hex()
def audit(c,msg):c.execute('insert into audit values(?,?)',(stamp(),msg))
def setpw(c,pw):
 salt=secrets.token_hex(16);c.execute('update settings set salt=?,pw=?',(salt,hashpw(pw,salt)));sessions.clear()
def init():
 with sqlite3.connect(DB) as c:
  c.executescript('''create table if not exists settings(cfg text,v integer,salt text,pw text);create table if not exists audit(ts text,event text);''')
  ai_routes.init(c)
  market.init(c)
  if not c.execute('select 1 from settings').fetchone():
   pw=secrets.token_urlsafe(10);c.execute('insert into settings values(?,1,null,null)',(dump(engine.defaults()),));setpw(c,pw);audit(c,'初始化工作台');print('首次管理员口令（请保存并及时修改）：',pw,flush=True)
  if '--reset-password' in sys.argv:
   pw=secrets.token_urlsafe(10);setpw(c,pw);audit(c,'本机重置口令');print('重置口令：',pw,flush=True)
def check(cond,msg='请核对输入内容'):
 if not cond: raise ValueError(msg)
def text(s,n=80):return isinstance(s,str) and 0<len(s.strip())<=n and not re.search(r'[\x00-\x1f<>]',s)
def validate(g):
 check(text(g['brand'],24),'品牌名须为 1–24 字');p=g['places'];w=g['weights'];check(isinstance(p,list) and 4<=len(p)<=120 and all(text(i,32) for i in p) and len(set(p))==len(p),'请设置 4–120 个不同地点');check(type(g['limit'])==int and 1<=g['limit']<=3,'单轮邀请上限为 1–3 人');check(len(w)==4 and all(type(v) in (int,float) and 0<=v<=100 for v in w) and abs(sum(w)-100)<0.001,'四项权重之和须为 100')
 check(set(g)=={'brand','places','limit','weights','coords'},'配置中存在不适用的字段')
 if 'coords' in g:check(isinstance(g['coords'],list) and len(g['coords'])==len(p) and all(isinstance(z,list) and len(z)==2 and all(type(x) is int and abs(x)<=50000 for x in z) for z in g['coords']),'每个地点需设置两项整数坐标（±50000 米）')
def view(c):
 s,v=c.execute('select cfg,v from settings').fetchone();return dict(config=json.loads(s),ai=ai_routes.state(c),version=v,logs=[dict(time=t,event=e) for t,e in c.execute('select * from audit order by rowid desc limit 100')])
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def send(self,d,code=200,typ='application/json; charset=utf-8'):
  b=d if isinstance(d,bytes) else dump(d).encode();self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self';img-src 'self' data:;style-src 'self' 'unsafe-inline';object-src 'none';frame-ancestors 'none';base-uri 'none'");self.send_header('Content-Length',str(len(b)))
  if hasattr(self,'cookie'):self.send_header('Set-Cookie','tun='+self.cookie+'; HttpOnly; SameSite=Strict; Path=/')
  if getattr(self,'member_cookie',None):
   self.send_header('Set-Cookie',self.member_cookie+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=7776000')
  self.send_header('Referrer-Policy','no-referrer')
  self.end_headers();self.wfile.write(b)
 def do_GET(self):self.handle_req(False)
 def do_POST(self):self.handle_req(True)
 def handle_req(self,post):
  global NET,JOIN
  path=urlsplit(self.path).path;d={};host=self.headers.get('Host','');port=self.server.server_port
  peer=bool(NET and self.server is NET)
  if peer:
   if host!=LINK[7:] or self.headers.get('Origin',LINK)!=LINK:return self.send({},403)
   if path not in ('/','/api/live','/api/parse','/life.js','/life.css','/guide.js','/guide.css','/logo.svg','/food.svg','/parcel.svg','/print.svg','/borrow.svg','/more.svg','/courier.svg'):
    return self.send({},404)
  elif host not in (f'127.0.0.1:{port}',f'localhost:{port}') or self.headers.get('Origin','http://'+host)!='http://'+host:return self.send({'error':'来源不匹配'},403)
  if peer and path.startswith('/api/') and not secrets.compare_digest(self.headers.get('X-Join',''),JOIN):
   return self.send({'error':'请用主机的同网二维码重新加入'},403)
  if not post and not path.startswith('/api/'):
   key={'/':'index.html','/admin':'admin.html'}.get(path,path[1:]);f=WEB/key
   if not re.fullmatch('[a-z0-9.-]+',key) or not f.is_file():return self.send({},404)
   return self.send(f.read_bytes(),typ={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.svg':'image/svg+xml'}[f.suffix])
  try:
   if post:
    n=int(self.headers.get('Content-Length',0));check(0<n<=1500000 and self.headers.get_content_type()=='application/json','请使用 JSON 请求');d=json.loads(self.rfile.read(n));check(isinstance(d,dict))
   cookies=SimpleCookie(self.headers.get('Cookie',''));sid=cookies['tun'].value if 'tun' in cookies else ''
   if path=='/api/live':
    name='ttlife_a'
    token=cookies[name].value if name in cookies else ''
    if not post or n>8192:return self.send({},400)
    with lock:
     db=sqlite3.connect(DB)
     try:
      with db:r,tok=market.route(db,d,token,sys.modules[__name__],peer)
     finally:db.close()
    if tok:self.member_cookie=name+'='+tok
    if not peer:r['share']=LINK+'/#join='+JOIN if NET else ''
    return self.send(r)
   if path=='/api/share' and post:
    with lock:
     if d.get('action')=='stop':
      if NET:NET.shutdown();NET.server_close()
      NET=None
      JOIN=secrets.token_urlsafe(24)
      return self.send(dict(stopped=True))
     if not NET:
      try:network()
      except OSError:raise ValueError('同网端口不可用，请检查网络和端口占用')
     link=LINK+'/#join='+JOIN
     return self.send({'qr':qrdata(link),'url':link})
   if post and path in ('/api/parse','/api/ai'):
    service=sys.modules[__name__]
    if path=='/api/ai':
     res,code=ai_routes.configure(d,sid,service)
    else:
     if peer:d['ai']=False
     res,code=ai_routes.parse(d,service)
    return self.send(res,code)
   with lock:
    c=sqlite3.connect(DB)
    try:
     with c:res,code=self.api(c,path,post,d,sid)
    finally:c.close()
   self.send(res,code)
  except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:self.send({'error':str(e) if type(e)==ValueError else '数据格式不正确，请检查必填项'},400)
  except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):pass
  except Exception:self.send({'error':'操作未完成，请查看启动窗口'},500)
 def api(self,c,path,post,d,sid):
  s,v,salt,pw=c.execute('select * from settings').fetchone();g=json.loads(s);now=time.time();route=path[5:]
  if post and route=='login':
   fails[:]=[x for x in fails if x>now-60];
   if len(fails)>=8:return {'error':'请稍后再试'},429
   if not secrets.compare_digest(hashpw(d['password'],salt),pw):fails.append(now);return {'error':'管理口令不正确'},401
   self.cookie=secrets.token_urlsafe(32);sessions[self.cookie]=now+28800;audit(c,'管理员登录');return {},200
  if route in ('admin','config','password','logout','ops') and sessions.get(sid,0)<now:return {'error':'请先登录企业工作台'},401
  if route=='ops':return market.operations(c,post,d,sys.modules[__name__]),200
  if not post:
   if route=='admin':return view(c),200
   if route=='info':return dict(ai=ai_routes.state(c),lan=bool(NET),brand=g['brand'],places=g['places'],limit=g['limit'],version=v),200
  elif route=='logout':sessions.pop(sid,None);self.cookie='';return {},200
  elif route=='password':
   check(secrets.compare_digest(hashpw(d['password'],salt),pw),'旧口令错误');check(8<=len(d['newPassword'])<=128,'新口令须为 8–128 位');setpw(c,d['newPassword']);sessions[sid]=now+28800;audit(c,'修改管理口令');return {},200
  elif route=='config':
   if v!=d['version']:return {'error':'版本冲突，请刷新后重试'},409
   conf=d['config'];validate(conf);c.execute('update settings set cfg=?,v=v+1',(dump(conf),));audit(c,'保存配置 v%d · 每轮 %d 人 · 权重 %s'%(v+1,conf['limit'],conf['weights']));return view(c),200
  return {'error':'请求不存在'},404
import ipaddress,socket,io,base64
NET=None
LINK=''
JOIN=secrets.token_urlsafe(24)
def qrdata(data):
 import qrcode,qrcode.image.svg
 m=qrcode.make(data,image_factory=qrcode.image.svg.SvgPathImage);buf=io.BytesIO();m.save(buf)
 return base64.b64encode(buf.getvalue()).decode()
def network():
 global NET,LINK
 ip=os.getenv('TUN_LAN_IP') or socket.gethostbyname(socket.gethostname())
 a=ipaddress.ip_address(ip)
 if not (a.version==4 and any(a in ipaddress.ip_network(b) for b in ['10.0.0.0/8','192.168.0.0/16','172.16.0.0/12']) or (a.is_loopback and os.getenv('TUN_TEST')=='1')):
  raise ValueError('请先连接局域网，再开启同网邀请')
 NET=ThreadingHTTPServer((ip,int(os.getenv('TUN_PEER_PORT','8720'))),Handler)
 LINK=f'http://{ip}:{NET.server_port}'
 threading.Thread(target=NET.serve_forever,daemon=True).start()
 print('同网互助已开启：仅向可信搭子展示「我的 → 同网邀请」二维码。',flush=True)
if __name__=='__main__':
 if not sys.stdout.isatty():sys.stdout.reconfigure(encoding='utf-8')
 port=int(os.getenv('TUN_PORT','0'));server=ThreadingHTTPServer(('127.0.0.1',port),Handler);init()
 if '--community' in sys.argv:
  try:network()
  except Exception as e:print('同网功能未开启，保留本机服务：',e,flush=True)
 url=f'http://127.0.0.1:{server.server_port}/';print('豚豚搭子 | 本机服务',url,'\n数据目录：',ROOT,'\n保持此窗口打开。关闭窗口或按 Ctrl+C 退出。',flush=True)
 if '--no-browser' not in sys.argv:webbrowser.open(url)
 try:server.serve_forever()
 except KeyboardInterrupt:pass

