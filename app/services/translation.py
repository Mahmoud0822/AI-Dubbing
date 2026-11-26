try:
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, pipeline
    TRANSFORMERS_AVAILABLE = True
except Exception:
    AutoModelForSeq2SeqLM = None  # type: ignore
    AutoTokenizer = None  # type: ignore
    pipeline = None  # type: ignore
    TRANSFORMERS_AVAILABLE = False

try:
    import torch
    TORCH_AVAILABLE = True
except Exception:
    torch = None  # type: ignore
    TORCH_AVAILABLE = False

from functools import lru_cache
from typing import List, Dict, Optional
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

LANG_MAP = {
    "en": "en",
    "fr": "fr",
    "es": "es",
    "de": "de",
    "tr": "tr",
    "ru": "ru",
    "ar": "ar",
    "zh": "zh",
    "ja": "ja",
    "ko": "ko",
    "pt": "pt",
    "it": "it",
    "nl": "nl",
    "pl": "pl",
    "sv": "sv",
    "da": "da",
    "no": "no",
    "fi": "fi",
    "hu": "hu",
    "cs": "cs",
    "ro": "ro",
    "bg": "bg",
    "hr": "hr",
    "sk": "sk",
    "sl": "sl",
    "et": "et",
    "lv": "lv",
    "lt": "lt",
    "mt": "mt",
    "ga": "ga",
    "cy": "cy"
}

