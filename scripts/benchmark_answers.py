"""Held-out multilingual questions. Never import these into generator code."""

import json
from collections import Counter
from contextlib import closing

from foundry.verification import Task

LANGUAGES = ("en", "hi", "hinglish")
QUESTIONS = {
    "addition": (
        "My purse held {a} coins. I received another {b}. How many do I have now?",
        "मेरे पास {a} सिक्के थे। {b} और मिले। अब मेरे पास कितने हैं?",
        "Mere paas {a} sikke the. Mujhe {b} aur mile. Ab mere paas kitne hain?",
    ),
    "multiplication": (
        "Each of {a} teams has {b} players. Count all players.",
        "{a} टीमों में हर टीम के {b} खिलाड़ी हैं। सभी खिलाड़ियों की संख्या बताइए।",
        "{a} teams mein har team ke {b} players hain. Sab milakar kitne players hue?",
    ),
    "geometry": (
        "How much floor area in square metres does a rectangular room measuring {b} m across and {a} m long have?",
        "एक आयताकार कमरे की चौड़ाई {b} और लंबाई {a} मीटर है। फर्श का क्षेत्रफल कितने वर्ग मीटर है?",
        "Ek rectangular room ki width {b} m aur length {a} m hai. Floor ka area kitne square metres hai?",
    ),
    "algebra": (
        "I multiplied a number by {a}, then added {b} and got {c}. Which number did I start with?",
        "मैंने एक संख्या को {a} से गुणा किया और {b} जोड़े तो {c} मिला। मूल संख्या कौन सी थी?",
        "Maine ek number ko {a} se guna kiya aur {b} jode toh {c} mila. Pehla number kya tha?",
    ),
    "motion": (
        "A swimmer covers {a} metres every second. How far in metres will she go in {b} seconds?",
        "तैराक हर सेकंड {a} मीटर तैरती है। {b} सेकंड में कितनी दूरी मीटर में तय करेगी?",
        "Swimmer har second {a} metre tairti hai. {b} seconds mein kitni doori metre mein tay karegi?",
    ),
    "inventory": (
        "Of the {a} seats on a bus, {b} are taken. How many are free?",
        "बस की {a} सीटों में से {b} भर गई हैं। कितनी खाली हैं?",
        "Bus ki {a} seats mein se {b} bhar gayi hain. Kitni khaali hain?",
    ),
}


def cases():
    for topic, prompts in QUESTIONS.items():
        for a, b, x in [(7, 3, 4), (9, 5, 2), (6, 2, 8)]:
            task = Task(topic, a, b, a * x + b if topic == "algebra" else None)
            for language, template in zip(LANGUAGES, prompts, strict=True):
                yield language, task, template.format(a=a, b=b, c=task.constant)


def measure(answer):
    results = {lang: Counter(total=0, correct=0, invalid=0) for lang in LANGUAGES}
    for lang, task, prompt in cases():
        value = answer(prompt).strip()
        results[lang]["total"] += 1
        results[lang]["correct"] += int(task.accepts(value))
        results[lang]["invalid"] += int(
            not (value.isascii() and value.isdigit() and len(value) <= 12 and str(int(value)) == value)
        )
    return results


def main():
    from foundry.providers import local_model
    from llama_cpp import Llama, LlamaGrammar

    manifest = local_model()
    if not manifest:
        raise RuntimeError("Run make local-model first")
    with closing(
        Llama(
            model_path=manifest["path"],
            n_ctx=2048,
            n_threads=2,
            n_gpu_layers=0,
            chat_format="chatml",
            verbose=False,
            seed=42,
        )
    ) as model:
        if model.cache is not None:
            raise RuntimeError("Model caches are forbidden")

        def answer(prompt, grammar=None):
            model.reset()
            result = model.create_chat_completion(
                messages=[
                    {
                        "role": "system",
                        "content": "Solve the problem. Reply with just the integer using digits 0-9, without units or explanation.",
                    },
                    {"role": "user", "content": prompt},
                ],
                grammar=grammar,
                temperature=0,
                max_tokens=16,
            )
            return result["choices"][0]["message"]["content"] or ""

        print("Exact answers", json.dumps({"model": manifest["model_ref"], "results": measure(answer)}))
        # The grammar knows only the verifier's output format, never the target value.
        grammar = LlamaGrammar.from_string('root ::= "0" | [1-9] ' + " ".join(["[0-9]?"] * 11), verbose=False)
        constrained = measure(lambda prompt: answer(prompt, grammar))
        print("Digit-constrained answers", json.dumps(constrained))
        if any(counts["invalid"] for counts in constrained.values()):
            raise RuntimeError("Integer decoding constraint failed")


if __name__ == "__main__":
    main()
