import json
from pathlib import Path
from PIL import Image,ImageDraw
root=Path(__file__).parent

def decode(s):
    raw=bytes.fromhex(s['pixels']);im=Image.new('RGB',(128,64),'black');px=im.load()
    for y in range(64):
        for x in range(128):
            if raw[y//8*128+x] & (1<<(y%8)):px[x,y]=(245,245,245)
    return im.rotate(90*s.get('frame_rotation',s['rotation']),expand=True)

for index in range(4):
    data=json.loads((root/f'case_{index}.json').read_text(encoding='utf-8'))
    states=[s for s in data['states'] if s.get('pixels') and s['state']=='Cancelled']
    frames=[]
    for s in states:
        im=decode(s);im=im.resize((im.width*4,im.height*4),Image.Resampling.NEAREST)
        canvas=Image.new('RGB',(540,560),(20,22,26));canvas.paste(im,((540-im.width)//2,24))
        ImageDraw.Draw(canvas).text((16,540),f"OLED mirror / {s['cancel_elapsed_ms']} ms / rotation {s['rotation']}",fill='white')
        frames.append(canvas)
    durations=[max(20,b['ms']-a['ms']) for a,b in zip(states,states[1:])]+[500]
    frames[0].save(root/f'cancel_{index}.gif',save_all=True,append_images=frames[1:],duration=durations,loop=0)
    chosen=[min(states,key=lambda s:abs(s['cancel_elapsed_ms']-t)) for t in [150,700,1400,2300]]
    sheet=Image.new('RGB',(4*550,580),(20,22,26));d=ImageDraw.Draw(sheet)
    for col,s in enumerate(chosen):
        im=decode(s);im=im.resize((im.width*4,im.height*4),Image.Resampling.NEAREST)
        sheet.paste(im,(col*550+(550-im.width)//2,30))
        d.text((col*550+20,550),f"{s['cancel_elapsed_ms']} ms",fill='white')
    sheet.save(root/f'storyboard_{index}.png')
print('Rendered four MCU mirror sequences')
