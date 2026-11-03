import os
import logging
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Ensure .env is loaded
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(BASE_DIR, ".env"))

API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

class MockLLMResponse:
    def __init__(self, content: str):
        self.content = content

class SafeLLMProxy:
    """
    A safe proxy around ChatGoogleGenerativeAI that:
    1. Does not crash on module import when no API key is present.
    2. Lazy-initializes the real client once a valid API key is available.
    3. Gracefully delegates or provides structured output.
    """
    def __init__(self, temperature: float = 0.0, default_model: str = "gemini-1.5-flash"):
        self.temperature = temperature
        self.model = os.getenv("GEMINI_MODEL", default_model)
        self._llm = None
        self._init_llm()

    def _init_llm(self):
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if api_key and api_key != "your_api_key":
            try:
                from langchain_google_genai import ChatGoogleGenerativeAI
                self._llm = ChatGoogleGenerativeAI(
                    model=self.model,
                    google_api_key=api_key,
                    temperature=self.temperature
                )
                logger.info(f"Initialized ChatGoogleGenerativeAI with model: {self.model}")
            except Exception as e:
                logger.warning(f"Could not initialize ChatGoogleGenerativeAI: {e}")
                self._llm = None
        else:
            self._llm = None

    @property
    def is_active(self) -> bool:
        if self._llm is None:
            self._init_llm()
        return self._llm is not None

    def invoke(self, *args, **kwargs):
        if self.is_active:
            try:
                return self._llm.invoke(*args, **kwargs)
            except Exception as e:
                logger.error(f"Live Gemini LLM invocation error: {e}")
                raise e
        # Raise clear error if live LLM required but not configured
        raise RuntimeError("GEMINI_API_KEY is not configured or live LLM is unreachable.")

    def with_structured_output(self, schema):
        if self.is_active:
            try:
                return self._llm.with_structured_output(schema)
            except Exception as e:
                logger.warning(f"with_structured_output initialization warning: {e}")
        # Return fallback wrapper
        return FallbackStructuredOutput(schema, self)

    def __getattr__(self, name):
        if self.is_active:
            return getattr(self._llm, name)
        raise AttributeError(f"SafeLLMProxy has no attribute {name} (LLM is inactive without GEMINI_API_KEY)")

class FallbackStructuredOutput:
    def __init__(self, schema, proxy):
        self.schema = schema
        self.proxy = proxy

    def invoke(self, prompt_input, *args, **kwargs):
        if self.proxy.is_active:
            try:
                real_structured = self.proxy._llm.with_structured_output(self.schema)
                return real_structured.invoke(prompt_input, *args, **kwargs)
            except Exception as e:
                logger.warning(f"Structured output failed on live LLM: {e}, using fallback extractor.")
        
        # Extract text from prompt input
        text = ""
        if isinstance(prompt_input, dict):
            text = prompt_input.get("text", "")
        elif hasattr(prompt_input, "to_string"):
            text = prompt_input.to_string()
        else:
            text = str(prompt_input)

        from app.services.llm_extractor import extract_sla_rule_based
        return extract_sla_rule_based(text)

# Central LLM instances
llm_extraction = SafeLLMProxy(temperature=0.0)
chat_llm = SafeLLMProxy(temperature=0.7)
