"""Optional local Chromium acceptance. No external downloads or browser install."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import threading
import xml.etree.ElementTree as ET

import pytest


@pytest.fixture
def local_browser(tmp_path):
    playwright = pytest.importorskip('playwright.sync_api')
    executable = shutil.which('chromium') or shutil.which('chromium-browser')
    if not executable:
        pytest.skip('Installed Chromium required; no downloads attempted')
    static = Path(__file__).resolve().parents[1] / 'src/pah_shared/static'
    for name in ('interactive_graph_view.mjs', 'interactive_graph_view.css'):
        shutil.copyfile(static / name, tmp_path / name)
    (tmp_path / 'index.html').write_text('''<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="./interactive_graph_view.css"><div id="root"></div>
<script type="module">
import {mountInteractiveGraphWorkbench,exportInteractiveGraphSVG} from './interactive_graph_view.mjs';
const input={schema:'pah-shared.graph-view@1',view_id:'browser-test',source_revision:'rev1',graph_role:'test',title:'<script>unsafe</script>',
nodes:Array.from({length:510},(_,i)=>({id:`n${i}`,group:'group',label:`Node ${i}`})),edges:[{id:'edge',source:'n0',target:'n1',directed:true}],
display:{layout:'layers',coverage:{scope:'exhaustive',total_nodes:510,total_edges:1}}};
window.input=input;window.selections=[];window.errors=[];window.frames=[];
window.exportSVG=()=>exportInteractiveGraphSVG(window.workbench.viewer);
window.mount=(opts={})=>window.workbench=mountInteractiveGraphWorkbench(document.querySelector('#root'),input,{onSelect:e=>selections.push(e),onViewportChange:e=>frames.push(e),onError:e=>errors.push(e.message),...opts});
window.mount();</script>''', encoding='utf-8')
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(tmp_path)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=executable, headless=True, args=['--no-sandbox','--disable-background-networking'])
            try:
                context = browser.new_context(accept_downloads=True)
                context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(origin + '/') else route.abort())
                page = context.new_page()
                page.goto(origin + '/index.html')
                page.wait_for_function('!!window.workbench')
                yield page
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_controls_and_explicit_export_scopes(local_browser):
    page = local_browser
    assert 'collapsed' in page.locator('.pah-ig-status').inner_text()
    page.evaluate("workbench.viewer.select('node','n509',{recenter:true})")
    assert page.locator('[data-node-id="n509"]').count() == 1
    assert page.get_by_role('button', name='Previous page').is_enabled()
    assert 'page 43/43' in page.locator('.pah-ig-status').inner_text()
    old_zoom = page.evaluate('workbench.viewer.camera.zoom')
    page.get_by_role('button', name='Zoom in').click()
    assert page.evaluate('workbench.viewer.camera.zoom') > old_zoom
    page.get_by_role('button', name='Previous page').click()
    assert 'page 42/43' in page.locator('.pah-ig-status').inner_text()
    # XML must parse, scope must be honest, owner text must never become markup.
    svg = ET.fromstring(page.evaluate('exportSVG()'))
    ns = {'s': 'http://www.w3.org/2000/svg'}
    desc = json.loads(svg.find('s:desc', ns).text)
    assert desc['export_scope'] == 'current_viewport'
    assert desc['coverage']['scope'] == 'page'
    assert desc['coverage']['total_nodes'] == 510
    assert not svg.findall('.//s:script', ns)
    assert 'Viewport' in svg.find('s:text', ns).text
    with page.expect_download() as info:
        page.get_by_role('button', name='Export supplied graph JSON').click()
    exported = json.loads(Path(info.value.path()).read_text())
    assert len(exported['nodes']) == 510
    assert exported['display']['coverage']['scope'] == 'exhaustive'
    with page.expect_download() as info:
        page.get_by_role('button', name='Export viewport SVG').click()
    assert ET.parse(info.value.path()).getroot().tag.endswith('svg')
    page.get_by_role('button', name='Fullscreen', exact=True).click()
    page.wait_for_function('document.fullscreenElement===workbench.shell')
    assert page.get_by_role('button', name='Open new window').is_disabled()
    page.get_by_role('button', name='Exit fullscreen').click()
    page.wait_for_function('!document.fullscreenElement')


def test_detached_same_live_view_and_restore(local_browser):
    page = local_browser
    page.evaluate("workbench.viewer.select('node','n509',{recenter:true})")
    camera = page.evaluate('workbench.viewer.camera')
    with page.expect_popup() as info:
        page.get_by_role('button', name='Open new window').click()
    popup = info.value
    popup.get_by_role('button', name='Return to page').wait_for()
    assert popup.locator('[data-node-id="n509"]').count() == 1
    assert page.evaluate('workbench.viewer.camera') == camera
    assert page.locator('#root > section').count() == 0
    popup.get_by_role('button', name='Zoom in').click()
    assert page.evaluate('workbench.viewer.camera.zoom') > camera['zoom']
    popup.get_by_role('button', name='Return to page').click()
    page.locator('#root > section').wait_for()
    assert page.evaluate('workbench.viewer.selection.id') == 'n509'
    with page.expect_popup() as info:
        page.get_by_role('button', name='Open new window').click()
    popup = info.value
    popup.close()
    page.locator('#root > section').wait_for()
    page.evaluate('workbench.destroy(); mount({allowExport:false,allowDetach:false})')
    assert page.get_by_role('button', name='Open new window').count() == 0
    assert page.get_by_role('button', name='Export viewport SVG').count() == 0
    page.evaluate('workbench.destroy()')
    assert page.locator('#root > section').count() == 0


def test_complete_supplied_svg_and_viewport_png(local_browser):
    import struct

    page = local_browser
    page.evaluate("workbench.viewer.select('node','n509',{recenter:true})")
    before = page.evaluate('({camera:workbench.viewer.camera,coverage:workbench.viewer.coverage,selection:workbench.viewer.selection})')
    with page.expect_download() as info:
        page.get_by_role('button', name='Export supplied graph SVG').click()
    svg = ET.parse(info.value.path()).getroot()
    ns = {'s': 'http://www.w3.org/2000/svg'}
    desc = json.loads(svg.find('s:desc', ns).text)
    assert desc['export_scope'] == 'supplied_graph'
    assert desc['coverage']['scope'] == 'exhaustive'
    assert desc['supplied_nodes'] == 510
    assert len(svg.findall('.//s:g[@data-node-id]', ns)) == 510
    assert len(svg.findall('.//s:g[@data-edge-id]', ns)) == 1
    assert svg.find('.//s:g[@data-node-id="n509"]', ns) is not None
    assert not svg.findall('.//s:script', ns)
    with page.expect_download() as info:
        page.get_by_role('button', name='Export viewport PNG').click()
    png = Path(info.value.path()).read_bytes()
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    assert png[12:16] == b'IHDR'
    assert struct.unpack('>II', png[16:24]) == (1000, 628)
    assert page.evaluate('({camera:workbench.viewer.camera,coverage:workbench.viewer.coverage,selection:workbench.viewer.selection})') == before
    assert page.evaluate('errors') == []
    assert page.get_by_role('button', name='Cancel export').is_disabled()


def test_supplied_svg_cancellation_and_export_policy(local_browser):
    page = local_browser
    result = page.evaluate('''async()=>{
      const {exportSuppliedGraphSVG}=await import('./interactive_graph_view.mjs');
      const controller=new AbortController();let progress=[];
      try {await exportSuppliedGraphSVG(workbench.viewer.snapshot(),{
        document,signal:controller.signal,batchSize:10,
        onProgress:p=>{progress.push(p.completed);if(p.completed===1)controller.abort();}
      });return {success:true};}
      catch(error){return {name:error.name,progress};}
    }''')
    assert result == {'name': 'AbortError', 'progress': [0, 1]}
    page.evaluate('workbench.destroy(); mount({allowExport:false,allowDetach:false})')
    for label in ('Export supplied graph SVG', 'Export viewport PNG', 'Cancel export'):
        assert page.get_by_role('button', name=label).count() == 0


def test_progressive_viewport_live_coverage_selection_and_partial_export(local_browser):
    page = local_browser
    # Keep the scheduling deterministic while exercising actual SVG DOM and
    # serialization. A manually stepped requestAnimationFrame simulates an
    # in-flight progressive frame without depending on wall-clock timing.
    page.evaluate('''()=>{
      workbench.destroy();
      window.nativeGraphRAF=window.requestAnimationFrame;window.nativeGraphCancelRAF=window.cancelAnimationFrame;
      window.pendingGraphFrames=new Map();let id=0;
      window.requestAnimationFrame=fn=>{pendingGraphFrames.set(++id,fn);return id;};
      window.cancelAnimationFrame=id=>pendingGraphFrames.delete(id);
      window.advanceGraphFrame=()=>{const callbacks=[...pendingGraphFrames.values()];pendingGraphFrames.clear();callbacks.forEach(fn=>fn());};
      mount({renderMode:'viewport',renderBatchSize:50,viewportOverscan:0});
    }''')
    assert page.locator('.pah-interactive-graph').get_attribute('aria-busy') == 'true'
    assert 'Rendering 0/511' in page.locator('.pah-ig-status').inner_text()
    page.evaluate('advanceGraphFrame()')
    assert page.locator('[data-node-id]').count() == 50
    svg = ET.fromstring(page.evaluate('exportSVG()'))
    ns = {'s': 'http://www.w3.org/2000/svg'}
    desc = json.loads(svg.find('s:desc', ns).text)
    assert desc['coverage']['rendering'] is True
    assert desc['coverage']['rendered_nodes'] == 50
    assert desc['coverage']['target_nodes'] == 510
    assert desc['coverage']['source_scope'] == 'exhaustive'
    assert len(svg.findall('.//s:g[@data-node-id]', ns)) == 50
    assert 'incomplete' in ''.join(svg.itertext())
    page.evaluate('while(pendingGraphFrames.size)advanceGraphFrame()')
    assert page.locator('[data-node-id]').count() == 510
    assert page.locator('.pah-interactive-graph').get_attribute('aria-busy') == 'false'
    assert 'Ready 511/511' in page.locator('.pah-ig-status').inner_text()
    page.evaluate("workbench.viewer.zoom(200);workbench.viewer.select('node','n509');while(pendingGraphFrames.size)advanceGraphFrame()")
    assert page.locator('[data-node-id="n509"]').count() == 1
    assert page.locator('[data-node-id]').count() < 510
    assert page.locator('[data-node-id="n509"]').get_attribute('class').endswith('is-selected')
    assert page.evaluate('workbench.viewer.snapshot().nodes.length') == 510
    page.evaluate('window.requestAnimationFrame=nativeGraphRAF;window.cancelAnimationFrame=nativeGraphCancelRAF')
    page.get_by_role('button', name='Progressive viewport').click()
    assert page.evaluate('workbench.viewer.renderMode') == 'paged'
    assert page.evaluate('workbench.viewer.selection.id') == 'n509'
    assert page.locator('[data-node-id="n509"]').count() == 1
    assert page.evaluate('pendingGraphFrames.size') == 0


def test_progressive_native_frames_and_detach_restore(local_browser):
    page = local_browser
    page.evaluate('workbench.destroy();mount({renderMode:"viewport",renderBatchSize:5})')
    page.wait_for_function('!workbench.viewer.coverage.rendering')
    assert page.locator('[data-node-id]').count() == 510
    page.evaluate("workbench.viewer.zoom(50);workbench.viewer.select('node','n509')")
    page.wait_for_function('!workbench.viewer.coverage.rendering')
    before = page.evaluate('workbench.viewer.camera')
    with page.expect_popup() as info:
        page.get_by_role('button', name='Open new window').click()
    popup = info.value
    popup.get_by_role('button', name='Return to page').wait_for()
    popup.locator('[data-node-id="n509"]').wait_for(state='attached')
    assert page.evaluate('workbench.viewer.camera') == before
    popup.get_by_role('button', name='Fit').click()
    popup.get_by_role('button', name='Return to page').click()
    page.wait_for_function('!workbench.viewer.coverage.rendering')
    assert page.locator('[data-node-id]').count() == 510
    assert page.evaluate('workbench.viewer.selection.id') == 'n509'
    assert page.evaluate('errors') == []


def test_ui12f03_owner_presentation_annotations(local_browser):
    page = local_browser
    page.evaluate('''()=>{
      workbench.destroy();input.nodes=[{id:'n0',group:'top',label:'Root',presentation:{value_text:'0.0000',fill:'#e8f0ff',stroke:'#446a9b'}},
        {id:'n1',group:'bottom',label:'Leaf',presentation:{value_text:'—'}}];
      input.edges[0].presentation={annotation:'-0.1250',stroke:'#c46b43',dashed:true};
      input.display.group_order=['top','bottom'];input.display.coverage.total_nodes=2;
      mount({edgeAnnotations:true});
    }''')
    label = page.locator('[data-edge-id="edge"] .pah-ig-edge-annotation')
    assert label.is_visible() and label.inner_text() == '-0.1250'
    assert page.locator('[data-node-id="n0"] .pah-ig-node-bg').evaluate('(e)=>getComputedStyle(e).fill') == 'rgb(232, 240, 255)'
    assert page.locator('[data-edge-id="edge"] .pah-ig-edge-line').evaluate('(e)=>getComputedStyle(e).stroke') == 'rgb(196, 107, 67)'
    page.evaluate('workbench.viewer.setEdgeAnnotations(false)')
    assert not label.is_visible()
    page.evaluate('workbench.viewer.setEdgeAnnotations(true)')
    assert label.is_visible()
    with page.expect_download() as info:
        page.get_by_role('button', name='Export supplied graph SVG').click()
    root = ET.parse(info.value.path()).getroot()
    ns = {'s': 'http://www.w3.org/2000/svg'}
    assert root.find('.//s:text[@class="pah-ig-edge-annotation"]', ns).text == '-0.1250'


def test_ui12f04_annotation_control_and_detached_state(local_browser):
    page = local_browser
    page.evaluate('workbench.destroy(); mount({showEdgeAnnotationControl:true})')
    annotation = page.get_by_role('button', name='Edge annotations', exact=True)
    annotation.click()
    assert annotation.get_attribute('aria-pressed') == 'true'
    assert page.evaluate('frames.at(-1).edge_annotations') is True
    page.evaluate("workbench.viewer.select('node','n509',{recenter:true})")
    with page.expect_popup() as info:
        page.get_by_role('button', name='Open new window').click()
    popup = info.value
    popup.get_by_role('button', name='Return to page').wait_for()
    popup.get_by_role('button', name='Edge annotations', exact=True).click()
    assert page.evaluate('frames.at(-1).edge_annotations') is False
    popup.get_by_role('button', name='Return to page').click()
    assert annotation.get_attribute('aria-pressed') == 'false'
    assert page.evaluate('workbench.viewer.selection.id') == 'n509'
    page.get_by_role('button', name='Overview', exact=True).click()
    assert page.evaluate('frames.at(-1).selection') is None
