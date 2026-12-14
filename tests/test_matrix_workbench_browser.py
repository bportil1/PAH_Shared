"""Real Chromium with local Python callbacks; no network or server."""
import copy
import csv
from io import StringIO
from pathlib import Path
import json

from pah_shared import matrix_workbench_preview, matrix_workbench_export
from test_matrix_transform import fixture
from test_matrix_inspector_browser import browser_page


def mount(page):
    s=fixture();before=copy.deepcopy(s); exports=[]
    page.expose_function('ownerPreview',lambda r:matrix_workbench_preview(s,r))
    def final(r):
        exports.append(r)
        return matrix_workbench_export(s,r)
    page.expose_function('ownerFinalize',final)
    static=Path(__file__).resolve().parents[1]/'src/pah_shared/static'
    code=(static/'matrix_inspector.mjs').read_text()+'\n'+(static/'matrix_workbench.mjs').read_text().replace("import {mountMatrixColumnInspector, validateMatrixColumnProfile} from './matrix_inspector.mjs';",'').replace("import {parseMatrixTSV, formatMatrixTSV} from './matrix_editor.mjs';",'')+'\n'+(static/'matrix_editor.mjs').read_text()
    page.set_content('<div id="matrix"></div>')
    page.add_style_tag(content=(static/'matrix.css').read_text())
    page.add_script_tag(type='module',content=code+'\n'+f'const source={json.dumps(s["source"])};'+'''window.workbench=mountMatrixEditor(document.querySelector('#matrix'),{workingMatrix:{mount:mountMatrixWorkbench,options:{source,preview:ownerPreview,finalize:ownerFinalize,pageSize:2}}});''')
    page.wait_for_function('window.workbench?.getLayout().length>0',timeout=5000)
    return s,before,exports


def test_duration_group_edit_and_export(browser_page):
    page=browser_page;s,before,exports=mount(page)
    page.get_by_label('Start column',exact=True).select_option('start');page.get_by_label('End column',exact=True).select_option('end')
    page.get_by_label('New column title').fill('Elapsed')
    page.get_by_role('button',name='Preview operation').click()
    page.wait_for_function('workbench.getOperations().length===1')
    assert 'Elapsed' in page.get_by_role('table',name='Working matrix values').inner_text()
    assert '15.25' in page.get_by_role('table',name='Working matrix values').inner_text()
    page.get_by_label('Inspection sort').select_option('name')
    page.get_by_role('button',name='Use inspection sort as order').click()
    page.get_by_label('Select Start (start)',exact=True).uncheck()
    page.get_by_label('Select End (end)',exact=True).uncheck()
    page.get_by_role('button',name='Use proposed column layout').click()
    assert page.evaluate('workbench.getLayout()')==['candidate','duration:1','samples','distance']
    page.get_by_role('button',name='Next page').click()
    page.wait_for_function("document.querySelector('.matrix-pagination').innerText.includes('Page 2 of 2')")
    page.get_by_label('Operation',exact=True).select_option('set_cells')
    page.get_by_label('Target column').select_option('candidate')
    page.get_by_label('Row ID').select_option('r3')
    page.get_by_label('Cell value').fill('changed')
    page.get_by_role('button',name='Preview operation').click()
    page.wait_for_function('workbench.getOperations().length===2')
    assert 'changed' in page.get_by_role('table',name='Working matrix values').inner_text()
    assert page.evaluate('workbench.getLayout()')==['candidate','duration:1','samples','distance']
    page.get_by_role('button',name='Finalize extraction').click()
    page.wait_for_function('!!workbench.getExport()')
    result=page.evaluate('workbench.getExport()')
    assert list(csv.reader(StringIO(result['text'])))==[['Candidate','Elapsed','Samples','Wasserstein'],['Alpha','15.25','10','0.15'],['Beta','60.0','20','0.09'],['changed','2.0','30',''],['Delta','','40','0.13']]
    assert len(exports)==1 and exports[0]['row_ids'] is None and s==before
    page.get_by_role('button',name='Undo last operation').click()
    page.wait_for_function('workbench.getOperations().length===1')
    assert page.evaluate('workbench.getExport()') is None


def test_rejected_operation_keeps_last_valid_preview(browser_page):
    page=browser_page;s,before,exports=mount(page)
    page.get_by_label('Start column',exact=True).select_option('start');page.get_by_label('End column',exact=True).select_option('end')
    page.get_by_label('New column title').fill('Candidate')
    page.get_by_role('button',name='Preview operation').click()
    page.wait_for_function("document.querySelector('#matrix > [role=status]').innerText.includes('already exists')")
    assert page.evaluate('workbench.getOperations()')==[]
    assert s==before and not exports


def test_grid_range_edit_undo_redo_and_invalid_paste(browser_page):
    page = browser_page
    s, before, exports = mount(page)
    cells = page.locator('.matrix-grid tbody td')
    first = cells.first
    first.dblclick()
    edit = page.get_by_label('Edit working cell')
    edit.fill('New name')
    edit.press('Enter')
    page.wait_for_function('workbench.getOperations().length===1')
    assert cells.first.inner_text() == 'New name'
    # Reopening a cell without altering it is not a transformation.
    first.dblclick()
    page.get_by_label('Edit working cell').press('Enter')
    assert page.evaluate('workbench.getOperations().length') == 1
    first.click()
    first.press('Shift+ArrowDown')
    assert page.locator('.matrix-grid td.matrix-selected').count() == 2
    assert page.evaluate('''() => {const data=new DataTransfer();document.activeElement.dispatchEvent(new ClipboardEvent('copy',{clipboardData:data,bubbles:true,cancelable:true}));return data.getData('text/plain')}''') == 'New name\r\nBeta'
    first.click()
    def paste(text):
        page.evaluate('''text=>{const data=new DataTransfer();data.setData('text/plain',text);document.activeElement.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true,cancelable:true}));}''', text)
    paste('A\t0.75\nB\t0.5')
    page.wait_for_function('workbench.getOperations().length===2')
    assert cells.first.inner_text() == 'A'
    assert cells.nth(1).inner_text() == '0.75'
    first.click()
    paste('ignored\tbad-number')
    assert 'finite numeric' in page.locator('#matrix > [role=status]').inner_text()
    assert page.evaluate('workbench.getOperations().length') == 2
    paste('a\nb\nc')
    assert 'exceeds the displayed page' in page.locator('#matrix > [role=status]').inner_text()
    page.get_by_role('button',name='Undo last operation').click()
    page.wait_for_function('workbench.getOperations().length===1')
    assert cells.first.inner_text() == 'New name'
    page.get_by_role('button',name='Redo operation').click()
    page.wait_for_function('workbench.getOperations().length===2')
    assert cells.first.inner_text() == 'A'
    first.click()
    page.get_by_role('button',name='Set selected cells to null').click()
    page.wait_for_function('workbench.getOperations().length===3')
    assert cells.first.get_attribute('title') == 'Explicit null'
    first.dblclick()
    page.get_by_label('Edit working cell').press('Enter')
    assert page.evaluate('workbench.getOperations().length') == 3
    assert cells.first.get_attribute('title') == 'Explicit null'
    page.get_by_role('button',name='Finalize extraction').click()
    page.wait_for_function('!!workbench.getExport()')
    assert exports[-1]['operations'][-1]['edits'][0]['value'] is None
    assert s == before
