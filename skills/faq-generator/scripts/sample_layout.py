"""One reviewed, sample-bound document grammar for information and procedures."""
import argparse
import copy
import hashlib
import io
import json
import math
import re
from pathlib import Path

import pymupdf
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree
from common import read, write, sha, annotation_boxes
from editable_shapes import add_screenshot
from annotation_legend import annotation_legend
from table_properties import (VERTICAL, SIDES, apply_table_properties, apply_cell_properties,
                              cell_content_width)

VERSION=2
ALIGN={'left':WD_ALIGN_PARAGRAPH.LEFT,'center':WD_ALIGN_PARAGRAPH.CENTER,
       'right':WD_ALIGN_PARAGRAPH.RIGHT,'justify':WD_ALIGN_PARAGRAPH.JUSTIFY}
FIELDS={'question','description','summary','reference',
        *('metadata.'+s for s in ('update_date','visibility','product','document_number','keywords',
           'audience','software','author','reviewer','contact'))}
STEP_FIELDS={'step.instruction','step.number','step.screenshot_note'}

def number(value,low,high):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not low<=value<=high:
        raise ValueError(f'Layout number must be finite in [{low}, {high}]')
    return value

def color(value):
    if not isinstance(value,str) or not re.fullmatch(r'#?[0-9a-fA-F]{6}',value):raise ValueError('Layout color requires six hex digits')
    return value.lstrip('#').upper()


def validate_annotation_settings(annotation):
    """The same style contract for full profiles and annotation-only callers."""
    if not isinstance(annotation,dict):raise ValueError('Annotation settings must be an object')
    color(annotation.get('color'))
    number(annotation.get('width_fraction'),.00001,.1)
    number(annotation.get('label_size_fraction',.025),.001,.2)
    return annotation

def asset_bytes(profile,block):
    with pymupdf.open(profile['sample']) as sample:
        return sample[block['page']-1].get_pixmap(matrix=pymupdf.Matrix(3,3),clip=pymupdf.Rect(block['bbox_pdf']),alpha=False).tobytes('png')

def walk(blocks):
    """Yield semantic nodes once, excluding merged-away table cells."""
    for block in blocks:
        yield block
        if block['type']=='steps':yield from walk(block['blocks'])
        if block['type']=='table':
            for row in block['rows']:
                for cell in row:
                    if cell is not None:
                        yield from walk(cell.get('blocks',[dict(cell,type='paragraph')]))

def decorative_assets(profile):
    result={}
    def visit(items,path='body'):
        for index,block in enumerate(items):
            key=f'{path}-{index}'
            if block['type']=='image':result['FAQLayout-'+key]=hashlib.sha256(asset_bytes(profile,block)).hexdigest()
            elif block['type']=='table':
                for y,row in enumerate(block['rows']):
                    for x,cell in enumerate(row):
                        if cell is not None:visit(cell.get('blocks',[dict(cell,type='paragraph')]),key+f'-r{y}c{x}')
    visit(profile['layout']['blocks']);return result

def table_count(blocks,steps):
    count=0
    for block in blocks:
        if block['type']=='steps':count+=steps*table_count(block['blocks'],steps)
        elif block['type']=='table':
            count+=1
            for row in block['rows']:
                for cell in row:
                    if cell is not None and 'blocks' in cell:count+=table_count(cell['blocks'],steps)
    return count

def screenshot_alignment(profile):
    return next(b.get('align','center') for b in walk(profile['layout']['blocks']) if b['type']=='screenshot')


def header_alignment_matches(doc,profile):
    """Check effective default-left alignment, including pre-fix templates."""
    header=profile.get('header')
    if not header:return True
    paragraph=doc.sections[0].header.paragraphs[0]
    actual=paragraph.alignment
    style=paragraph.style;seen=set()
    while actual is None and style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        actual=style.paragraph_format.alignment
        style=style.base_style
    return (actual if actual is not None else 0)==ALIGN[header.get('align','left')]

