"""Explicit table properties shared by rendering, cache binding and validation."""
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

EDGES = ('top', 'left', 'bottom', 'right', 'insideH', 'insideV')
SIDES = ('top', 'bottom', 'left', 'right')
VERTICAL = {'top': WD_CELL_VERTICAL_ALIGNMENT.TOP,
            'center': WD_CELL_VERTICAL_ALIGNMENT.CENTER,
            'bottom': WD_CELL_VERTICAL_ALIGNMENT.BOTTOM}
OPTIONS = ('border_width_pt', 'outer_border_width_pt', 'indent_pt',
           'cell_margins_pt', 'cell_vertical_align')
STYLE_VERSION = 1


def table_blocks(blocks, step_count=1):
    for block in blocks:
        if block['type'] == 'table':
            yield block
        elif block['type'] == 'steps':
            for _ in range(step_count):
                yield from table_blocks(block['blocks'], step_count)


def has_table_properties(profile):
    for block in table_blocks(profile['layout']['blocks']):
        if any(key in block for key in OPTIONS):
            return True
        if any(cell and 'vertical_align' in cell for row in block['rows'] for cell in row):
            return True
    return False


def cell_content_width(block, width):
    if 'cell_margins_pt' not in block:
        return width - 12  # Preserve legacy screenshot container geometry.
    margins = block['cell_margins_pt']
    return width - margins.get('left', 5.4) - margins.get('right', 5.4)


def border_size(block, edge):
    width = block.get('border_width_pt', .5)
    if edge in ('top', 'left', 'bottom', 'right'):
        width = block.get('outer_border_width_pt', width)
    return round(width * 8)


def replace_property(parent, name):
    for previous in list(parent.findall(qn('w:' + name))):
        parent.remove(previous)
    element = OxmlElement('w:' + name)
    parent.append(element)
    return element


def apply_table_properties(table, block):
    properties = table._tbl.tblPr
    borders = replace_property(properties, 'tblBorders')
    for edge in EDGES:
        node = OxmlElement('w:' + edge)
        node.set(qn('w:val'), 'single' if block.get('borders', True) else 'nil')
        node.set(qn('w:sz'), str(border_size(block, edge)))
        node.set(qn('w:color'), block.get('border_color', 'CCCCCC').lstrip('#').upper())
        borders.append(node)
    if 'indent_pt' in block:
        indent = replace_property(properties, 'tblInd')
        indent.set(qn('w:w'), str(round(block['indent_pt'] * 20)))
        indent.set(qn('w:type'), 'dxa')
    if 'cell_margins_pt' in block:
        margins = replace_property(properties, 'tblCellMar')
        for side, value in block['cell_margins_pt'].items():
            node = OxmlElement('w:' + side)
            node.set(qn('w:w'), str(round(value * 20)))
            node.set(qn('w:type'), 'dxa')
            margins.append(node)


def apply_cell_properties(cell, spec, block):
    vertical = spec.get('vertical_align', block.get('cell_vertical_align'))
    if vertical is not None:
        cell.vertical_alignment = VERTICAL[vertical]


def table_style_errors(doc, profile, step_count):
    """Check explicit styling, including outputs built by an older renderer."""
    errors = []
    for index, (table, block) in enumerate(zip(doc.tables, table_blocks(profile['layout']['blocks'], step_count)), 1):
        if not any(key in block for key in OPTIONS) and not any(
                cell and 'vertical_align' in cell for row in block['rows'] for cell in row):
            continue
        properties = table._tbl.tblPr
        borders = properties.find(qn('w:tblBorders'))
        for edge in EDGES:
            node = borders.find(qn('w:' + edge)) if borders is not None else None
            expected = {'val': 'single' if block.get('borders', True) else 'nil',
                        'sz': str(border_size(block, edge)),
                        'color': block.get('border_color', 'CCCCCC').lstrip('#').upper()}
            if node is None or any(node.get(qn('w:' + key)) != value for key, value in expected.items()):
                errors.append(f'Table {index} {edge} border differs from the reviewed layout')
        if 'indent_pt' in block:
            node = properties.find(qn('w:tblInd'))
            if node is None or node.get(qn('w:w')) != str(round(block['indent_pt'] * 20)) or node.get(qn('w:type')) != 'dxa':
                errors.append(f'Table {index} indent differs from the reviewed layout')
        if 'cell_margins_pt' in block:
            margins = properties.find(qn('w:tblCellMar'))
            for side, value in block['cell_margins_pt'].items():
                node = margins.find(qn('w:' + side)) if margins is not None else None
                if node is None or node.get(qn('w:w')) != str(round(value * 20)) or node.get(qn('w:type')) != 'dxa':
                    errors.append(f'Table {index} {side} cell margin differs from the reviewed layout')
        for y, row in enumerate(block['rows']):
            for x, spec in enumerate(row):
                if spec is None:
                    continue
                vertical = spec.get('vertical_align', block.get('cell_vertical_align'))
                if vertical is not None and table.cell(y, x).vertical_alignment != VERTICAL[vertical]:
                    errors.append(f'Table {index} cell {y},{x} vertical alignment differs from the reviewed layout')
    return errors
