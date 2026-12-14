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


def test_duration_requires_manual_columns_and_exposes_page_issues(browser_page):
    page=browser_page;s,before,exports=mount(page)
    start=page.get_by_label('Start column',exact=True)
    end=page.get_by_label('End column',exact=True)
    mode=page.get_by_label('Temporal format')
    policy=page.get_by_label('Negative interval policy')
    assert start.input_value()==end.input_value()==''
    assert policy.input_value()=='missing'
    assert policy.locator('option[value="next_day"]').count()==0
    page.get_by_label('New column title').fill('Elapsed')
    page.get_by_role('button',name='Preview operation').click()
    assert 'Choose distinct temporal columns' in page.locator('#matrix > [role=status]').inner_text()
    assert page.evaluate('workbench.getOperations()')==[]
    mode.select_option('time_of_day')
    policy.select_option('next_day')
    mode.select_option('timestamp')
    assert policy.input_value()=='missing' and start.input_value()==end.input_value()==''
    start.select_option('start');end.select_option('end')
    page.get_by_label('Duration units').select_option('milliseconds')
    page.get_by_role('button',name='Preview operation').click()
    page.wait_for_function('workbench.getOperations().length===1')
    assert 'duration:1' in page.evaluate('workbench.getLayout()')
    page.get_by_role('button',name='Next page').click()
    page.wait_for_function("document.querySelector('.matrix-pagination').innerText.includes('Page 2 of 2')")
    page.get_by_text('Interval diagnostics — Elapsed (milliseconds)',exact=True).click()
    diag=page.get_by_label('Transformation diagnostics')
    assert 'Counts cover all 4 rows' in diag.inner_text()
    assert 'Row 4: End precedes start' in diag.inner_text()
    assert diag.get_by_text('Row 4: End precedes start',exact=True).get_attribute('title')=='r4'
    page.locator('.matrix-grid tbody tr').first.locator('td').last.dblclick()
    assert 'read-only' in page.locator('#matrix > [role=status]').inner_text()
    assert page.get_by_label('Edit working cell').count()==0
    page.get_by_role('button',name='Finalize extraction').click()
    page.wait_for_function('!!workbench.getExport()')
    out=page.evaluate('workbench.getExport()')
    assert out['manifest']['provenance']['diagnostics'][0]['counts']['negative']==1
    assert out['manifest']['columns'][-1]['unit']=='milliseconds'
    assert s==before
    page.get_by_role('button',name='Reset working matrix').click()
    page.wait_for_function('workbench.getOperations().length===0')
    assert start.input_value()==end.input_value()==''


def test_type_controls_pending_layout_and_blur_compatibility(browser_page):
    page=browser_page;s,before,exports=mount(page)
    # Existing declarations are shown on target changes; no stale choice.
    page.get_by_label('Operation',exact=True).select_option('declare_type')
    target=page.get_by_label('Target column'); semantic=page.get_by_label('Statistical type',exact=True)
    target.select_option('start'); assert semantic.input_value()=='timestamp'
    target.select_option('candidate'); assert semantic.input_value()=='unspecified'
    semantic.select_option('continuous')
    # Propose a different order without applying it.
    page.get_by_label('Select Start (start)',exact=True).uncheck()
    page.get_by_label('Column to move').select_option('samples')
    page.get_by_role('button',name='Move column earlier').click()
    original=page.evaluate('workbench.getLayout()')
    page.get_by_role('button',name='Preview operation').click()
    page.wait_for_function('workbench.getOperations().length===1')
    assert semantic.input_value()=='continuous'
    assert not page.get_by_label('Select Start (start)',exact=True).is_checked()
    assert page.evaluate('workbench.getLayout()')==original
    page.get_by_role('button',name='Use proposed column layout').click()
    assert page.evaluate('workbench.getLayout()')==['candidate','samples','distance','end']
    first=page.locator('.matrix-grid tbody td').first
    first.dblclick(); page.get_by_label('Edit working cell').fill('1.25')
    # Moving focus outside the grid commits, matching the old editor.
    page.get_by_label('Edit working cell').evaluate('e=>e.blur()')
    page.wait_for_function('workbench.getOperations().length===2')
    assert first.inner_text()=='1.25'
    first.dblclick(); page.get_by_label('Edit working cell').fill('discard me')
    page.get_by_label('Edit working cell').press('Escape')
    assert first.inner_text()=='1.25'
    assert page.evaluate('workbench.getOperations().length')==2
    page.get_by_role('button',name='Finalize extraction').click()
    page.wait_for_function('!!workbench.getExport()')
    assert exports[-1]['column_ids']==['candidate','samples','distance','end']
    assert s==before


def test_invalid_blur_and_failed_owner_edit_do_not_advance_selection(browser_page):
    page=browser_page;s,before,exports=mount(page)
    numeric=page.locator('.matrix-grid tbody td').nth(1)
    numeric.dblclick(); field=page.get_by_label('Edit working cell'); field.fill('invalid')
    field.evaluate('e=>e.blur()')
    assert field.get_attribute('aria-invalid')=='true'
    assert page.evaluate('workbench.getOperations().length')==0
    field.press('Escape')
    assert numeric.inner_text()=='0.15'
    # Duration inputs are protected by authoritative replay after derivation.
    page.get_by_label('Start column',exact=True).select_option('start')
    page.get_by_label('End column',exact=True).select_option('end')
    page.get_by_label('New column title').fill('Elapsed')
    page.get_by_role('button',name='Preview operation').click()
    page.wait_for_function('workbench.getOperations().length===1')
    start=page.locator('.matrix-grid tbody td').nth(3)
    start.dblclick(); field=page.get_by_label('Edit working cell'); field.fill('2026-12-09T08:00:01Z'); field.press('Enter')
    page.wait_for_function("document.querySelector('#matrix > [role=status]').innerText.includes('duration inputs')")
    assert start.get_attribute('aria-selected')=='true'
    assert start.inner_text()=='2026-12-09T08:00:00Z'
    assert page.evaluate('workbench.getOperations().length')==1
    assert s==before


def test_download_names_and_manifest_binding(browser_page, tmp_path):
    import hashlib
    page = browser_page
    s, before, exports = mount(page)
    for fmt in ('csv', 'tsv'):
        page.get_by_label('Export format', exact=True).select_option(fmt)
        page.get_by_role('button', name='Finalize extraction').click()
        with page.expect_download() as item:
            page.get_by_role('button', name=f'Download {fmt.upper()}', exact=True).click()
        table = item.value
        assert table.suggested_filename == f'matrix.{fmt}'
        path = tmp_path / table.suggested_filename
        table.save_as(path)
        with page.expect_download() as item:
            page.get_by_role('button', name='Download matrix manifest JSON', exact=True).click()
        companion = item.value
        assert companion.suggested_filename == f'{path.name}.matrix.json'
        sidecar = tmp_path / companion.suggested_filename
        companion.save_as(sidecar)
        manifest = json.loads(sidecar.read_text(encoding='utf-8'))
        assert manifest['format'] == fmt
        assert manifest['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert s == before and len(exports) == 2
