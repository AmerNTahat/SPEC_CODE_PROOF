"""Firefox component checks with synthetic fetch fixtures, not campaign evidence.

The actual authenticated application is served from a temporary empty state. Only
review-file responses are replaced in the browser to exercise UI timing/errors.
Backend allowlist/integrity checks are covered separately by server tests.
"""
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from inspecta_scp.api import Application, make_server


def main():
    output = Path('UI_upgrades/reports')
    evidence = {'scope': 'Actual Firefox review-file UI; synthetic text/transport fixtures; no campaign actions',
                'checks': [], 'model_calls': 0}
    with tempfile.TemporaryDirectory(prefix='inspecta-review-file-ui-') as temp:
        root = Path(temp)
        server, token = make_server(Application(root / 'state', [], []))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        profile = root / 'firefox'
        profile.mkdir()
        (profile / 'user.js').write_text('\n'.join([
            'user_pref("marionette.port", %d);' % port,
            'user_pref("browser.shell.checkDefaultBrowser", false);',
            'user_pref("datareporting.policy.dataSubmissionEnabled", false);',
            'user_pref("toolkit.telemetry.enabled", false);']))
        log = (output / 'REVIEW_FILES_BROWSER_PROCESS.log').open('w')
        process = subprocess.Popen(['firefox', '--headless', '--new-instance', '--profile', str(profile), '--marionette', 'about:blank'], stdout=log, stderr=log)
        sock = None
        try:
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                try:
                    sock = socket.create_connection(('127.0.0.1', port), timeout=2)
                    break
                except OSError:
                    if process.poll() is not None:
                        raise RuntimeError('Firefox exited; inspect REVIEW_FILES_BROWSER_PROCESS.log')
                    time.sleep(.2)
            if sock is None:
                raise RuntimeError('Firefox startup timeout')
            sock.settimeout(20)
            def receive():
                size = b''
                while not size.endswith(b':'):
                    size += sock.recv(1)
                data = b''
                while len(data) < int(size[:-1]):
                    block = sock.recv(int(size[:-1]) - len(data))
                    if not block:
                        raise RuntimeError('Firefox protocol closed')
                    data += block
                return json.loads(data)
            receive()
            sequence = 0
            def command(name, args=None):
                nonlocal sequence
                sequence += 1
                payload = json.dumps([0, sequence, name, args or {}]).encode()
                sock.sendall(str(len(payload)).encode() + b':' + payload)
                response = receive()
                if response[2]:
                    raise RuntimeError(str(response[2]))
                return response[3]
            def js(script):
                result = command('WebDriver:ExecuteScript', {'script': script, 'args': [], 'newSandbox': False, 'sandbox': None})
                return result.get('value') if isinstance(result, dict) else result
            def until(expression):
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if js('return !!(' + expression + ')'):
                        return
                    time.sleep(.05)
                raise AssertionError('UI timeout: ' + expression)
            def click(label):
                expression = 'Array.from(document.querySelectorAll("#review-file-fixture button")).find(b=>b.textContent===' + json.dumps(label) + ')'
                until(expression)
                js(expression + '.click()')
            command('WebDriver:NewSession', {'capabilities': {'alwaysMatch': {'acceptInsecureCerts': False}}})
            command('WebDriver:Navigate', {'url': 'http://127.0.0.1:' + str(server.server_port) + '/#token=' + token})
            until('document.querySelector("main")')
            js('''window.fileUiRequests=[];window.fileUiOriginalFetch=window.fetch;window.fileUiDelay=180;window.fileUiFail=false;
              window.fetch=async function(url,options){
                if(!String(url).includes('/learning/review-file'))return window.fileUiOriginalFetch(url,options);
                window.fileUiRequests.push({url:String(url),method:options?.method || 'GET'});
                const requested=new URL(String(url),location.origin),failed=window.fileUiFail;
                await new Promise(resolve=>setTimeout(resolve,window.fileUiDelay));
                if(failed)return new Response(JSON.stringify({error:'Synthetic missing or changed file'}),{status:409,headers:{'Content-Type':'application/json'}});
                const file={id:'opaque-one',label:'Synthetic contract',path:'/synthetic/Contract.sysml',kind:'model',scope:'Synthetic UI fixture only'};
                return new Response(JSON.stringify(requested.pathname.endsWith('/review-files')?{files:[file,{...file,id:'primary',label:'Model input · Primary.sysml',kind:'source'},{...file,id:'shared',label:'Model input · Shared.sysml',kind:'source'},{...file,id:'rust',label:'Rust source · support.rs',kind:'source'},{...file,id:'rule',label:'Supplied rule · SYNTHETIC',kind:'record'}],unavailable:['Synthetic optional log was not recorded']}:{...file,text:'package Synthetic {}\\n<script>window.fileUiInjected=true</script>',integrity:{status:'SYNTHETIC'},original_source_current:false}),{headers:{'Content-Type':'application/json'}});
              };
              const node=document.createElement('div');node.id='review-file-fixture';document.body.appendChild(node);window.fileUiRoot=ReactDOM.createRoot(node);
              window.renderFileUi=function(revision){window.fileUiRoot.render(React.createElement(ReviewFileLinks,{reviewId:'synthetic-review',gate:'configured_formal_verification',fingerprint:revision}));};
              window.renderFileUi('revision-a');''')
            until('document.querySelector("#review-file-fixture summary")')
            time.sleep(.3)
            assert js('return window.fileUiRequests.length') == 0
            js('document.querySelector("#review-file-fixture summary").click()')
            until('document.querySelector("#review-file-fixture").textContent.includes("Finding files")')
            until('document.querySelector("#review-file-fixture .source-link")')
            assert js('return window.fileUiRequests.length') == 1
            evidence['checks'].append('Collapsed file lists make zero requests; opening lazily loads one gate file index')
            assert js('return document.querySelector("#review-file-fixture .review-files-primary").textContent.includes("Model input · Primary.sysml")')
            assert js('return document.querySelector("#review-file-fixture .review-files-primary").textContent.includes("Supplied rule · SYNTHETIC")')
            assert not js('return document.querySelector("#review-file-fixture .review-files-support").open')
            assert js('return document.querySelector("#review-file-fixture .review-files-support summary").textContent')=='Supporting files (2)'
            js('document.querySelector("#review-file-fixture .review-files-support summary").click()')
            assert js('return document.querySelector("#review-file-fixture .review-files-support").textContent.includes("support.rs")')
            evidence['checks'].append('Primary model and rule links stay visible; secondary model/Rust sources remain accessible under collapsed Supporting files')
            click('Synthetic contract')
            until('document.querySelector("#review-file-fixture dialog[open]")')
            assert js('return document.activeElement.textContent') == 'Close file'
            until('document.querySelector("#review-file-fixture .review-file-text")')
            assert '<script>' in js('return document.querySelector("#review-file-fixture .review-file-text").textContent')
            assert js('return window.fileUiInjected === undefined')
            assert js('return document.querySelector("#review-file-fixture dialog").textContent.includes("/synthetic/Contract.sysml")')
            assert js('return document.querySelector("#review-file-fixture dialog [role=status]").textContent.includes("Working source changed")')
            evidence['checks'].append('Changed working source is visibly identified while showing its recorded snapshot')
            click('Close file')
            until('!document.querySelector("#review-file-fixture dialog")')
            assert js('return document.activeElement.textContent') == 'Synthetic contract'
            evidence['checks'].append('Opaque file click shows plain text/path/scope, script text is inert, close restores opener focus')
            js('window.renderFileUi("revision-a");document.querySelector("#review-file-fixture summary").click();')
            time.sleep(.1)
            js('document.querySelector("#review-file-fixture summary").click()')
            time.sleep(.25)
            assert js('return window.fileUiRequests.filter(r=>r.url.includes("/review-files?")).length') == 1
            evidence['checks'].append('Repeated expansion reuses small exact-fingerprint file index; document content is separately fetched')
            js('window.fileUiFail=true')
            click('Synthetic contract')
            until('document.querySelector("#review-file-fixture [role=alert]")')
            assert js('return document.querySelector("#review-file-fixture [role=alert]").textContent.includes("Synthetic missing or changed file")')
            js('window.fileUiFail=false')
            click('Retry file')
            until('document.querySelector("#review-file-fixture .review-file-text")')
            js('document.querySelector("#review-file-fixture dialog").dispatchEvent(new Event("cancel",{cancelable:true}))')
            until('!document.querySelector("#review-file-fixture dialog")')
            assert js('return document.activeElement.textContent') == 'Synthetic contract'
            evidence['checks'].append('Missing/changed file errors support explicit retry; native dialog cancel closes and restores focus')
            js('window.fileUiDelay=600')
            click('Synthetic contract')
            until('document.querySelector("#review-file-fixture dialog[open]")')
            js('window.renderFileUi("revision-b")')
            until('!document.querySelector("#review-file-fixture dialog")')
            time.sleep(.8)
            assert not js('return !!document.querySelector("#review-file-fixture .review-file-text")')
            js('document.querySelector("#review-file-fixture summary").click()')
            until('document.querySelector("#review-file-fixture .source-link")')
            assert js('return window.fileUiRequests.filter(r=>r.url.includes("/review-files?")).length') == 2
            assert js('return window.fileUiRequests.every(r=>r.method==="GET" && !r.url.includes("/synthetic/Contract.sysml"))')
            evidence['checks'].append('Changed review closes old viewer, ignores delayed stale content and uses a new index; all file requests are read-only opaque-ID GETs')
            command('WebDriver:DeleteSession')
        finally:
            if sock:
                sock.close()
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill();process.wait(timeout=5)
            log.close();server.shutdown();server.server_close()
    evidence['status']='PASS'
    (output / 'REVIEW_FILES_BROWSER.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps(evidence,indent=2))

if __name__=='__main__':
    main()
