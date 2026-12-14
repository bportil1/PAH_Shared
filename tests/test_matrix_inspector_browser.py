"""Optional Chromium acceptance, inline local assets; no listening server or network."""
import json
from pathlib import Path
import shutil

import pytest

from pah_shared import matrix_column_profile


@pytest.fixture
def browser_page():
    playwright = pytest.importorskip('playwright.sync_api')
    executable = shutil.which('chromium') or shutil.which('chromium-browser')
    if not executable:
        pytest.skip('Installed Chromium required; no download attempted')
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable, headless=True,
                                     args=['--no-sandbox', '--disable-background-networking'])
        try:
            context = browser.new_context()
            context.route('**/*', lambda route: route.abort())
            yield context.new_page()
        finally:
            browser.close()


def mount(page, *, select=True):
    static = Path(__file__).resolve().parents[1] / 'src/pah_shared/static'
    s = json.loads((Path(__file__).parent / 'fixtures/table-view-v1.json').read_text())
    s['columns'][0].update(statistical_type='nominal', title='<b>Candidate</b>')
    s['columns'][1]['statistical_type'] = 'continuous'
    s['columns'][2]['statistical_type'] = 'nominal'
    s['capabilities']['select'] = select
    p = matrix_column_profile(s)
    page.set_content('<div id="editor"></div><div id="standalone"></div>')
    page.add_style_tag(content=(static / 'matrix.css').read_text())
    page.add_script_tag(type='module', content=(static / 'matrix_inspector.mjs').read_text() + '\n' +
                        (static / 'matrix_editor.mjs').read_text() + '\n' + f'const profile={json.dumps(p)};' + '''
window.proposals=[];window.saves=[];
window.editor=mountMatrixEditor(document.querySelector('#editor'), {
 loadPage:async()=>({page:1,page_count:1,first_row:1,columns:['Candidate','Wasserstein','Samples'],rows:[['Alpha','0.15','10']],valid_source_row_count:1}),
 saveDraft:async payload=>{saves.push(payload);return {changed_cells:payload.edits.length};},
 columnInspector:{mount:mountMatrixColumnInspector,profile,onApply:layout=>proposals.push(layout)}
});
window.standalone=mountMatrixColumnInspector(document.querySelector('#standalone'),profile);
''')
    page.wait_for_function('!!window.editor && !!window.standalone')
    return p


def test_group_sort_and_submit_without_saving(browser_page):
    page = browser_page
    p = mount(page)
    editor = page.locator('#editor')
    inspector = editor.locator('.matrix-column-inspector')
    inspector.get_by_label('Group proposed layout').select_option('statistical_type')
    assert page.evaluate('editor.columnInspector.getLayout().column_ids') == ['candidate','samples','distance']
    inspector.get_by_label('Inspection sort').select_option('unique')
    assert page.evaluate('editor.columnInspector.getLayout().column_ids') == ['candidate','samples','distance']
    inspector.get_by_label('Filter columns').select_option('missing')
    inspector.get_by_role('button',name='Deselect filtered').click()
    assert page.evaluate('editor.columnInspector.getLayout().column_ids') == ['candidate','samples']
    inspector.get_by_role('button',name='Use proposed column layout').click()
    assert page.evaluate('proposals') == [{'source':p['source'],'column_ids':['candidate','samples']}]
    assert page.evaluate('saves') == []
    assert editor.locator('#matrix-head th').all_text_contents() == ['#','Candidate','Wasserstein','Samples']
    inspector.get_by_label('Filter columns').select_option('all')
    inspector.get_by_role('button',name='<b>Candidate</b>',exact=True).click()
    assert inspector.locator('.matrix-inspector-details h4').inner_text() == '<b>Candidate</b>'
    assert inspector.locator('b').count() == 0
    assert page.evaluate('standalone.getLayout().column_ids') == ['candidate','distance','samples']
    # Keyboard actions on inspector buttons are not intercepted by the editor grid.
    inspector.get_by_role('button',name='Reset layout').focus()
    page.keyboard.press('Enter')
    assert page.evaluate('editor.columnInspector.getLayout().column_ids') == ['candidate','distance','samples']
    assert editor.locator('#matrix-body input').count() == 0
    editor.locator('#matrix-body td').first.dblclick()
    editor.locator('#matrix-body input').fill('Edited')
    editor.locator('#matrix-body input').press('Enter')
    editor.get_by_role('button',name='Save derived dataset').click()
    assert page.evaluate('saves') == [{'edits':[{'row':1,'column':0,'value':'Edited'}]}]


def test_readonly_inspection_and_selection_guard(browser_page):
    page = browser_page
    mount(page, select=False)
    inspector = page.locator('#editor .matrix-column-inspector')
    assert inspector.get_by_label('Group proposed layout').is_disabled()
    assert inspector.get_by_role('button',name='Select filtered',exact=True).is_disabled()
    assert inspector.get_by_role('button',name='Use proposed column layout').is_disabled()
    inspector.get_by_label('Filter columns').select_option('missing')
    inspector.get_by_role('button',name='Wasserstein').click()
    assert '1 (25.0%)' in inspector.locator('.matrix-inspector-details').inner_text()
    assert page.evaluate('proposals') == []


def test_manual_group_and_column_reordering(browser_page):
    page = browser_page
    mount(page)
    inspector = page.locator('#editor .matrix-column-inspector')
    inspector.get_by_label('Group proposed layout').select_option('statistical_type')
    inspector.get_by_label('Group to move').select_option('Statistical: continuous')
    inspector.get_by_role('button',name='Move group earlier').click()
    assert page.evaluate('editor.columnInspector.getLayout().column_ids') == ['distance','candidate','samples']
    inspector.get_by_label('Column to move').select_option('samples')
    inspector.get_by_role('button',name='Move column earlier').click()
    assert page.evaluate('editor.columnInspector.getLayout().column_ids') == ['distance','samples','candidate']
    inspector.get_by_role('button',name='Use proposed column layout').click()
    assert page.evaluate('proposals[0].column_ids') == ['distance','samples','candidate']