class TranslationService:
    def __init__(self):
        self.models = {}
        self.tokenizers = {}
        self.translation_pipelines = {}
        
    def _get_model_name(self, src: str, tgt: str) -> str:
        """Get the appropriate model name for language pair"""
        # Map 'auto' to multilingual source/target token used by OPUS-MT
        # This allows auto-detected source to translate into a fixed target (e.g., mul->en)
        if src == "auto":
            src = "mul"
        if tgt == "auto":
            tgt = "mul"
        # Common language pairs with specific models
        specific_models = {
            ("en", "ar"): "Helsinki-NLP/opus-mt-en-ar",
            ("ar", "en"): "Helsinki-NLP/opus-mt-ar-en",
            ("en", "zh"): "Helsinki-NLP/opus-mt-en-zh",
            ("zh", "en"): "Helsinki-NLP/opus-mt-zh-en",
            ("en", "ja"): "Helsinki-NLP/opus-mt-en-ja",
            ("ja", "en"): "Helsinki-NLP/opus-mt-ja-en",
            ("en", "ko"): "Helsinki-NLP/opus-mt-en-ko",
            ("ko", "en"): "Helsinki-NLP/opus-mt-ko-en",
            ("en", "ru"): "Helsinki-NLP/opus-mt-en-ru",
            ("ru", "en"): "Helsinki-NLP/opus-mt-ru-en",
            ("en", "de"): "Helsinki-NLP/opus-mt-en-de",
            ("de", "en"): "Helsinki-NLP/opus-mt-de-en",
            ("en", "fr"): "Helsinki-NLP/opus-mt-en-fr",
            ("fr", "en"): "Helsinki-NLP/opus-mt-fr-en",
            ("en", "es"): "Helsinki-NLP/opus-mt-en-es",
            ("es", "en"): "Helsinki-NLP/opus-mt-es-en",
            ("en", "pt"): "Helsinki-NLP/opus-mt-en-pt",
            ("pt", "en"): "Helsinki-NLP/opus-mt-pt-en",
            ("en", "it"): "Helsinki-NLP/opus-mt-en-it",
            ("it", "en"): "Helsinki-NLP/opus-mt-it-en",
        }
        
        # Check for specific model first
        if (src, tgt) in specific_models:
            return specific_models[(src, tgt)]
        
        # Fallback to generic model
        return f"Helsinki-NLP/opus-mt-{src}-{tgt}"
    
    def _load_model(self, src: str, tgt: str):
        """Load translation model for specific language pair"""
        model_name = self._get_model_name(src, tgt)
        cache_key = f"{src}_{tgt}"
        
        if not TRANSFORMERS_AVAILABLE:
            raise RuntimeError("'transformers' is not installed. Install it to enable translation: pip install transformers")

        try:
            logger.info(f"Loading translation model: {model_name}")
            
            # Try to use pipeline for better performance
            translator = pipeline(
                "translation",
                model=model_name,
                device=0 if TORCH_AVAILABLE and torch.cuda.is_available() else -1
            )
            
            self.translation_pipelines[cache_key] = translator
            logger.info(f"Successfully loaded model: {model_name}")
            
        except Exception as e:
            logger.warning(f"Failed to load pipeline for {model_name}: {e}")
            
            # Fallback to manual model loading
            try:
                if AutoTokenizer is None or AutoModelForSeq2SeqLM is None:
                    raise RuntimeError("Transformers classes unavailable")
                tokenizer = AutoTokenizer.from_pretrained(model_name)
                model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
                
                self.tokenizers[cache_key] = tokenizer
                self.models[cache_key] = model
                logger.info(f"Successfully loaded manual model: {model_name}")
                
            except Exception as e2:
                logger.error(f"Failed to load model {model_name}: {e2}")
                raise RuntimeError(f"Could not load translation model for {src}->{tgt}")
    
    def translate_text(self, text: str, src: str = "auto", tgt: str = "en") -> str:
        """Translate text from source to target language"""
        if not text.strip():
            return text
        
        # Normalize language codes
        src = self.get_lang_code(src)
        tgt = self.get_lang_code(tgt)
        
        if src == tgt:
            return text
        
        # If transformers is not available, passthrough
        if not TRANSFORMERS_AVAILABLE:
            logger.warning("Transformers not installed; returning original text without translation")
            return text

        cache_key = f"{src}_{tgt}"
        
        # Load model if not already loaded
        if cache_key not in self.translation_pipelines and cache_key not in self.models:
            self._load_model(src, tgt)
        
        try:
            # Try pipeline first
            if cache_key in self.translation_pipelines:
                result = self.translation_pipelines[cache_key](text)
                if isinstance(result, list) and len(result) > 0:
                    return result[0]['translation_text']
                return result
            
            # Fallback to manual model
            elif cache_key in self.models and cache_key in self.tokenizers:
                tokenizer = self.tokenizers[cache_key]
                model = self.models[cache_key]
                
                inputs = tokenizer(text, return_tensors="pt", padding=True, truncation=True, max_length=512)
                
                if not TORCH_AVAILABLE:
                    raise RuntimeError("Torch not installed; cannot run manual translation path")
                with torch.no_grad():
                    outputs = model.generate(**inputs, max_length=512, num_beams=5, early_stopping=True)
                
                translated = tokenizer.decode(outputs[0], skip_special_tokens=True)
                return translated
            
            else:
                raise RuntimeError(f"Translation model not available for {src}->{tgt}")
                
        except Exception as e:
            logger.error(f"Translation failed: {e}")
            # Return original text with error indicator
            return f"[TRANSLATION_ERROR: {text}]"
    
    def translate_batch(self, texts: List[str], src: str = "auto", tgt: str = "en") -> List[str]:
        """Translate multiple texts efficiently"""
        if not texts:
            return []
        
        src = self.get_lang_code(src)
        tgt = self.get_lang_code(tgt)
        
        if src == tgt:
            return texts
        
        # If transformers is not available, passthrough
        if not TRANSFORMERS_AVAILABLE:
            logger.warning("Transformers not installed; returning original texts without translation")
            return texts

        cache_key = f"{src}_{tgt}"
        
        # Load model if not already loaded
        if cache_key not in self.translation_pipelines and cache_key not in self.models:
            self._load_model(src, tgt)
        
        try:
            # Try pipeline first (supports batch processing)
            if cache_key in self.translation_pipelines:
                results = self.translation_pipelines[cache_key](texts)
                if isinstance(results, list):
                    return [r['translation_text'] if isinstance(r, dict) else str(r) for r in results]
                return results
            
            # Fallback to manual batch processing
            elif cache_key in self.models and cache_key in self.tokenizers:
                tokenizer = self.tokenizers[cache_key]
                model = self.models[cache_key]
                
                # Process in smaller batches to avoid memory issues
                batch_size = 8
                translated_texts = []
                
                for i in range(0, len(texts), batch_size):
                    batch = texts[i:i + batch_size]
                    inputs = tokenizer(batch, return_tensors="pt", padding=True, truncation=True, max_length=512)
                    
                    if not TORCH_AVAILABLE:
                        raise RuntimeError("Torch not installed; cannot run manual translation path")
                    with torch.no_grad():
                        outputs = model.generate(**inputs, max_length=512, num_beams=5, early_stopping=True)
                    
                    batch_translations = [tokenizer.decode(output, skip_special_tokens=True) for output in outputs]
                    translated_texts.extend(batch_translations)
                
                return translated_texts
            
            else:
                raise RuntimeError(f"Translation model not available for {src}->{tgt}")
                
        except Exception as e:
            logger.error(f"Batch translation failed: {e}")
            # Return original texts with error indicators
            return [f"[TRANSLATION_ERROR: {text}]" for text in texts]
    
    def get_supported_languages(self) -> List[str]:
        """Get list of supported languages"""
        return list(LANG_MAP.keys())
    
    def get_lang_code(self, code_or_name: str) -> str:
        """Get normalized language code"""
        c = code_or_name.lower().strip()
        if c == "auto":
            return "mul"
        return LANG_MAP.get(c, c)

# Global translation service instance
translation_service = TranslationService()

def translate_text(text: str, src: str = "ar", tgt: str = "en") -> str:
    """Backward compatibility function"""
    return translation_service.translate_text(text, src, tgt)

def get_lang_code(lang: str) -> str:
    """Backward compatibility function"""
    return translation_service.get_lang_code(lang)

def translate_batch(texts: List[str], src: str = "auto", tgt: str = "en") -> List[str]:
    """Translate multiple texts efficiently"""
    return translation_service.translate_batch(texts, src, tgt)

def get_supported_languages() -> List[str]:
    """Get list of supported languages"""
    return translation_service.get_supported_languages()
