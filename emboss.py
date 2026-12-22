#!/usr/bin/env python3
import argparse, pathlib, subprocess, json, tempfile, re, math, shutil, sys

def mm(s):
 m=re.fullmatch(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+))(mm|cm|in)?',str(s))
 if not m: raise argparse.ArgumentTypeError('Expected length, e.g. 25.4mm or 1in')
 return float(m[1])*{None:1,'mm':1,'cm':10,'in':25.4}[m[2]]
presets={'test':(60,40),'business-card':(88.9,50.8),'4x6':(101.6,152.4),'5x7':(127,177.8),'a2':(107.95,139.7)}


def find_openscad(path=None):
    executable = shutil.which("openscad", path=path)
    if executable or sys.platform != "darwin":
        return executable
    applications = (pathlib.Path("/Applications"), pathlib.Path.home() / "Applications")
    for bundle_pattern in ("OpenSCAD.app", "OpenSCAD-*.app"):
        for directory in applications:
            for bundle in sorted(directory.glob(bundle_pattern), reverse=True):
                executable = shutil.which(str(bundle / "Contents/MacOS/OpenSCAD"))
                if executable:
                    return executable
    return None


def build_parser():
    p=argparse.ArgumentParser(description='Generate paired embossing plates; dimensions default to mm.')
    p.add_argument('svg',type=pathlib.Path)
    p.add_argument('--size',choices=presets,default='test')
    o=p.add_mutually_exclusive_group(); o.add_argument('--landscape',action='store_true'); o.add_argument('--portrait',action='store_true')
    p.add_argument('--fit',choices=['contain','actual','stretch'],default='contain')
    p.add_argument('--align',choices=['center']+[f'{v}-{h}' for v in ['top','middle','bottom'] for h in ['left','center','right']],default='center')
    p.add_argument('--margin',type=mm,nargs='+',default=[0])
    for name,default in [('width',None),('height',None),('base',1.2),('depth',0.8),('clearance',0.4),('vertical-gap',0),('bevel',0),('border',3)]: p.add_argument('--'+name,type=mm,default=default)
    for name,default in [('male-base',None),('female-base',None),('recess-depth',0.5)]: p.add_argument('--'+name,type=mm,default=default)
    p.add_argument('--no-tray',action='store_true')
    for name,default in [('paper-clearance',0.2),('plate-clearance',0.15),('wall-height',1.3),('wall-width',1.2),('notch',10),('paper-gap',0.4)]: p.add_argument('--'+name,type=mm,default=default)
    p.add_argument('--out',type=pathlib.Path,default=pathlib.Path('output'))
    return p