def validate_profile(profile):
    layout=profile.get('layout')
    if not isinstance(layout,dict) or type(layout.get('version')) is not int or layout['version']!=VERSION:
        raise ValueError('Reviewed layout v2 required for every sample; re-inspect legacy/v1 profiles')
    if layout.get('sample_sha256')!=sha(profile['sample']):raise ValueError('Sample changed: inspect it again and rebuild the layout specification')
    if Path(profile['sample']).suffix.lower()!='.pdf':raise ValueError('Reviewed layout currently requires a PDF sample')
    page=profile.get('page_size_pt',[]);margins=profile.get('margins_pt',[])
    if len(page)!=2 or len(margins)!=4:raise ValueError('Layout requires page size and four margins')
    for v in page:number(v,144,2000)
    for v in margins:number(v,0,500)
    width=page[0]-margins[2]-margins[3]
    if width<72 or page[1]-margins[0]-margins[1]<72:raise ValueError('No usable content area')
    number(profile['image_width_pt'],24,width);number(profile['body_size_pt'],6,48)
    if not isinstance(profile.get('font'),str) or not profile['font'].strip():raise ValueError('Font required')
    validate_annotation_settings(profile.get('annotation'))
    styles=layout.get('styles',{})
    if not isinstance(styles,dict):raise ValueError('Invalid layout styles')
    names={'Normal','Title','Heading 1','Heading 2','Caption',*styles}
    for name,style in styles.items():
        if not isinstance(name,str) or not isinstance(style,dict):raise ValueError('Invalid style')
        if 'font' in style and (not isinstance(style['font'],str) or not style['font'].strip()):raise ValueError('Invalid style font')
        if 'size_pt' in style:number(style['size_pt'],6,72)
        if 'color' in style:color(style['color'])
        for key in ('bold','italic','underline','keep_with_next'):
            if key in style and not isinstance(style[key],bool):raise ValueError(f'{key} must be boolean')
        if style.get('align','left') not in ALIGN:raise ValueError('Invalid alignment')
        for key in ('before_pt','after_pt'):
            if key in style:number(style[key],0,144)
        if 'line_spacing' in style:number(style['line_spacing'],.8,3)
    global_fields=[];steps_nodes=[]
    with pymupdf.open(profile['sample']) as pdf:
        def image(block,available):
            if block.get('role') not in ('branding','decoration'):raise ValueError('Sample image must be reviewed branding/decoration')
            n=block.get('page');box=block.get('bbox_pdf',[])
            if type(n) is not int or not 1<=n<=len(pdf) or len(box)!=4:raise ValueError('Invalid sample asset page/region')
            for v in box:number(v,0,2000)
            rect=pymupdf.Rect(box)
            if rect.is_empty or not pdf[n-1].rect.contains(rect):raise ValueError('Sample asset outside page')
            number(block['width_pt'],12,available)
            if block.get('align','left') not in ALIGN:raise ValueError('Invalid image alignment')
        def text(spec,in_step,found):
            if sum(key in spec for key in ('field','text','format'))!=1:raise ValueError('Use exactly one field, static text or step format')
            if 'field' in spec:
                if spec['field'] not in FIELDS|(STEP_FIELDS if in_step else set()):raise ValueError('Unknown or misplaced plan field')
                found.append(spec['field'])
            elif 'format' in spec:
                value=spec['format']
                if not in_step or not isinstance(value,str) or re.sub(r'\{(?:number|instruction)\}','',value).count('{') or re.sub(r'\{(?:number|instruction)\}','',value).count('}'):
                    raise ValueError('Step format supports only {number} and {instruction}')
                if '{instruction}' in value:found.append('step.instruction')
            elif not isinstance(spec['text'],str):raise ValueError('Static text must be a string')
            if 'label' in spec and not isinstance(spec['label'],str):raise ValueError('Invalid label')
            if spec.get('style','Normal') not in names:raise ValueError('Unknown style')
            if 'fill' in spec:color(spec['fill'])
        def blocks(items,in_step=False,available=width,found=None,in_table=False):
            found=global_fields if found is None else found
            if not isinstance(items,list) or not items:raise ValueError('Nonempty ordered block list required')
            for block in items:
                if not isinstance(block,dict):raise ValueError('Blocks must be objects')
                kind=block.get('type')
                if kind=='paragraph':text(block,in_step,found)
                elif kind=='image':
                    if in_step:raise ValueError('Procedural images must use screenshot nodes')
                    image(block,available)
                elif kind=='table':
                    if in_table:raise ValueError('Nested tables are unsupported')
                    widths=block.get('widths_pt',[]);rows=block.get('rows',[])
                    if not isinstance(widths,list) or not widths or not isinstance(rows,list) or not rows or any(not isinstance(row,list) or len(row)!=len(widths) for row in rows):raise ValueError('Invalid table dimensions')
                    for w in widths:number(w,12,available)
                    for key in ('border_width_pt','outer_border_width_pt'):
                        if key in block:number(block[key],.25,12)
                    if 'indent_pt' in block:number(block['indent_pt'],-144,144)
                    if not isinstance(block.get('cell_vertical_align','top'),str) or block.get('cell_vertical_align','top') not in VERTICAL:
                        raise ValueError('Table cell_vertical_align must be top, center or bottom')
                    if 'cell_margins_pt' in block:
                        margins=block['cell_margins_pt']
                        if not isinstance(margins,dict) or not margins or set(margins)-set(SIDES):
                            raise ValueError('Cell margins require top, bottom, left or right point values')
                        for margin in margins.values():number(margin,0,72)
                    if sum(widths)>available+.1:raise ValueError('Table exceeds content width')
                    covered=set();anchors=set()
                    for merge in block.get('merges',[]):
                        if not isinstance(merge,list) or len(merge)!=4 or any(type(v) is not int for v in merge):raise ValueError('Invalid cell merge')
                        r,c,rr,cc=merge
                        if not (0<=r<=rr<len(rows) and 0<=c<=cc<len(widths)) or (r==rr and c==cc):raise ValueError('Invalid cell merge bounds')
                        region={(y,x) for y in range(r,rr+1) for x in range(c,cc+1)}
                        if region & (covered|anchors):raise ValueError('Overlapping cell merges')
                        anchors.add((r,c));covered |= region-{(r,c)}
                    for y,row in enumerate(rows):
                        for x,spec in enumerate(row):
                            if (y,x) in covered:
                                if spec is not None:raise ValueError('Merged-away cells must be null')
                                continue
                            if not isinstance(spec,dict):raise ValueError('Unmerged cells require bindings/blocks')
                            if not isinstance(spec.get('vertical_align','top'),str) or spec.get('vertical_align','top') not in VERTICAL:
                                raise ValueError('Cell vertical_align must be top, center or bottom')
                            cell_width=widths[x]
                            for r,c,rr,cc in block.get('merges',[]):
                                if (y,x)==(r,c):cell_width=sum(widths[c:cc+1])
                            content_width=cell_content_width(block,cell_width)
                            if 'cell_margins_pt' in block and content_width<=0:
                                raise ValueError('Cell margins leave no content width')
                            if 'blocks' in spec:
                                if any(k in spec for k in ('field','text','format')):raise ValueError('Cell blocks cannot also have a text binding')
                                blocks(spec['blocks'],in_step,content_width,found,True)
                            else:text(spec,in_step,found)
                            if 'fill' in spec:color(spec['fill'])
                    color(block.get('border_color','CCCCCC'))
                    if not isinstance(block.get('borders',True),bool):raise ValueError('Table borders must be boolean')
                    if 'row_min_height_pt' in block:number(block['row_min_height_pt'],6,200)
                elif kind=='steps':
                    if in_step:raise ValueError('Nested steps are unsupported')
                    steps_nodes.append(block)
                    if not isinstance(block.get('page_break_between',False),bool):raise ValueError('Step page break must be boolean')
                    local=[];blocks(block.get('blocks'),True,available,local,in_table)
                    for required in ('screenshot','substeps','legend'):
                        if local.count(required)!=1:raise ValueError(f'Each step requires exactly one {required} node/binding')
                    for required in ('step.instruction','step.screenshot_note'):
                        if required not in local:raise ValueError(f'Each step requires a {required} binding')
                    if local.index('step.instruction')>local.index('substeps'):
                        raise ValueError('Parent instruction must precede child instructions; screenshot position remains configurable')
                    if any(field in FIELDS for field in local):raise ValueError('Global fields belong outside the repeated steps')
                elif kind in ('screenshot','substeps','legend'):
                    if not in_step:raise ValueError(f'{kind} belongs inside steps')
                    found.append(kind)
                    if block.get('style','Normal') not in names:raise ValueError('Unknown step style')
                    if kind=='screenshot' and profile['image_width_pt']>available+.1:raise ValueError('Screenshot exceeds its container width')
                    if kind=='screenshot' and block.get('align','center') not in ('left','center','right'):
                        raise ValueError('Screenshot alignment must be left, center or right')
                    if kind=='screenshot' and 'style' in block:
                        raise ValueError('Screenshot geometry uses align; apply text styles to adjacent paragraph/legend nodes')
                    if kind=='substeps' and block.get('numbering','decimal') not in ('decimal','none'):raise ValueError('Invalid substep numbering')
                elif kind!='page_break':raise ValueError('Unsupported layout block type')
        blocks(layout.get('blocks'))
        if profile.get('header'):image(dict(profile['header'],role='branding'),width)
    if len(steps_nodes)!=1:raise ValueError('Document requires exactly one repeated steps block')
    for field in ('question','description','summary','reference'):
        if field not in global_fields:raise ValueError(f'Document requires a {field} binding')
    footer=layout.get('footer',{})
    if not isinstance(footer,dict) or footer.get('align','center') not in ALIGN:raise ValueError('Invalid footer')
    if not isinstance(footer.get('text',''),str) or not isinstance(footer.get('page_number',True),bool):raise ValueError('Invalid footer')
    number(footer.get('size_pt',10),6,48);color(footer.get('color','000000'))
    for key in ('header_distance_pt','footer_distance_pt'):
        if key in layout:number(layout[key],0,144)
    watermark=layout.get('watermark')
    if watermark:
        if not isinstance(watermark,dict) or not isinstance(watermark.get('text'),str) or not watermark['text'].strip():raise ValueError('Invalid watermark text')
        color(watermark.get('color','DDDDDD'));number(watermark.get('opacity',.5),0,1)
        number(watermark.get('rotation',315),0,360);number(watermark.get('width_pt',490),12,2000);number(watermark.get('height_pt',110),12,500)
    return layout

