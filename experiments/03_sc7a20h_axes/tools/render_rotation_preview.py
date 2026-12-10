"""Render recorded MCU framebuffer traces. Requires Pillow; no simulated frames."""
import argparse
import json
from pathlib import Path
from PIL import Image,ImageDraw


def frame_image(frame,scale=4):
    raw=bytes.fromhex(frame['pixels']);image=Image.new('RGB',(128,64),'black')
    pixels=image.load()
    for y in range(64):
        for x in range(128):
            if raw[(y//8)*128+x]&(1<<(y%8)):pixels[x,y]=(213,248,250)
    return image.resize((128*scale,64*scale),Image.Resampling.NEAREST)


def render(source,destination):
    data=json.loads(source.read_text(encoding='utf-8'));destination.mkdir(parents=True,exist_ok=True)
    for name,frames in data['frames'].items():
        images=[frame_image(f) for f in frames]
        durations=[max(20,int(b['ms']-a['ms'])) for a,b in zip(frames,frames[1:])]+[650]
        durations[0]+=250
        images[0].save(destination/(name+'.gif'),save_all=True,append_images=images[1:],
                       duration=durations,loop=0,disposal=2,optimize=False)
        selected=[frames[round(i*(len(frames)-1)/7)] for i in range(8)]
        sheet=Image.new('RGB',(1536,432),'#202020');draw=ImageDraw.Draw(sheet)
        for i,f in enumerate(selected):
            x=i%4*384;y=i//4*216;sheet.paste(frame_image(f,3),(x,y))
            draw.text((x+5,y+195),f"{f['ms']}ms / turn {f['fraction']} / roll {f['rolling']}",fill='white')
        sheet.save(destination/(name+'.png'))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('destination',type=Path)
    args=parser.parse_args();render(args.source,args.destination)
