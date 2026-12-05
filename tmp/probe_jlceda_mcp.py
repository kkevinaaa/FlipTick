import subprocess,json,threading,queue,time
p=subprocess.Popen(['D:/lceda-pro/lceda-pro.exe','--mcp','stdio'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf8',creationflags=subprocess.CREATE_NO_WINDOW)
q=queue.Queue()
def reader():
 for l in p.stdout:q.put(l)
threading.Thread(target=reader,daemon=True).start()
def send(o):p.stdin.write(json.dumps(o)+'\n');p.stdin.flush()
def req(i,method,params):
 send(dict(jsonrpc='2.0',id=i,method=method,params=params));deadline=time.time()+20
 while time.time()<deadline:
  line=q.get(timeout=max(.1,deadline-time.time()))
  try:r=json.loads(line)
  except ValueError:continue
  if r.get('id')==i:return r
 raise TimeoutError(method)
try:
 r=req(1,'initialize',{'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'FlipTick-local-verification','version':'1.0'}});print('INITIALIZE',json.dumps(r,ensure_ascii=False))
 send({'jsonrpc':'2.0','method':'notifications/initialized','params':{}})
 r=req(2,'tools/list',{});print('TOOLS',json.dumps(r,ensure_ascii=False))
 r=req(3,'tools/call',{'name':'lceda-pro.help','arguments':{'path':'doctor'}});print('DOCTOR_HELP',json.dumps(r,ensure_ascii=False))
 r=req(4,'tools/call',{'name':'lceda-pro.call','arguments':{'path':'doctor','input':{}}});print('DOCTOR_MCP',json.dumps(r,ensure_ascii=False))
finally:
 p.stdin.close()
 try:p.wait(timeout=4)
 except subprocess.TimeoutExpired:p.terminate()
