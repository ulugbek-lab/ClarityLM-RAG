import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline

try:
    from peft import PeftConfig, PeftModel
except ImportError:  # pragma: no cover - optional at runtime when adapter disabled
    PeftConfig = None
    PeftModel = None

from app.core.config import Settings


class LocalLLM:
    def __init__(self, settings: Settings) -> None:  # Initialize the LLM model
        self._settings = settings
        model, tokenizer = self._load_model_and_tokenizer(settings)
        device = 0 if settings.llm_device.lower(
        ) != 'cpu' and torch.cuda.is_available() else -1
        self._context_limit = int(getattr(model.config, 'max_position_embeddings', 2048))
        self._pipeline = pipeline(  # Generating, tokenization and decoding final text here
            'text-generation',
            model=model,
            tokenizer=tokenizer,
            device=device,
        )

    def generate(self, prompt: str) -> str:
        generator = self._pipeline
        prompt_tokens = len(generator.tokenizer(prompt, add_special_tokens=True)['input_ids'])
        remaining = self._context_limit - prompt_tokens
        if remaining <= 0:
            raise ValueError('Question and retrieved context exceed the model token budget. Try a shorter question.')
        outputs = generator(
            prompt,
            max_new_tokens=min(self._settings.llm_max_new_tokens, remaining),
            return_full_text=False,
            temperature=self._settings.llm_temperature,
            # sampling enabled, | creative responses
            do_sample=self._settings.llm_temperature > 0,
            pad_token_id=generator.tokenizer.eos_token_id,
        )
        return outputs[0]['generated_text'].strip()

    def _load_model_and_tokenizer(self, settings: Settings):
        adapter_path = settings.llm_adapter_path
        if not adapter_path:  # If not Adapter , just use base model itself
            tokenizer = AutoTokenizer.from_pretrained(settings.llm_model)
            model = AutoModelForCausalLM.from_pretrained(settings.llm_model)
            return model, tokenizer

        if PeftModel is None or PeftConfig is None:
            raise RuntimeError(
                'PEFT adapter requested but "peft" is not installed. '
                'Install dependencies from requirements.txt.'
            )

        base_model_name = settings.llm_model  # base model
        try:
            peft_config = PeftConfig.from_pretrained(adapter_path)
            if peft_config.base_model_name_or_path:
                base_model_name = peft_config.base_model_name_or_path
        except Exception:
            peft_config = None

        model = AutoModelForCausalLM.from_pretrained(base_model_name)
        model = PeftModel.from_pretrained(model, adapter_path)

        try:
            tokenizer = AutoTokenizer.from_pretrained(adapter_path)
        except Exception:
            tokenizer = AutoTokenizer.from_pretrained(base_model_name)

        return model, tokenizer