def main():
    p = build_parser()
    a=p.parse_args(); w,h=presets[a.size]
    if a.landscape: w,h=max(w,h),min(w,h)
    if a.portrait: w,h=min(w,h),max(w,h)
    w=a.width if a.width is not None else w; h=a.height if a.height is not None else h
    mb=a.base if a.male_base is None else a.male_base
    fb=a.base if a.female_base is None else a.female_base
    rd=a.recess_depth+a.vertical_gap
    if min(mb,fb,rd)<=0 or rd>=fb: p.error("Recess must be positive and shallower than female base")
    m=a.margin
    if len(m)==1: t=r=b=l=m[0]
    elif len(m)==2: t=b=m[0]; r=l=m[1]
    elif len(m)==3: t,r,b=m; l=r
    elif len(m)==4: t,r,b,l=m
    else: p.error('Margin requires 1 to 4 lengths')
    aw,ah=w-l-r,h-t-b
    if not a.svg.is_file(): p.error('SVG not found')
    if min(w,h,aw,ah,a.base,a.depth)<=0 or min(*m,a.clearance,a.vertical_gap,a.bevel)<0 or a.border<=a.clearance or a.bevel>=a.depth: p.error('Invalid dimensions or border must exceed clearance')
    openscad = find_openscad()
    if openscad is None:
        p.error("OpenSCAD was not found. See README.md for installation.")
    source=f'import({json.dumps(str(a.svg.resolve()))},center=true);'
    with tempfile.TemporaryDirectory() as tmp:
     sc=pathlib.Path(tmp)/'bounds.scad'; dx=pathlib.Path(tmp)/'bounds.dxf'; sc.write_text(source)
     subprocess.run([openscad,'-o',str(dx),str(sc)],check=True,capture_output=True)
     lines=dx.read_text().splitlines(); start=next(i for i,v in enumerate(lines) if v.strip()=='ENTITIES')+1
     xs=[]; ys=[]
     for i in range(start,len(lines)-1,2):
      if lines[i].strip() in ('10','11'): xs.append(float(lines[i+1]))
      if lines[i].strip() in ('20','21'): ys.append(float(lines[i+1]))
     if not xs or not ys: p.error('Empty SVG')
     sw,sh=max(xs)-min(xs),max(ys)-min(ys)
     if min(sw,sh)<=0: p.error('Degenerate SVG')
    if a.fit=='contain': sx=sy=min(aw/sw,ah/sh)
    elif a.fit=='stretch': sx,sy=aw/sw,ah/sh
    else:
     sx=sy=1
     if sw>aw+1e-6 or sh>ah+1e-6: p.error('Actual artwork exceeds available area')
    v,hh=('middle','center') if a.align=='center' else a.align.split('-')
    x=(l-r)/2+{'left':-1,'center':0,'right':1}[hh]*(aw-sw*sx)/2
    y=(b-t)/2+{'bottom':-1,'middle':0,'top':1}[v]*(ah-sh*sy)/2
    art=f'translate([{x},{y}]) scale([{sx},{sy}]) translate([{-(max(xs)+min(xs))/2},{-(max(ys)+min(ys))/2}]) offset(delta=0.001) '+source
    pw,ph=w+2*a.border,h+2*a.border
    common=f'''$fn=48;
    w={pw}; h={ph}; b={mb}; f={fb}; rd={rd}; d={a.depth}; c={a.clearance}; g={a.vertical_gap}; v={a.bevel}; eps=0.01;
    module art() {{ {art} }}
    module plate(t) {{ translate([-w/2,-h/2,0]) cube([w,h,t]); }}
    '''+'''module male() { union() { plate(b); translate([0,0,b-eps]) linear_extrude(d-v+eps) art(); if(v>0) for(i=[0:7]) translate([0,0,b+d-v+i*v/8-eps]) linear_extrude(v/8+eps) offset(delta=-v*(i+1)/8) art(); } }
    module female() { difference() { plate(f); translate([0,0,f-rd]) linear_extrude(rd+eps) mirror([1,0,0]) offset(delta=c) art(); } }
    '''
    if not a.no_tray:
     if min(a.paper_clearance,a.plate_clearance,a.wall_height,a.wall_width,a.paper_gap)<=0 or a.notch<0 or a.notch>=w or a.wall_height<=a.paper_gap or a.border<a.paper_clearance+a.wall_width or a.plate_clearance>=a.paper_clearance+a.border: p.error('Invalid tray dimensions')
     iw,ih=w+2*a.paper_clearance,h+2*a.paper_clearance
     mw,mh=iw-2*a.plate_clearance,ih-2*a.plate_clearance
     if min(mw,mh)<=0 or sw*sx+2*abs(x)>mw or sh*sy+2*abs(y)>mh: p.error('Artwork exceeds nesting plate; increase paper clearance or margin')
     # Female face at b+d+g; male face sits paper-gap above it when loaded.
     common += f"""
     iw={iw}; ih={ih}; mw={mw}; mh={mh}; wh={a.wall_height}; ww={a.wall_width}; notch={a.notch};
     module traywall() {{ difference() {{
     translate([-iw/2-ww,-ih/2-ww,f-eps]) cube([iw+2*ww,ih+2*ww,wh+eps]);
     translate([-iw/2,-ih/2,f-2*eps]) cube([iw,ih,wh+3*eps]);
     if(notch>0) translate([0,ih/2+ww/2,f-2*eps]) cylinder(h=wh+3*eps,r=notch/2);
     }} }}
     module nested_male() {{ intersection() {{ male(); translate([-mw/2,-mh/2,-eps]) cube([mw,mh,b+d+2*eps]); }} }}
     module tray_female() {{ union() {{ female(); traywall(); }} }}
     """
    a.out.mkdir(parents=True,exist_ok=True)
    for side in ('male','female'):
     scad=a.out/(side+'.scad'); stl=a.out/(side+'.stl'); scad.write_text(common+({'male':'nested_male','female':'tray_female'}[side] if not a.no_tray else side)+'();\n'); result=subprocess.run([openscad,'-o',str(stl),str(scad)],capture_output=True,text=True,check=True)
     if 'ERROR:' in result.stderr: stl.unlink(missing_ok=True); raise SystemExit(result.stderr)
    print(f'Paper {w:g} x {h:g} mm; plate {pw:g} x {ph:g} mm; artwork {sw*sx:.3f} x {sh*sy:.3f} mm; minimum geometric closed thickness {max(fb+(a.wall_height if not a.no_tray else 0),fb+mb+max(0,a.depth-rd)):g} mm (without paper).')

    if not a.no_tray: print(f'Tray opening {iw:g} x {ih:g} mm; nested plate {mw:g} x {mh:g} mm; conservative loaded thickness estimate {max(fb+a.wall_height,fb+mb+max(a.paper_gap,a.depth-rd+a.paper_gap)):g} mm (paper-gap is an estimate, not a physical stop).')


if __name__ == "__main__":
    main()
