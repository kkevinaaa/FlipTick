from pathlib import Path
import json, hashlib, shutil
root=Path(__file__).resolve().parents[1]
src=root/'tmp/fliptick_live_source.txt'
sections=[]; section=[]
for l in src.read_text(encoding='utf8').splitlines():
    if l.startswith('{"type":"DOCHEAD"}'):
        if section: sections.append(section)
        section=[]
    section.append(l)
if section:sections.append(section)
page=next(s for s in sections if '"docType":"SCH_PAGE"' in s[0])
replacements={
 'TRAIL-1 / 双层番茄钟 / V0.1 电路初稿 / 2026-12-01':'FlipTick / 双层番茄钟 / V0.1 电路初稿 / 2026-12-01',
 'BATTERY 1S / 插座待定':'BAT 1S / 1x2 P2.54',
 'SC7A20H：3V3、GND、SCL、SDA、ACC_INT 为逻辑接口，排针顺序待模块照片。':'SC7A20H 实物为 8 针；疑似丝印错位，待恢复成功测试接线后映射。',
 '其余待定项与验证记录见 hardware/Trail1_DualPCB_V0.1_review.md。':'验证记录见 hardware/fliptick/FlipTick_DualPCB_V0.1_review.md。'
}
out=[];changes=[]
for l in page:
    if '||' not in l:continue
    a,b=l.split('||',1);h=json.loads(a);body=b.rstrip('|')
    if not body or h['type']=='ELE_PLACEHOLDER':continue
    d=json.loads(body)
    if d.get('value') in replacements:
        changes.append(d['value']);d['value']=replacements[d['value']]
    if h['type']=='ATTR' and d.get('parentId')=='7090ab1b74fe4902' and d.get('key')=='Description':
        d['value']='Battery wire solder pads: 1x2 P2.54mm PTH; pin1 VBAT(+), pin2 GND(-). Pad/drill dimensions to be assigned during PCB layout.'
    out.append(json.dumps(h,ensure_ascii=False,separators=(',',':'))+'||'+json.dumps(d,ensure_ascii=False,separators=(',',':'))+'|')
(root/'tmp/fliptick_updated_source.txt').write_text('\n'.join(out)+'\n',encoding='utf8')
print('Text changes:',changes)
print('Page records:',len(out))
refs=root/'hardware/references'
photo=Path('C:/Users/YE/Documents/Tencent Files/1956240261/nt_qq/nt_data/Pic/2026-11/Ori/8b6cdab849f48c1bab782c5bc008e4f5.jpg')
target=refs/'sc7a20h/sc7a20h_actual_front.jpg'
shutil.copy2(photo,target)
sources=json.loads((refs/'sources.json').read_text(encoding='utf8'))
if not any(s['file']=='sc7a20h/sc7a20h_actual_front.jpg' for s in sources):
    sources.append(dict(file='sc7a20h/sc7a20h_actual_front.jpg',source_path=photo.as_posix(),description='2026-12-01 actual SC7A20H module silk; wiring reversal not yet resolved',sha256=hashlib.sha256(photo.read_bytes()).hexdigest()))
(refs/'sources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(root/'hardware/fliptick').mkdir(exist_ok=True)
