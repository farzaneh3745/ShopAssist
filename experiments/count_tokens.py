from google.genai import types
from src.assistant.llm import client, MODEL, TRANSLATOR_PROMPT, WRITER_PROMPT

def count(prompt, text):
    config = types.GenerateContentConfig(
        system_instruction=prompt,
        thinking_config=types.ThinkingConfig(thinking_level="low"),
    )
    response = client.models.generate_content(model=MODEL, contents=text, config=config)
    usage = response.usage_metadata
    print("  input:   ", usage.prompt_token_count)
    print("  output:  ", usage.candidates_token_count)
    print("  thinking:", usage.thoughts_token_count or 0)


print("Translator:")
count(TRANSLATOR_PROMPT, "Please cancel my order (order 15bed8e2fec7fdbadb186b57c46c92f2)")

print("Writer:")
count(WRITER_PROMPT, "This order has not shipped yet, so it can be cancelled.")