def value(spec,plan,step=None,n=None):
    if 'text' in spec:return spec['text']
    if 'format' in spec:return spec['format'].replace('{number}',str(n)).replace('{instruction}',step['instruction'])
    field=spec['field']
    if field=='step.number':return spec.get('label','')+str(n)
    obj=step if field.startswith('step.') else plan
    keys=field.split('.')[1:] if field.startswith('step.') else field.split('.')
    for key in keys:obj=obj[key]
    text=', '.join(obj) if isinstance(obj,list) else str(obj)
    return spec.get('label','')+text

def configure_styles(doc,profile):
    layout=profile['layout']
    for name in sorted({'Normal','Title','Heading 1','Heading 2','Caption',*layout.get('styles',{})}):
        style=doc.styles[name] if name in doc.styles else doc.styles.add_style(name,WD_STYLE_TYPE.PARAGRAPH)
        conf=layout.get('styles',{}).get(name,{})
        font=conf.get('font',profile['font']);style.font.name=font
        fonts=style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):fonts.attrib.pop(qn('w:'+attr),None)
        for attr in ('ascii','hAnsi','eastAsia','cs'):fonts.set(qn('w:'+attr),font)
        style.font.size=Pt(conf.get('size_pt',profile['body_size_pt']))
        style.font.color.rgb=RGBColor.from_string(color(conf.get('color','000000')))
        for flag in ('bold','italic','underline'):setattr(style.font,flag,conf.get(flag,False))
        fmt=style.paragraph_format;fmt.space_before=Pt(conf.get('before_pt',0));fmt.space_after=Pt(conf.get('after_pt',5))
        fmt.line_spacing=conf.get('line_spacing',1.1);fmt.alignment=ALIGN[conf.get('align','left')]
        fmt.keep_with_next=conf.get('keep_with_next',False)
        for node in style.element.xpath('./w:pPr/w:pBdr'):node.getparent().remove(node)

