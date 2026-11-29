"""Derive sizes from the approved raster; never redraw, crop, recolor or route to receipts."""
import base64,hashlib,json,shutil
from pathlib import Path
from PIL import Image,ImageOps,__version__
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'branding/system/apexpos-approved-original.jpg'
# Explicit complete user-supplied digest; not an inferred provenance claim.
EXPECTED='b664e2e915be6c8e9c4f6cf295341a9a0cbf853627e9a820757cfd323a0d88bd'

def generate():
    assert SOURCE.is_file() and not SOURCE.is_symlink()
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==EXPECTED
    with Image.open(SOURCE) as opened:
        assert opened.format=='JPEG' and opened.size==(752,719)
        assert opened.getexif().get(274,1)==1
        original=opened.convert('RGB')
    assets={}
    def save(path,size,fraction=0.94,round_icon=False,transparent=False):
        canvas=Image.new('RGBA',size,(0,0,0,0) if transparent else (255,255,255,255))
        bounded=(max(1,int(size[0]*fraction)),max(1,int(size[1]*fraction)))
        content=ImageOps.contain(original,bounded,Image.Resampling.LANCZOS)
        location=((size[0]-content.width)//2,(size[1]-content.height)//2)
        if round_icon:
            from PIL import ImageDraw
            mask=Image.new('L',size);ImageDraw.Draw(mask).ellipse((0,0,size[0]-1,size[1]-1),fill=255);canvas.putalpha(mask)
        canvas.paste(content,location)
        path.parent.mkdir(parents=True,exist_ok=True);canvas.save(path,optimize=True)
        assets[str(path.relative_to(ROOT))]={'size':list(size),'content_rect':[*location,content.width,content.height],'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'whole_original_preserved':True}
        return canvas
    for app,title in [('pos-web','ApexPOS POS'),('backoffice','ApexPOS Backoffice')]:
        public=ROOT/app/'public';dest=public/'branding/apexpos-system-logo.jpg';dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(SOURCE,dest)
        assets[str(dest.relative_to(ROOT))]={'size':[752,719],'sha256':EXPECTED,'unchanged_original_copy':True}
        for size in [16,32,48,128,180,192,512]:save(public/f'branding/icon-{size}.png',(size,size))
        for size in [192,512]:save(public/f'branding/maskable-{size}.png',(size,size),fraction=0.54)
        im=Image.open(public/'branding/icon-48.png');im.save(public/'favicon.ico',sizes=[(16,16),(32,32),(48,48)])
        assets[str((public/'favicon.ico').relative_to(ROOT))]={'sha256':hashlib.sha256((public/'favicon.ico').read_bytes()).hexdigest()}
        encoded=base64.b64encode((public/'branding/icon-128.png').read_bytes()).decode()
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><image width="128" height="128" href="data:image/png;base64,{encoded}"/></svg>\n'
        (public/'favicon.svg').write_text(svg)
        assets[str((public/'favicon.svg').relative_to(ROOT))]={'sha256':hashlib.sha256((public/'favicon.svg').read_bytes()).hexdigest()}
        manifest={'id':'/','name':title,'short_name':'ApexPOS','start_url':'/','scope':'/','display':'standalone','background_color':'#ffffff','theme_color':'#07583b',
            'icons':[{'src':f'/branding/icon-{s}.png','sizes':f'{s}x{s}','type':'image/png','purpose':'any'} for s in [192,512]]+[{'src':f'/branding/maskable-{s}.png','sizes':f'{s}x{s}','type':'image/png','purpose':'maskable'} for s in [192,512]]}
        (public/'manifest.webmanifest').write_text(json.dumps(manifest,indent=2)+'\n')
        assets[str((public/'manifest.webmanifest').relative_to(ROOT))]={'sha256':hashlib.sha256((public/'manifest.webmanifest').read_bytes()).hexdigest()}
    resources=ROOT/'pos-web/android/app/src/main/res'
    for density,legacy,foreground in [('mdpi',48,108),('hdpi',72,162),('xhdpi',96,216),('xxhdpi',144,324),('xxxhdpi',192,432)]:
        folder=resources/f'mipmap-{density}'
        save(folder/'ic_launcher.png',(legacy,legacy))
        save(folder/'ic_launcher_round.png',(legacy,legacy),fraction=0.66,round_icon=True)
        save(folder/'ic_launcher_foreground.png',(foreground,foreground),fraction=0.42,transparent=True)
    for path in sorted(resources.glob('drawable*/splash.png')):
        with Image.open(path) as existing:size=existing.size
        # Contain the full source in a centered box; no device-size/aspect change.
        canvas=Image.new('RGB',size,'white');bound=int(min(size)*0.38);content=ImageOps.contain(original,(bound,bound),Image.Resampling.LANCZOS);location=((size[0]-content.width)//2,(size[1]-content.height)//2);canvas.paste(content,location);canvas.save(path,optimize=True)
        assets[str(path.relative_to(ROOT))]={'size':list(size),'content_rect':[*location,content.width,content.height],'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'whole_original_preserved':True}
    result={'source':'branding/system/apexpos-approved-original.jpg','source_sha256':EXPECTED,'source_size':[752,719],'generator':'Pillow '+__version__,'resampling':'LANCZOS contain, no crop/recolor/redraw','customer_receipt_logo':False,'android_package_or_signing_changed':False,'assets':assets}
    (SOURCE.parent/'derived-assets.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
if __name__=='__main__':print(json.dumps({'derived_assets':len(generate()['assets']),'original_sha256':EXPECTED}))
