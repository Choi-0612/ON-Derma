"""Audit reviewed guide data, then run MLX-LM LoRA on Apple Silicon."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

import yaml

from backend.config import ROOT
from backend.schemas import Guide
from scripts.data import EXCLUSIONS


def resolve(path):
    path = Path(path).expanduser()
    return path if path.is_absolute() else ROOT / path


def audit_data(data, tokenizer, max_length):
    manifest_path = data / 'manifest.json'
    if not manifest_path.exists():
        raise ValueError('검수·분할 manifest가 없습니다. 먼저 scripts.prepare_sft를 실행하세요.')
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('contract_sha256') and hashlib.sha256((ROOT / 'ai/guide_contract.py').read_bytes()).hexdigest() != manifest['contract_sha256']:
        raise ValueError('학습·서비스 공통 입력 코드가 변경되었습니다. 데이터를 다시 생성하세요.')
    if manifest.get('source_parts_sha256') and hashlib.sha256((ROOT / 'ai/source_parts.py').read_bytes()).hexdigest() != manifest['source_parts_sha256']:
        raise ValueError('공통 발췌 코드가 변경되었습니다. 데이터를 다시 생성하세요.')
    if manifest.get('ingredients_sha256') and hashlib.sha256((ROOT / 'ai/ingredients.py').read_bytes()).hexdigest() != manifest['ingredients_sha256']:
        raise ValueError('공통 성분 구분 코드가 변경되었습니다. 데이터를 다시 생성하세요.')
    if manifest.get('generation_sha256') and hashlib.sha256((ROOT / 'ai/generate.py').read_bytes()).hexdigest() != manifest['generation_sha256']:
        raise ValueError('공통 재시도 코드가 변경되었습니다. 학습 자료를 다시 생성하세요.')
    groups = set()
    conversations = set()
    stats = {}
    for split in ('train', 'valid', 'test'):
        path = data / f'{split}.jsonl'
        if not path.exists() or not path.stat().st_size:
            raise ValueError(f'{split}.jsonl에 검수한 사례가 필요합니다.')
        if hashlib.sha256(path.read_bytes()).hexdigest() != manifest['file_hashes'][split]:
            raise ValueError(f'{split}.jsonl이 검수·분할 후 변경되었습니다. 정답을 다시 검수하고 prepare_sft를 실행하세요.')
        sources = manifest['sources'][split]
        source_groups = {group for item in sources for group in [item['source_group_id'], *item.get('support_groups', [])]}
        if groups & source_groups:
            raise ValueError('같은 원천 사례가 학습·검증·시험에 중복되었습니다.')
        if any(record_id in EXCLUSIONS for item in sources for record_id in [item['record_id'], *item.get('support_ids', [])]):
            raise ValueError('출처 오류로 제외한 사례가 학습 데이터에 포함되었습니다.')
        groups.update(source_groups)
        lengths, targets = [], []
        for index, line in enumerate(path.read_text().splitlines(), 1):
            example = json.loads(line)
            messages = example['messages']
            if len(messages) < 2 or messages[-1]['role'] != 'assistant':
                raise ValueError(f'{split}:{index}: 마지막 메시지는 검수한 assistant 정답이어야 합니다.')
            target = json.loads(messages[-1]['content'])
            if 'task_fields' in example:
                from ai.guide_contract import complete_partial
                context = json.loads(messages[1]['content'].split('\n', 1)[1])
                if set(target) != set(example['task_fields']) or example['task_fields'] != context['output_fields']:
                    raise ValueError('부분 학습 대상 필드와 실제 정답 필드가 다릅니다.')
                target = complete_partial(target, example['task_fields'])
            Guide.model_validate(target)
            fingerprint = hashlib.sha256(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if fingerprint in conversations:
                raise ValueError('같은 대화 사례가 학습·검증·시험 데이터에 중복되었습니다.')
            conversations.add(fingerprint)
            # Match MLX-LM ChatDataset's tokenization and prompt mask.
            tokens = tokenizer.apply_chat_template(messages, return_dict=False)
            prompt_tokens = tokenizer.apply_chat_template(messages[:-1], add_generation_prompt=True, return_dict=False)
            if len(tokens) > max_length:
                raise ValueError(f'{split}:{index}: {len(tokens)}토큰 > {max_length}. 문진·검색 자료·정답을 줄여 다시 검수하세요.')
            target_length = len(tokens) - len(prompt_tokens)
            if target_length <= 0:
                raise ValueError(f'{split}:{index}: 학습할 정답 토큰이 없습니다.')
            lengths.append(len(tokens))
            targets.append(target_length)
        if len(lengths) != len(sources):
            raise ValueError(f'{split}: manifest와 사례 수가 다릅니다.')
        stats[split] = {'examples': len(lengths), 'source_groups': len(source_groups), 'max_tokens': max(lengths), 'min_target_tokens': min(targets)}
    return stats


def run(args):
    config = yaml.safe_load(resolve(args.config).read_text())
    if args.data:
        config['data'] = args.data
    if args.adapter_path:
        config['adapter_path'] = args.adapter_path
    config['data'] = str(resolve(config['data']))
    config['adapter_path'] = str(resolve(config['adapter_path']))
    if config['fine_tune_type'] != 'lora' or not config['mask_prompt']:
        raise ValueError('이 학습기는 prompt를 제외한 정답 가이드의 LoRA 학습을 사용합니다.')
    if min(config['batch_size'], config['max_seq_length'], config['iters'], config['num_layers'], config['lora_parameters']['rank']) < 1 or config['learning_rate'] <= 0:
        raise ValueError('배치·길이·학습 횟수·레이어·rank·학습률은 양수여야 합니다.')
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(config['model'])
    stats = audit_data(Path(config['data']), tokenizer, config['max_seq_length'])
    adapter = Path(config['adapter_path'])
    if args.test_only:
        config.update(train=False, test=True)
        if not (adapter / 'adapters.safetensors').is_file():
            raise ValueError('시험할 adapters.safetensors가 없습니다. 먼저 학습하세요.')
        saved = json.loads((adapter / 'adapter_config.json').read_text())
        if saved['model'] != config['model'] or saved['lora_parameters'] != config['lora_parameters'] or saved['num_layers'] != config['num_layers']:
            raise ValueError('어댑터의 모델·LoRA 설정이 현재 설정과 다릅니다.')
    elif args.resume:
        checkpoint = resolve(args.resume)
        if not checkpoint.is_file():
            raise ValueError('이어 학습할 체크포인트 파일이 없습니다.')
        saved = json.loads((checkpoint.parent / 'adapter_config.json').read_text())
        if saved['model'] != config['model'] or saved['lora_parameters'] != config['lora_parameters'] or saved['num_layers'] != config['num_layers']:
            raise ValueError('체크포인트의 모델·LoRA 설정이 현재 설정과 다릅니다.')
        config['resume_adapter_file'] = str(checkpoint)
    elif (adapter / 'adapters.safetensors').exists() and not args.dry_run:
        raise ValueError('기존 어댑터가 있습니다. 다른 --adapter-path를 사용하거나 --resume으로 이어 학습하세요.')
    if not args.test_only:
        config.update(train=True, test=True)
    report = {'model': config['model'], 'data': config['data'], 'adapter_path': config['adapter_path'], 'mode': 'preflight' if args.dry_run else 'test' if args.test_only else 'train', 'data_manifest_sha256': hashlib.sha256((Path(config['data']) / 'manifest.json').read_bytes()).hexdigest(), 'splits': stats, 'config': config}
    reports = ROOT / 'data/reports'
    reports.mkdir(parents=True, exist_ok=True)
    (reports / 'lora-preflight.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    runtime = Path(config['data']) / 'lora.yaml'
    runtime.write_text(yaml.safe_dump(config, sort_keys=False))
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    if args.dry_run:
        return
    if sys.platform != 'darwin' or platform.machine() != 'arm64':
        raise ValueError('실제 MLX 학습은 Apple Silicon 맥에서 실행하세요.')
    subprocess.run([sys.executable, '-m', 'mlx_lm', 'lora', '--config', str(runtime)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='검수한 메이크업 가이드의 MLX-LM LoRA 학습')
    parser.add_argument('--config', default='configs/lora-makeup.yaml')
    parser.add_argument('--data', help='prepare_sft 출력 폴더')
    parser.add_argument('--adapter-path', help='어댑터 저장 폴더')
    parser.add_argument('--dry-run', action='store_true', help='데이터·토큰·설정만 검사하고 모델 학습은 하지 않음')
    parser.add_argument('--resume', help='이어 학습할 .safetensors 파일; optimizer 상태는 새로 시작')
    parser.add_argument('--test-only', action='store_true')
    args = parser.parse_args()
    if args.resume and args.test_only:
        parser.error('--resume과 --test-only는 함께 사용할 수 없습니다.')
    try:
        run(args)
    except (ValueError, FileNotFoundError) as exc:
        parser.exit(1, f'{exc}\n')
