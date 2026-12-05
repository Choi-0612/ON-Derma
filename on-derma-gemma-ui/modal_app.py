from pathlib import Path
import sys
import modal

HERE = Path(__file__).resolve().parent

app = modal.App("on-derma-backend")

storage_vol = modal.Volume.from_name("on-derma-storage", create_if_missing=True)
models_vol = modal.Volume.from_name("on-derma-models", create_if_missing=True)

LLM_REPO = "ClementeH/gemma-4-12B-it-bnb-4bit"
EMBED_REPO = "jhgan/ko-sroberta-multitask"

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "torch>=2.5",
        "torchvision",
        "torchaudio",
        "transformers>=5.24.1",
        "bitsandbytes>=0.45.0",
        "accelerate>=1.2.0",
        "pillow",
        "scipy",
        "sentencepiece",
        "protobuf",
        "chromadb==1.5.9",
        "sentence-transformers==5.7.0",
        "fastapi>=0.115,<1",
        "uvicorn>=0.30,<1",
        "pydantic>=2.9,<3",
        "pydantic-settings>=2.5,<3",
        "sqlalchemy>=2.0,<3",
        "beautifulsoup4>=4.12,<5",
        "httpx>=0.27,<1",
        "google-auth[requests]>=2.40,<3",
        "pyyaml>=6,<7",
        "huggingface_hub>=0.26",
    )
    .env(
        {
            "HF_HOME": "/models/hf_cache",
            "PYTHONPATH": "/app",
            "STORAGE_PATH": "/app/storage",
            "MODEL_PATH": LLM_REPO,
            "FALLBACK_MODEL_PATH": LLM_REPO,
            "EMBEDDING_MODEL": EMBED_REPO,
            "AI_ENABLED": "true",
            "CLI_ENABLED": "true",
            "CLI_PROVIDER": "auto",
            "SECURE_COOKIES": "true",
            "EMAIL_AUTH_ENABLED": "false",
        }
    )
    .add_local_dir(
        HERE,
        remote_path="/app",
        ignore=[
            ".venv",
            "__pycache__",
            ".pytest_cache",
            "storage",
            "models",
            "data/processed-details-2026-10-18",
            "tests",
            "docs",
        ],
    )
)


@app.function(
    image=image,
    volumes={"/models": models_vol},
    timeout=1800,
)
def prepare_models():
    """Pre-download Gemma 4 12B 4-bit and Korean embedding weights into the persistent Modal Volume."""
    from huggingface_hub import snapshot_download
    from sentence_transformers import SentenceTransformer

    print(f"Downloading LLM: {LLM_REPO} ...")
    snapshot_download(repo_id=LLM_REPO)
    print(f"Downloading Embedding: {EMBED_REPO} ...")
    SentenceTransformer(EMBED_REPO)
    models_vol.commit()
    print("All models cached successfully in /models/hf_cache!")


@app.cls(
    image=image,
    gpu="L4",
    secrets=[modal.Secret.from_name("on-derma-oauth")],
    volumes={
        "/app/storage": storage_vol,
        "/models": models_vol,
    },
    max_containers=1,
    scaledown_window=300,
    timeout=600,
    startup_timeout=600,
)
@modal.concurrent(max_inputs=100)
class OnDermaService:
    @modal.enter()
    def setup(self):
        if "/app" not in sys.path:
            sys.path.insert(0, "/app")
        from backend.main import create_app

        app_instance = create_app(ai_enabled=True)

        @app_instance.middleware("http")
        async def persist_auth_volume(request, call_next):
            response = await call_next(request)
            path = request.url.path
            if path.startswith("/api/auth/") and (
                path.endswith("/callback") or request.method in ("POST", "PATCH", "DELETE")
            ):
                try:
                    storage_vol.commit()
                except Exception:
                    pass
            return response

        self.fastapi_app = app_instance

    @modal.asgi_app(label="on-derma-api")
    def web(self):
        return self.fastapi_app

    @modal.exit()
    def cleanup(self):
        try:
            storage_vol.commit()
        except Exception:
            pass
