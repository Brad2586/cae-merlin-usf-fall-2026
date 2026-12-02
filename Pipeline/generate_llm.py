
from statistics import mode

from config.config import get_mode
from logger import log
import time
class GenerateLLM:
    def __init__(self, strict_model_llm, lenient_model_llm):
        self.strict_model_llm = strict_model_llm
        self.lenient_model_llm = lenient_model_llm


    def _get_active_model(self, mode=None):
        if mode is None:
            mode = get_mode()  # use current global mode
        if mode == "strict":
            return self.strict_model_llm
        return self.lenient_model_llm

    def generate_from_llm(self, prompt, max_new_tokens=150, mode=None):
        model = self._get_active_model(mode)

        # Use the requested mode for accurate logging.
        active_mode = mode if mode is not None else get_mode()

        start_time = time.perf_counter()

        try:
            result = model(
                prompt,
                max_tokens=max_new_tokens,
                temperature=0.0,
                echo=False
            )

            elapsed = time.perf_counter() - start_time

            if isinstance(result, dict):
                choices = result.get("choices") or []

                if choices:
                    text = choices[0].get("text", "")
                else:
                    text = ""

                usage = result.get("usage", {})
            else:
                text = str(result)
                usage = {}

            log(
                f"[LLM_OUTPUT] ({active_mode})",
                f"text={text} | usage={usage}",
                elapsed
            )

            return text

        except Exception as e:
            elapsed = time.perf_counter() - start_time

            log(
                "[LLM_ERROR]",
                f"LLM generation failed: {str(e)}",
                elapsed
            )

            raise