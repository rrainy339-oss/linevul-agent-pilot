"""Single fixed RepoAudit Python toy case. Offline unless --run is supplied."""
import argparse, hashlib, json, sys, tempfile, time
from pathlib import Path
started = time.perf_counter()
base = Path(__file__).resolve().parent
repo = base/'RepoAudit'
sys.path.insert(0, str(repo/'src'))
# Gemini is imported unconditionally upstream but unused by this M4-only test.
import types
sys.modules['google.generativeai'] = types.ModuleType('google.generativeai')
import repoaudit
import tree_sitter_languages
import tstool.analyzer.TS_analyzer as ts
from llmtool.LLM_utils import LLM
import httpx

source = (repo/'benchmark/Python/toy/NPD/case03.py').read_bytes()
if hashlib.sha256(source).hexdigest() != 'd4ef2bb5a32b465f0c98fd386313c060db856345a506ced7702b7c3f95fea35c':
    raise SystemExit('Unexpected case03 content')
ts.Language = lambda path, language: tree_sitter_languages.get_language('python')
calls = []
model = 'MiniMax-M4'

def infer(self, message, is_measure_cost=False):
    if len(calls) >= 6 or any(c.get('finish')!='stop' for c in calls):
        raise RuntimeError('Stopped at call limit or prior error')
    key = next(line.split('=',1)[1].strip().strip('"').strip("'")
               for line in (base/'.env').read_text(encoding='utf-8-sig').splitlines()
               if line.startswith('MINIMAX_API_KEY='))
    if not key:
        raise RuntimeError('Missing key')
    request = dict(model=model, messages=[dict(role='system',content=self.systemRole),
                   dict(role='user',content=message)],max_tokens=8192,reasoning_split=True,reasoning_effort='low')
    record = {}
    calls.append(record)
    before = time.perf_counter()
    try:
        response = httpx.post('https://api.minimax.cn/v1/chat/completions',
                    headers={'Authorization':'Bearer '+key},json=request,
                    follow_redirects=False,timeout=120,trust_env=False)
        record['status'] = response.status_code
        if response.status_code != 200:
            raise RuntimeError('HTTP error')
        data = response.json()
        if not data.get('choices'):
            record['code'] = data.get('base_resp',{}).get('status_code')
            raise RuntimeError('No completion returned')
        usage = data['usage']
        record.update({k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens')})
        record['model'] = data.get('model')
        record['finish'] = data['choices'][0]['finish_reason']
        if record['finish']!='stop' or not data['choices'][0]['message']['content']:
            raise RuntimeError('Incomplete response')
        return data['choices'][0]['message']['content'], usage['prompt_tokens'], usage['completion_tokens']
    finally:
        record['elapsed_s'] = time.perf_counter()-before
        print(record,flush=True)

def main():
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        folder = Path(tmp)/'case03'
        folder.mkdir()
        (folder/'case03.py').write_bytes(source)
        args = argparse.Namespace(project_path=folder.as_posix(), language='Python',
            scan_type='dfbscan', bug_type='NPD', model_name=model, is_reachable=True,
            max_symbolic_workers=1,max_neural_workers=1,call_depth=3,temperature=0.0)
        audit = repoaudit.RepoAudit(args)
        assert len(audit.code_in_files)==1 and len(audit.ts_analyzer.function_env)==3
        print('Parsed case03.py, 3 functions',flush=True)
        if sys.argv[1:] != ['--run']:
            return
        # The upstream estimator uses a GPT tokenizer. Use server usage only.
        import llmtool.LLM_utils as utils
        utils.tiktoken.encoding_for_model = lambda name: None
        LLM.infer = infer
        begin = time.perf_counter()
        agent = repoaudit.DFBScanAgent('NPD',True,folder.as_posix(),'Python',
                    audit.ts_analyzer,model,0.0,3,1)
        info = dict(case='case03.py',model=model,calls=calls,status='incomplete',reasoning_effort='low',max_tokens=8192)
        try:
            agent.start_scan()
            log = Path(agent.log_dir_path,'dfbscan.log').read_text(encoding='utf-8')
            if calls and all('total_tokens' in c for c in calls) and 'Error processing source value:' not in log:
                info['status']='finished'
        finally:
            info.update(agent_s=time.perf_counter()-begin,wall_s=time.perf_counter()-started,
                        reports=len(agent.state.bug_reports),call_count=len(calls))
            for k in ('prompt_tokens','completion_tokens','total_tokens'):
                info[k]=sum(c[k] for c in calls) if calls and all(k in c for c in calls) else None
            out=base/('case03_'+time.strftime('%Y%m%d_%H%M%S')+'.json')
            out.write_text(json.dumps(info,indent=2))
            print(out.name)

if __name__=='__main__':
    main()