def build_template(profile_path,output):
    profile=read(profile_path);layout=validate_profile(profile);doc=Document();s=doc.sections[0]
    s.page_width,s.page_height=[Pt(v) for v in profile['page_size_pt']]
    s.top_margin,s.bottom_margin,s.left_margin,s.right_margin=[Pt(v) for v in profile['margins_pt']]
    s.header_distance=Pt(layout.get('header_distance_pt',20));s.footer_distance=Pt(layout.get('footer_distance_pt',24))
    configure_styles(doc,profile)
    if profile.get('header'):
        header=profile['header'];s.header.paragraphs[0].alignment=ALIGN[header.get('align','left')]
        s.header.paragraphs[0].add_run().add_picture(io.BytesIO(asset_bytes(profile,header)),width=Pt(header['width_pt']))
    wm=layout.get('watermark')
    if wm:
        ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','v':'urn:schemas-microsoft-com:vml','o':'urn:schemas-microsoft-com:office:office'}
        pict=etree.Element('{'+ns['w']+'}pict',nsmap=ns)
        shape=etree.SubElement(pict,'{'+ns['v']+'}shape',id='FAQWatermark',type='#_x0000_t136',stroked='f',fillcolor='#'+color(wm.get('color','DDDDDD')))
        shape.set('style',f'position:absolute;width:{wm.get("width_pt",490)}pt;height:{wm.get("height_pt",110)}pt;rotation:{wm.get("rotation",315)};z-index:-251654144;mso-position-horizontal:center;mso-position-horizontal-relative:page;mso-position-vertical:center;mso-position-vertical-relative:page')
        etree.SubElement(shape,'{'+ns['v']+'}fill',opacity=str(wm.get('opacity',.5)))
        etree.SubElement(shape,'{'+ns['v']+'}textpath',style='font-family:'+profile['font']+';font-size:1pt',string=wm['text'])
        etree.SubElement(shape,'{'+ns['v']+'}path',textpathok='t')
        s.header.paragraphs[0].add_run()._r.append(pict)
    footer=layout.get('footer',{});p=s.footer.paragraphs[0];p.alignment=ALIGN[footer.get('align','center')]
    style=doc.styles['Footer'];style.font.name=profile['font'];style.font.size=Pt(footer.get('size_pt',10))
    style.font.color.rgb=RGBColor.from_string(color(footer.get('color','000000')))
    p.add_run(footer.get('text',''))
    if footer.get('page_number',True):
        field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');p._p.append(field)
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);doc.save(output)
    write(output.with_suffix('.json'),dict(layout_version=VERSION,profile_sha256=sha(profile_path),sample_sha256=sha(profile['sample']),template_sha256=sha(output)))
    return output

