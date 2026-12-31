"""One chat completion call to Sarvam AI. Reads SARVAM_API_KEY from the environment."""
import os
import sys

from sarvamai import SarvamAI

api_key = os.environ.get("SARVAM_API_KEY")
if not api_key:
    sys.exit("SARVAM_API_KEY is not set. Load .env first (see the command below the script).")

client = SarvamAI(api_subscription_key=api_key)
response = client.chat.completions(
    model="sarvam-105b-conversations",
    messages=[{"role": "user", "content": "Say hello in one short sentence."}],
    max_tokens=100,
)
print(response.choices[0].message.content)
