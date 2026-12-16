"""Exercise the same shared rail with two unrelated configurations, offline."""
import shutil

import pytest

from pah_shared import static_asset


def test_two_labs_and_controller_lifecycle():
    pw = pytest.importorskip('playwright.sync_api')
    executable = shutil.which('chromium') or shutil.which('chromium-browser')
    if not executable:
        pytest.skip('Local Chromium required; no download attempted')
    with pw.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, headless=True,
                                             args=['--no-sandbox', '--disable-background-networking'])
        try:
            page = browser.new_page(viewport={'width':1400,'height':900})
            page.route('**/*', lambda route: route.abort())
            page.set_content('''<main class="lab-mode" style="--lab-layout-height:350px"><aside id="a"></aside><section>Native A</section></main>
                              <main class="lab-mode" style="--lab-layout-height:350px"><aside id="b"></aside><section>Native B</section></main>''')
            page.add_style_tag(content=static_asset('lab_workflow_rail.css').read_text())
            page.add_script_tag(type='module', content=static_asset('lab_workflow_rail.mjs').read_text() + '''
              window.events=[];
              window.stepsA=[{id:'a1',label:'Source <img src=x>',provider:'Parser',status:'Complete',indicator:'complete',complete:true},
                {id:'a2',label:'Inspect',provider:'Model',status:'Select model',indicator:null}];
              window.stepsB=[{id:'b1',label:'ML_Lab',provider:'ML',status:'Ready',indicator:'ready'},
                {id:'b2',label:'NLP_Lab',provider:'NLP',status:'Unavailable',indicator:'missing_provider'}];
              window.aRail=mountLabWorkflowRail(document.querySelector('#a'),{heading:'Lab A',onSelect:id=>{
                  events.push(['a',id]);aRail.render({steps:stepsA,selectedId:id,recommendedId:'a2'});
                },onRefresh:()=>events.push(['refresh']),onCollapse:flag=>events.push(['collapse',flag])});
              window.bRail=mountLabWorkflowRail(document.querySelector('#b'),{heading:'Lab B',onSelect:id=>events.push(['b',id])});
              aRail.render({steps:stepsA,selectedId:'a1',recommendedId:'a2'});
              bRail.render({steps:stepsB,selectedId:'b1'});
              window.remount=()=>{bRail.destroy();window.bRail=mountLabWorkflowRail(document.querySelector('#b'),{onSelect:id=>events.push(['remount',id])});bRail.render({steps:stepsB});};
            ''')
            page.wait_for_function('!!window.aRail && !!window.bRail')
            a, b = page.locator('#a'), page.locator('#b')
            assert a.locator('.lab-workflow-summary').inner_text() == '1/2 complete · Next: Inspect'
            assert b.locator('.lab-workflow-summary').inner_text() == '0/2 complete'
            assert a.locator('img').count() == 0
            assert '<img src=x>' in a.locator('.lab-step-copy').first.inner_text()
            assert a.locator('[aria-current=step]').get_attribute('data-step-id') == 'a1'
            a.locator('[data-step-id=a2]').click()
            assert a.locator('[aria-current=step]').get_attribute('data-step-id') == 'a2'
            assert a.locator('[data-step-id=a2]').evaluate('(node)=>node===document.activeElement')
            assert b.locator('[aria-current=step]').get_attribute('data-step-id') == 'b1'
            a.get_by_role('button',name='Refresh Status').click()
            a.get_by_role('button',name='Collapse workflow rail').click()
            assert a.get_by_role('button',name='Expand workflow rail').get_attribute('aria-expanded') == 'false'
            assert not a.locator('.lab-step-copy').first.is_visible()
            assert b.locator('.lab-step-copy').first.is_visible()
            assert a.evaluate('(node)=>getComputedStyle(node.parentElement).gridTemplateColumns').startswith('56px ')
            a.locator('[data-step-id=a1]').click()
            a.get_by_role('button',name='Expand workflow rail').click()
            assert a.locator('.lab-step-copy').first.is_visible()
            # Repeated renders never multiply callbacks. Duplicate IDs are rejected
            # before changing the previous successful display.
            page.evaluate('''()=>{for(let i=0;i<10;i++)aRail.render({steps:stepsA});
              try{aRail.render({steps:[stepsA[0],stepsA[0]]});throw Error('accepted duplicate');}catch(e){if(!e.message.includes('unique'))throw e;}}''')
            a.locator('[data-step-id=a2]').click()
            b.locator('[data-step-id=b2]').click()
            page.evaluate('remount()')
            b.locator('[data-step-id=b1]').click()
            assert page.evaluate('events') == [['a','a2'],['refresh'],['collapse',True],['a','a1'],['collapse',False],['a','a2'],['b','b2'],['remount','b1']]
            page.set_viewport_size({'width':700,'height':900})
            a.get_by_role('button',name='Collapse workflow rail').click()
            assert len(a.evaluate('(node)=>getComputedStyle(node.parentElement).gridTemplateColumns').split()) == 1
        finally:
            browser.close()
