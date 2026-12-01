"""Run one local training/comparison job independently of the chat process."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import statistics
import subprocess
import sys
import time

import yaml

from backend.config import ROOT
from ai.tools import mentions_tool
import re


def metrics(path):
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    completed = [row for row in rows if row['status'] == 'completed']
    steps = [step for row in completed for step in row['result']['guide']['makeup_steps']]
    wrong_tools = sum(any(mentions_tool(step['method'], tool) for tool in ('손', '퍼프', '브러시') if tool not in row['profile']['tools']) for row in completed for step in row['result']['guide']['makeup_steps'])
    concrete = sum(bool(re.search(r'소량|얇게|조금|가볍게', step['method']) and re.search(r'바르|발라|두드|눌러|펴|도포|쓸', step['method'])) for step in steps)
    return {'cases': len(rows), 'completed': len(completed), 'failed': len(rows) - len(completed),
        'median_seconds': statistics.median(row['seconds'] for row in rows), 'wrong_tool_steps': wrong_tools,
        'concrete_step_ratio': concrete / len(steps) if steps else 0,
        'cases_with_ingredients': sum(bool(row['result']['guide']['ingredient_candidates']) for row in completed),
        'cases_with_products': sum(bool(row['result']['products']) for row in completed)}


def run(job, server_pid, config_path, max_hours, smoke_config=None, prompt_smoke=False, comparison_only=False, repair_fixtures=None):
    job.mkdir(parents=True, exist_ok=True)
    lock = (job / 'run.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    state = {'pid': os.getpid(), 'started_at': datetime.now(timezone.utc).isoformat(), 'status': 'running'}
    deadline = time.monotonic() + max_hours * 3600
    stopped_server = False

    def update(**values):
        state.update(values, updated_at=datetime.now(timezone.utc).isoformat())
        temporary = job / 'status.json.tmp'
        temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2))
        temporary.replace(job / 'status.json')
        print(json.dumps(values, ensure_ascii=False), flush=True)

    def command(phase, args, timeout):
        log = job / f'{phase}.log'
        with log.open('w') as stream:
            process = subprocess.Popen(args, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
            update(phase=phase, child_pid=process.pid, log=str(log))
            try:
                code = process.wait(timeout=min(timeout, max(1, deadline - time.monotonic())))
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                raise RuntimeError(f'{phase}: 실행 시간 초과. 로그와 체크포인트를 보존했습니다.')
            if code:
                raise RuntimeError(f'{phase}: 종료 코드 {code}. {log} 확인')
        update(child_pid=None)

    python = str(ROOT / '.venv/bin/python')
    config = yaml.safe_load(config_path.read_text())
    adapter = ROOT / config['adapter_path']
    data = ROOT / config['data']
    manifest = json.loads((data / 'manifest.json').read_text())
    try:
        update(phase='preflight', config=str(config_path), splits={name: len(rows) for name, rows in manifest['sources'].items()}, iterations=config['iters'], batch_size=config['batch_size'], training_data='traceable linked/partial examples; supervised fields are explicit, not expert clinical validation')
        if comparison_only:
            import hashlib
            from backend.config import settings
            from backend.db import Product, make_database, product_dict

            saved = json.loads((job / 'test-summary.json').read_text())
            if saved['test_completed'] != saved['test_examples'] or hashlib.sha256((adapter / 'adapters.safetensors').read_bytes()).hexdigest() != saved['final_adapter_sha256']:
                raise ValueError('완료한 시험 평가와 최종 가중치가 일치하지 않습니다.')
            for path, key in ((ROOT / 'ai/guide_contract.py', 'contract_sha256'), (ROOT / 'ai/source_parts.py', 'source_parts_sha256')):
                if hashlib.sha256(path.read_bytes()).hexdigest() != manifest[key]:
                    raise ValueError('학습·서비스 공통 코드가 학습 시점과 다릅니다.')
            factory = make_database(settings.resolved(settings.storage_path) / 'on_derma.sqlite')
            with factory() as db:
                catalog = [product_dict(product) for product in db.query(Product).filter(Product.status == 'verified').order_by(Product.id)]
            frozen = json.loads((job / 'prompt-smoke.catalog.json').read_text())
            if catalog != frozen:
                raise ValueError('비교에 사용할 검수 상품 목록이 변경되었습니다.')
            if any((job / name).exists() for name in ('baseline.jsonl', 'step200.jsonl', 'final.jsonl')):
                raise ValueError('기존 비교 결과가 있습니다. 덮어쓰지 말고 별도 실행 폴더에서 비교하세요.')
            update(comparison_only=True, training_reused=True)
        command('preflight', [python, '-m', 'scripts.train_lora', '--config', str(config_path), '--dry-run'], 300)
        if server_pid:
            process = subprocess.run(['ps', '-p', str(server_pid), '-o', 'command='], capture_output=True, text=True)
            if process.returncode == 0:
                if str(ROOT) not in process.stdout or 'uvicorn backend.main:app' not in process.stdout:
                    raise RuntimeError('지정 PID가 ON.Derma 서버가 아닙니다.')
                from backend.config import settings
                import sqlite3
                dbpath = settings.resolved(settings.storage_path) / 'on_derma.sqlite'
                with sqlite3.connect(f'file:{dbpath}?mode=ro', uri=True) as db:
                    if db.execute("SELECT count(*) FROM analyses WHERE status IN ('queued','running')").fetchone()[0]:
                        raise RuntimeError('진행 중인 상담이 있어 서버를 종료하지 않았습니다.')
                os.kill(server_pid, signal.SIGTERM)
                stopped_server = True
                for _ in range(60):
                    if subprocess.run(['ps', '-p', str(server_pid)], stdout=subprocess.DEVNULL).returncode:
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError('서버 종료 대기 시간 초과')
        if prompt_smoke and not comparison_only:
            preview = job / 'prompt-smoke.jsonl'
            command('prompt-smoke', [python, '-m', 'scripts.evaluate', '--limit', '3', '--output', str(preview)], 900)
            if metrics(preview)['completed'] == 0:
                raise RuntimeError('새 서비스 입력으로 기본 모델이 유효한 답변을 만들지 못했습니다. 학습 전에 입력을 점검하세요.')
        if smoke_config and not comparison_only:
            command('memory-smoke', [python, '-m', 'scripts.train_lora', '--config', str(smoke_config)], 900)
        if not comparison_only:
            command('training', [python, '-m', 'scripts.train_lora', '--config', str(config_path)], max_hours * 3600)
        if not (adapter / 'adapters.safetensors').is_file():
            raise RuntimeError('학습이 끝났지만 최종 어댑터가 없습니다.')
        checkpoints = sorted(adapter.glob('[0-9]*_adapters.safetensors'))
        checkpoint = checkpoints[0] if checkpoints else None
        candidates = [('final', adapter)]
        if checkpoint is not None:
            name = 'step' + str(int(checkpoint.name.split('_')[0]))
            early = adapter.with_name(adapter.name + '-' + name)
            early.mkdir(exist_ok=True)
            shutil.copyfile(checkpoint, early / 'adapters.safetensors')
            shutil.copyfile(adapter / 'adapter_config.json', early / 'adapter_config.json')
            candidates.insert(0, (name, early))
        baseline = job / 'baseline.jsonl'
        command('baseline', [python, '-m', 'scripts.evaluate', '--limit', '20', '--output', str(baseline)], 3600)
        command('validate-baseline', [python, '-m', 'scripts.check_evaluation', str(baseline)], 300)
        shutil.copyfile(ROOT / 'data/reports/evaluation-acceptance.json', job / 'baseline-acceptance.json')
        if repair_fixtures:
            command('repair-baseline', [python, '-m', 'scripts.evaluate_repairs', '--fixtures', str(repair_fixtures), '--output', str(job / 'repair-baseline.jsonl')], 900)
        summary = {'baseline': metrics(baseline), 'candidates': {}, 'review': 'automatic proxies only; factual correctness and usefulness require reading actual answers', 'automatic_service_adoption': False}
        for name, candidate in candidates:
            output = job / f'{name}.jsonl'
            command(f'evaluate-{name}', [python, '-m', 'scripts.evaluate', '--limit', '20', '--adapter', str(candidate), '--output', str(output)], 3600)
            command(f'validate-{name}', [python, '-m', 'scripts.check_evaluation', str(output)], 300)
            shutil.copyfile(ROOT / 'data/reports/evaluation-acceptance.json', job / f'{name}-acceptance.json')
            if repair_fixtures:
                command(f'repair-{name}', [python, '-m', 'scripts.evaluate_repairs', '--fixtures', str(repair_fixtures), '--adapter', str(candidate), '--output', str(job / f'repair-{name}.jsonl')], 900)
            base, current = summary['baseline'], metrics(output)
            current['adapter_path'] = str(candidate)
            current['automatic_gate'] = (current['failed'] <= base['failed'] and current['wrong_tool_steps'] <= base['wrong_tool_steps'] and current['concrete_step_ratio'] > base['concrete_step_ratio'] and current['cases_with_ingredients'] >= base['cases_with_ingredients'] and current['cases_with_products'] >= base['cases_with_products'] and current['median_seconds'] <= base['median_seconds'] * 1.2)
            summary['candidates'][name] = current
        (job / 'comparison.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
        update(status='awaiting_review', phase='comparison_complete', comparison=str(job / 'comparison.json'), adapter_path=str(adapter))
    except Exception as exc:
        update(status='failed', error=f'{type(exc).__name__}: {exc}')
    finally:
        if stopped_server:
            # Keep the current .env unchanged. Candidate weights need a separate review.
            server_log = (job / 'restored-server.log').open('a')
            server = subprocess.Popen(['bash', 'scripts/start_local.sh'], cwd=ROOT, stdout=server_log, stderr=subprocess.STDOUT, start_new_session=True)
            update(restored_server_pid=server.pid, service='restart_requested; ADAPTER_PATH not changed')
        update(finished_at=datetime.now(timezone.utc).isoformat(), child_pid=None)
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--job-dir', type=Path, default=ROOT / 'data/training/lora-2026-10-17/job')
    parser.add_argument('--server-pid', type=int)
    parser.add_argument('--config', type=Path, default=ROOT / 'configs/lora-makeup-2026-10-17.yaml')
    parser.add_argument('--max-hours', type=float, default=12)
    parser.add_argument('--smoke-config', type=Path)
    parser.add_argument('--prompt-smoke', action='store_true')
    parser.add_argument('--comparison-only', action='store_true', help='완료한 시험·가중치를 검증하고 학습 없이 답변 비교부터 실행')
    parser.add_argument('--repair-fixtures', type=Path, help='동일한 실제 오류 수정 요청을 기본/체크포인트/최종 모델에서 추가 비교')
    args = parser.parse_args()
    if args.max_hours <= 0:
        parser.error('--max-hours must be positive')
    run(args.job_dir.resolve(), args.server_pid, args.config.resolve(), args.max_hours, args.smoke_config.resolve() if args.smoke_config else None, args.prompt_smoke, args.comparison_only, args.repair_fixtures.resolve() if args.repair_fixtures else None)
