"""How settled are the GenAI semantic conventions? Ask the installed package."""
import warnings
from importlib.metadata import version
warnings.simplefilter("ignore")
import opentelemetry.semconv._incubating.attributes.gen_ai_attributes as g

print(f"opentelemetry-semantic-conventions {version('opentelemetry-semantic-conventions')}")
print("module: opentelemetry.semconv._incubating.attributes.gen_ai_attributes   (_incubating = not stable)")
src = open(g.__file__).read()
i = src.find('GEN_AI_OPERATION_NAME: Final'); j = src.find('Deprecated', i); note = " ".join(src[j:src.find('"""', j)].split())
print("note on gen_ai.operation.name:", note[:140])
print("\nrenamed in recent versions (old names still ship, flagged deprecated):")
for old, new in [("gen_ai.system", "gen_ai.provider.name"), ("gen_ai.usage.prompt_tokens", "gen_ai.usage.input_tokens"),
                 ("gen_ai.usage.completion_tokens", "gen_ai.usage.output_tokens"), ("gen_ai.prompt / gen_ai.completion", "gen_ai.input.messages / gen_ai.output.messages")]:
    print(f"  {old:<36} ->  {new}")