def paragraph(container):
    if hasattr(container,'_tc') and len(container.paragraphs)==1 and not container.paragraphs[0].text and not container.paragraphs[0].runs:return container.paragraphs[0]
    return container.add_paragraph()

def render_document(doc,profile,plan,annotations):
    assets=[];figures=[]
    def render(items,container=doc,step=None,item=None,n=None,path='body',available=None):
        for index,block in enumerate(items):
            key=f'{path}-{index}';kind=block['type']
            if kind=='paragraph':
                p=paragraph(container);p.style=block.get('style','Normal');p.add_run(value(block,plan,step,n))
            elif kind=='page_break':paragraph(container).add_run().add_break(WD_BREAK.PAGE)
            elif kind=='image':
                p=paragraph(container);p.alignment=ALIGN[block.get('align','left')];data=asset_bytes(profile,block)
                shape=p.add_run().add_picture(io.BytesIO(data),width=Pt(block['width_pt']));name='FAQLayout-'+key;shape._inline.docPr.set('name',name)
                assets.append(dict(name=name,sha256=hashlib.sha256(data).hexdigest()))
            elif kind=='steps':
                for number,(s,im) in enumerate(zip(plan['steps'],annotations['images']),1):
                    if number>1 and block.get('page_break_between',False):paragraph(container).add_run().add_break(WD_BREAK.PAGE)
                    if sha(im['path'])!=im['sha256']:raise ValueError('Source image changed')
                    if annotation_boxes(dict(step_id=s['id'],boxes=im['boxes']),s)!=im['boxes']:raise ValueError('Annotation numbering differs from declared substeps')
                    expected=[(b['sequence'],b['substep_id']) for b in im['boxes'] if 'sequence' in b]
                    if [(l['sequence'],l.get('substep_id')) for l in im.get('labels',[])]!=expected:raise ValueError('Stale substep labels')
                    render(block['blocks'],container,s,im,number,key+f'-step{number}',available)
            elif kind=='screenshot':
                figure_profile=dict(profile,_screenshot_align=block.get('align','center'))
                if available is not None:figure_profile['_container_width_pt']=available
                figures.append(add_screenshot(doc,paragraph(container),item,figure_profile))
            elif kind=='substeps':
                children=step.get('substeps',[])
                for number,child in enumerate(children,1):
                    prefix=f'{number}. ' if len(children)>=2 and block.get('numbering','decimal')=='decimal' else ''
                    p=paragraph(container);p.style=block.get('style','Normal');p.add_run(prefix+child['instruction'])
            elif kind=='legend':
                legend=annotation_legend(item['color'],plan.get('output_language','en'))
                if legend:
                    p=paragraph(container);p.style=block.get('style','Caption');p.add_run(legend)
            elif kind=='table':
                if hasattr(container,'_tc'):raise ValueError('Nested tables are not supported')
                tab=container.add_table(rows=len(block['rows']),cols=len(block['widths_pt']));tab.autofit=False
                for col,w in zip(tab.columns,block['widths_pt']):col.width=Pt(w)
                for row in tab.rows:
                    for cell,w in zip(row.cells,block['widths_pt']):cell.width=Pt(w)
                    if 'row_min_height_pt' in block:row.height=Pt(block['row_min_height_pt']);row.height_rule=WD_ROW_HEIGHT_RULE.AT_LEAST
                for r,c,rr,cc in block.get('merges',[]):tab.cell(r,c).merge(tab.cell(rr,cc))
                apply_table_properties(tab,block)
                for y,row in enumerate(block['rows']):
                    for x,spec in enumerate(row):
                        if spec is None:continue
                        cell=tab.cell(y,x);cell_width=block['widths_pt'][x]
                        apply_cell_properties(cell,spec,block)
                        for r,c,rr,cc in block.get('merges',[]):
                            if (y,x)==(r,c):cell_width=sum(block['widths_pt'][c:cc+1])
                        render(spec.get('blocks',[dict(spec,type='paragraph')]),cell,step,item,n,key+f'-r{y}c{x}',cell_content_width(block,cell_width))
                        if 'fill' in spec:
                            fill=OxmlElement('w:shd');fill.set(qn('w:fill'),color(spec['fill']));cell._tc.get_or_add_tcPr().append(fill)
    render(profile['layout']['blocks'])
    return assets,figures

