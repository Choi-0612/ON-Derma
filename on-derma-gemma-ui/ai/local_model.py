import re
import sys
import time

from backend.config import settings


def sampling_for_model(model_path):
    if 'gemma-4' in str(model_path).lower():
        return {'temperature': 1.0, 'top_p': 0.95, 'top_k': 64,
                'presence_penalty': 0.0, 'presence_context_size': 128}
    return {'temperature': 0.7, 'top_p': 0.8, 'top_k': 20,
            'presence_penalty': 0.5, 'presence_context_size': 128}


SAMPLING = sampling_for_model(settings.model_path)


def final_response(output, model_path):
    if 'gemma-4' not in str(model_path).lower():
        return output
    # Strip trailing stop tokens when running via HF transformers on Linux/CUDA.
    for stop_tok in ('<turn|>', '<eos>', '<pad>'):
        if output.endswith(stop_tok):
            output = output[:-len(stop_tok)]
    output = output.lstrip('\r')
    # The nonthinking template normally prefills this empty protocol block.
    prefix = '<|channel>thought\n<channel|>'
    if output.startswith(prefix):
        output = output[len(prefix):]
    if output.startswith('<|channel>final\n'):
        output = output[len('<|channel>final\n'):]
    if output.startswith('<|channel>'):
        raise ValueError('Gemma 비사고 응답 대신 예기치 않은 채널을 반환했습니다.')
    return re.sub(r'<\|?(?:image|audio|video)\|?>', '', output)


def memory_error(exc):
    return isinstance(exc, MemoryError) or isinstance(exc, RuntimeError) and any(
        text in str(exc).lower() for text in ('out of memory', 'insufficient memory', 'failed to allocate', 'metal::malloc', 'cuda out of memory')
    )


class LocalModel:
    def _effective_backend(self):
        b = getattr(self, 'backend', None)
        if b:
            return b
        return 'mlx' if ('mlx.core' in sys.modules or sys.platform == 'darwin') else 'transformers'

    def __init__(self):
        self.active_model = settings.model_path
        self.backend = 'mlx' if sys.platform == 'darwin' else 'transformers'
        self.last_metrics = {}
        if self.backend == 'mlx':
            from mlx_lm import load
            try:
                self.model, self.tokenizer = load(settings.model_path, adapter_path=settings.adapter_path or None)
            except (MemoryError, RuntimeError) as exc:
                if not memory_error(exc):
                    raise
                self.use_fallback()
        else:
            import torch
            from transformers import AutoModelForImageTextToText, AutoTokenizer
            device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
            self.tokenizer = AutoTokenizer.from_pretrained(self.active_model)
            self.model = AutoModelForImageTextToText.from_pretrained(
                self.active_model,
                device_map=device,
            )
            self.model.eval()

    def use_fallback(self):
        if settings.adapter_path or not settings.fallback_model_path or self.active_model == settings.fallback_model_path:
            raise MemoryError('어댑터 또는 최소 모델 실행에 필요한 메모리가 부족합니다. 별도의 경량 폴백 모델(FALLBACK_MODEL_PATH)을 설정해 주세요.')
        import gc
        self.model = self.tokenizer = None
        gc.collect()
        self.active_model = settings.fallback_model_path
        if self._effective_backend() == 'mlx':
            import mlx.core as mx
            from mlx_lm import load
            mx.clear_cache()
            self.model, self.tokenizer = load(self.active_model)
        else:
            import torch
            from transformers import AutoModelForImageTextToText, AutoTokenizer
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
            self.tokenizer = AutoTokenizer.from_pretrained(self.active_model)
            self.model = AutoModelForImageTextToText.from_pretrained(self.active_model, device_map=device)
            self.model.eval()

    def generate(self, messages, max_tokens=1200, seed=42):
        if self._effective_backend() == 'mlx':
            import mlx.core as mx
            from mlx_lm import generate
            from mlx_lm.sample_utils import make_logits_processors, make_sampler

            prompt = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
            mx.random.seed(seed)
            mx.reset_peak_memory()
            started = time.perf_counter()
            sampler = make_sampler(temp=SAMPLING['temperature'], top_p=SAMPLING['top_p'], top_k=SAMPLING['top_k'])
            processors = make_logits_processors(presence_penalty=SAMPLING['presence_penalty'], presence_context_size=SAMPLING['presence_context_size'])
            output = generate(self.model, self.tokenizer, prompt=prompt, max_tokens=max_tokens, sampler=sampler, logits_processors=processors, verbose=False)
            response = final_response(output, self.active_model)
            self.last_metrics = {
                "seconds": round(time.perf_counter() - started, 3),
                "peak_memory_bytes": mx.get_peak_memory(),
                "model": self.active_model,
                "sampling": dict(SAMPLING),
                "input_tokens": len(self.tokenizer.encode(prompt, add_special_tokens=False)),
                "output_tokens": len(self.tokenizer.encode(output, add_special_tokens=False)),
                "protocol_prefix_removed": response != output,
            }
            return response

        import torch
        try:
            prompt = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
            prompt = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
            torch.cuda.reset_peak_memory_stats()

        started = time.perf_counter()
        inputs = self.tokenizer(prompt, return_tensors='pt', add_special_tokens=False)
        target_device = next(self.model.parameters()).device
        inputs = {k: v.to(target_device) for k, v in inputs.items()}
        input_len = inputs['input_ids'].shape[-1]

        eos_ids = [1, 106] if 'gemma-4' in str(self.active_model).lower() else self.tokenizer.eos_token_id
        pad_id = self.tokenizer.pad_token_id if self.tokenizer.pad_token_id is not None else 0

        with torch.inference_mode():
            generated = self.model.generate(
                **inputs,
                max_new_tokens=max_tokens,
                do_sample=SAMPLING['temperature'] > 0,
                temperature=SAMPLING['temperature'],
                top_p=SAMPLING['top_p'],
                top_k=SAMPLING['top_k'],
                eos_token_id=eos_ids,
                pad_token_id=pad_id,
            )

        gen_ids = generated[0][input_len:]
        raw_output = self.tokenizer.decode(gen_ids, skip_special_tokens=False)
        for stop_tok in ('<turn|>', '<eos>', '<pad>'):
            idx = raw_output.find(stop_tok)
            if idx != -1:
                raw_output = raw_output[:idx]
        response = final_response(raw_output, self.active_model)
        peak_mem = int(torch.cuda.max_memory_allocated()) if torch.cuda.is_available() else 0
        self.last_metrics = {
            "seconds": round(time.perf_counter() - started, 3),
            "peak_memory_bytes": peak_mem,
            "model": self.active_model,
            "sampling": dict(SAMPLING),
            "input_tokens": int(input_len),
            "output_tokens": int(len(gen_ids)),
            "protocol_prefix_removed": response != raw_output,
        }
        return response
