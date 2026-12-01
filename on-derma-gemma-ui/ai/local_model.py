import re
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
    return isinstance(exc, MemoryError) or isinstance(exc, RuntimeError) and any(text in str(exc).lower() for text in ('out of memory', 'insufficient memory', 'failed to allocate', 'metal::malloc'))


class LocalModel:
    def __init__(self):
        from mlx_lm import load

        self.active_model = settings.model_path
        try:
            self.model, self.tokenizer = load(settings.model_path, adapter_path=settings.adapter_path or None)
        except (MemoryError, RuntimeError) as exc:
            if not memory_error(exc):
                raise
            self.use_fallback()
        self.last_metrics = {}

    def use_fallback(self):
        if settings.adapter_path or not settings.fallback_model_path or self.active_model == settings.fallback_model_path:
            raise MemoryError('어댑터 또는 최소 모델 실행에 필요한 메모리가 부족합니다. 별도의 경량 폴백 모델(FALLBACK_MODEL_PATH)을 설정해 주세요.')
        import gc
        import mlx.core as mx
        from mlx_lm import load
        self.model = self.tokenizer = None
        gc.collect()
        mx.clear_cache()
        self.active_model = settings.fallback_model_path
        self.model, self.tokenizer = load(self.active_model)

    def generate(self, messages, max_tokens=1200, seed=42):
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
        self.last_metrics = {"seconds": round(time.perf_counter() - started, 3), "peak_memory_bytes": mx.get_peak_memory(), "model": self.active_model, 'sampling': dict(SAMPLING),
            'input_tokens': len(self.tokenizer.encode(prompt, add_special_tokens=False)),
            'output_tokens': len(self.tokenizer.encode(output, add_special_tokens=False)),
            'protocol_prefix_removed': response != output}
        return response
