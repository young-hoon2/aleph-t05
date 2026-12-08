"""Fixed TEST-01–10 browser checks. Run: python test_csv.py --browser chrome.
Use --browser chromium for the local Chromium equivalent; results identify the browser.
Requires Python 3 and Playwright. Uses temporary copies, never edits archived source.
"""
import argparse, csv, functools, http.server, io, json, pathlib, tempfile, threading, time
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent
FIELDS = ['record_date','normalized_value','unit','source_name','source_url','source_time','fetched_at','record_timezone']
ORIGINAL = json.loads((ROOT/'live-records.json').read_text(encoding='utf-8'))
assert len(ORIGINAL['records']) == 2

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def run(browser_name):
    results=[]
    with tempfile.TemporaryDirectory(prefix='t05-fixed-tests-') as tmp:
        root=pathlib.Path(tmp)
        for name,records in [('two',ORIGINAL['records']),('zero',[]),('one',ORIGINAL['records'][:1])]:
            folder=root/name; folder.mkdir()
            (folder/'index.html').write_bytes((ROOT/'index.html').read_bytes())
            (folder/'live-records.json').write_text(json.dumps({'schema_version':1,'records':records},ensure_ascii=False),encoding='utf-8')
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=tmp))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(channel='chrome' if browser_name=='chrome' else None,**({'executable_path':'/usr/bin/chromium'} if browser_name=='chromium' and pathlib.Path('/usr/bin/chromium').exists() else {}),headless=True,args=['--no-sandbox'])
                print(f'Browser: {browser_name} {browser.version}; HTTP local; original public archive or separate zero/one copy.')
                def download(page):
                    with page.expect_download(timeout=5000) as info: page.locator('#exportCsv').click(timeout=3000)
                    d=info.value
                    return d.suggested_filename,pathlib.Path(d.path()).read_bytes()
                def rows(raw): return list(csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline='')))
                def expected_row(i): return [str(ORIGINAL['records'][i]['reading'][k]) for k in FIELDS]
                for i in range(1,11):
                    context=browser.new_context(accept_downloads=True)
                    page=context.new_page(); page.set_default_timeout(5000)
                    name='zero' if i==8 else 'one' if i==9 else 'two'
                    try:
                        page.goto(f'{url}/{name}/index.html');page.wait_for_function("document.querySelector('#fetchLive').disabled===false")
                        if i==1:
                            assert page.locator('#exportCsv').is_enabled(); detail='CSV button enabled (two records)'
                        elif i==8:
                            disabled=page.locator('#exportCsv').is_disabled()
                            notice=page.get_by_text('공개 기록이 없습니다',exact=False).count()>0 and page.get_by_text('공개 기록이 없습니다',exact=False).first.is_visible()
                            detail=f'CSV button disabled={disabled}; visible no-record guidance={notice}'
                            assert disabled and notice,detail
                        else:
                            if i==10:
                                page.locator('#baselineSequence').click();page.wait_for_function("!document.querySelector('#runFixture').disabled")
                                assert page.locator('#labCount').inner_text()=='1' and '105' in page.locator('#labValue').inner_text()
                                page.locator('#fixtureSelect').select_option('T04-TIMEOUT');page.locator('#runFixture').click();page.wait_for_function("!document.querySelector('#runFixture').disabled")
                                assert 'timeout' in page.locator('#labState').text_content()
                                page.locator('#retryLab').click();page.wait_for_function("!document.querySelector('#runFixture').disabled")
                                assert page.locator('#labCount').inner_text()=='2' and '120' in page.locator('#labValue').inner_text()
                            fname,raw=download(page);r=rows(raw)
                            if i==2: assert fname=='live-records.csv';detail=fname
                            elif i==3: assert r[0]==FIELDS and len(r)==3 and all(len(row)==8 for row in r);detail='1 header + 2 data rows, 8 columns in order'
                            elif i==4: assert r[1][:3]==['2026-12-07','9.7','°C'];detail=str(r[1][:3])
                            elif i==5: assert r[2][:3]==['2026-12-08','6.6','°C'];detail=str(r[2][:3])
                            elif i==6: assert all(r[j+1][3:]==expected_row(j)[3:] for j in range(2));detail='all five metadata fields match both JSON rows'
                            elif i==7: assert all(r[j+1][2:4]==expected_row(j)[2:4] for j in range(2));detail='strict UTF-8 decoding; Korean source names and °C match'
                            elif i==9: assert r==[FIELDS,expected_row(0)];detail='1 header + 1 matching data row'
                            elif i==10: assert r==[FIELDS,expected_row(0),expected_row(1)];detail='synthetic timeout/recovery completed; exactly original 2 public rows'
                        result='PASS'
                    except Exception as exc:
                        result='FAIL';detail=str(exc) or type(exc).__name__
                    finally: context.close()
                    results.append(result);print(f'TEST-{i:02d} {result}: {detail}')
                browser.close()
        finally: server.shutdown();server.server_close()
    print(f'PASS {results.count("PASS")}/10; FAIL {results.count("FAIL")}/10; error rounds for this run: {int("FAIL" in results)}')
    return 0 if 'FAIL' not in results else 1

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--browser',choices=['chrome','chromium'],default='chrome');args=ap.parse_args();raise SystemExit(run(args.browser))