def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def cache_store(profile_path,root,rationale):
    profile=read(profile_path);validate_profile(profile)
    if not isinstance(rationale,str) or not rationale.strip():raise ValueError('Record actual sample inspection before caching')
    stored=copy.deepcopy(profile);stored.pop('sample')
    record=dict(version=VERSION,sample_sha256=sha(profile['sample']),profile=stored,rationale=rationale);record['spec_sha256']=digest(record)
    path=Path(root)/record['sample_sha256']/f'layout-v{VERSION}.json'
    if not path.exists() or read(path)!=record:write(path,record)
    return path

def load_cached_profile(sample,root):
    """Validate a cache hit without writing a case or a profile."""
    path=Path(root)/sha(sample)/f'layout-v{VERSION}.json'
    try:record=read(path)
    except ValueError as error:raise ValueError('Invalid or stale cached layout specification') from error
    if not isinstance(record,dict):raise ValueError('Invalid or stale cached layout specification')
    claimed=record.pop('spec_sha256',None)
    if (type(record.get('version')) is not int or record['version']!=VERSION or record.get('sample_sha256')!=sha(sample)
            or digest(record)!=claimed or not isinstance(record.get('profile'),dict)):
        raise ValueError('Invalid or stale cached layout specification')
    profile=record['profile'];profile['sample']=Path(sample).as_posix();validate_profile(profile)
    return profile

def cache_load(sample,root,output):
    profile=load_cached_profile(sample,root)
    if not Path(output).exists() or read(output)!=profile:write(output,profile)
    return Path(output)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);sub=cli.add_subparsers(dest='command',required=True)
    save=sub.add_parser('store');save.add_argument('profile');save.add_argument('--cache',required=True);save.add_argument('--rationale',required=True)
    load=sub.add_parser('load');load.add_argument('sample');load.add_argument('--cache',required=True);load.add_argument('--output',required=True)
    args=cli.parse_args();print(cache_store(args.profile,args.cache,args.rationale) if args.command=='store' else cache_load(args.sample,args.cache,args.output))
