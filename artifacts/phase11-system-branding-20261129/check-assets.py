"""Verify source preservation, real decoded dimensions, safe masks and identity invariants."""
import base64,hashlib,json,math,subprocess
from xml.etree import ElementTree
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
m=json.loads((repo/'branding/system/derived-assets.json').read_text());expected='b664e2e915be6c8e9c4f6cf295341a9a0cbf853627e9a820757cfd323a0d88bd'
assert hashlib.sha256((repo/m['source']).read_bytes()).hexdigest()==expected
original=Image.open(repo/m['source']).convert('RGB')
for relative,item in m['assets'].items():
 p=repo/relative;assert hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256']
 if 'size' not in item:continue
 im=Image.open(p);assert list(im.size)==item['size']
 if 'content_rect' not in item:continue
 x,y,w,h=item['content_rect'];assert abs(w/752-h/719)<=1/719
 assert x>=0 and y>=0 and x+w<=im.width and y+h<=im.height
 resized=original.resize((w,h),Image.Resampling.LANCZOS)
 assert im.crop((x,y,x+w,y+h)).convert('RGB').tobytes()==resized.tobytes(),relative
 if 'maskable-' in relative or 'foreground' in relative or '_round' in relative:
  radius=im.width*(.4 if 'maskable-' in relative else (66/108/2 if 'foreground' in relative else .5))
  assert all(math.hypot(cx-im.width/2,cy-im.height/2)<=radius for cx in [x,x+w] for cy in [y,y+h]),relative
 if 'foreground' in relative:assert im.getpixel((0,0))[3]==0
for app in ['pos-web','backoffice']:
 public=repo/app/'public'
 with Image.open(public/'favicon.ico') as ico:
  assert ico.ico.sizes()=={(16,16),(32,32),(48,48)}
  for size in ico.ico.sizes():assert ico.ico.getimage(size).size==size
 svg=ElementTree.parse(public/'favicon.svg').getroot();embedded=svg.find('{http://www.w3.org/2000/svg}image').attrib['href']
 assert embedded.startswith('data:image/png;base64,')
 assert base64.b64decode(embedded.split(',',1)[1])==(public/'branding/icon-128.png').read_bytes()
for relative,digest in json.loads((out/'identity-before.json').read_text()).items():
 assert hashlib.sha256((repo/relative).read_bytes()).hexdigest()==digest
 assert hashlib.sha256(subprocess.check_output(['git','show','HEAD:'+relative],cwd=repo)).hexdigest()==digest
# Contact sheet at actual small sizes and enlarged nearest-neighbour inspection.
canvas=Image.new('RGB',(920,510),'white');draw=ImageDraw.Draw(canvas)
for row,color in enumerate(['#ffffff','#14251c','#07583b']):
 y=row*170;draw.rectangle((0,y,919,y+169),fill=color);draw.text((8,y+8),'Actual pixels / 2x pixel inspection',fill='black' if row==0 else 'white')
 for col,size in enumerate([16,24,32,48,64]):
  icon=Image.open(repo/f'pos-web/public/branding/icon-{size if size in [16,32,48] else 128}.png').convert('RGBA').resize((size,size),Image.Resampling.LANCZOS);x=20+col*180
  canvas.paste(icon,(x,y+35),icon);large=icon.resize((size*2,size*2),Image.Resampling.NEAREST);canvas.paste(large,(x+70,y+35),large)
  draw.text((x,y+145),str(size)+'px / 2x',fill='black' if row==0 else 'white')
canvas.save(out/'small-icons-contact.png')
# WCAG relative luminance for adjacent frame/text (source art itself is exempt branding).
def lum(color):
 v=[int(color[i:i+2],16)/255 for i in [1,3,5]];v=[n/12.92 if n<=.04045 else ((n+.055)/1.055)**2.4 for n in v];return sum(a*b for a,b in zip(v,[.2126,.7152,.0722]))
contrast=(lum('#ffffff')+.05)/(lum('#07583b')+.05);assert contrast>=4.5
(out/'asset-result.json').write_text(json.dumps({'source_sha256':expected,'assets_verified':len(m['assets']),'entire_source_pixel_resize_verified':True,'safe_mask_containment':True,'android_package_manifest_signing_config_unchanged':True,'green_white_frame_text_contrast':contrast,'original_photographic_background_preserved':True,'installed_device_or_physical_print_acceptance':False},indent=2)+'\n')
print('Asset preservation, dimensions, safe masks and Android identity checks passed')
