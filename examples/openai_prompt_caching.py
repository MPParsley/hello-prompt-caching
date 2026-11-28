from openai import OpenAI

client = OpenAI()

# Prompt caching vereist een minimumlengte (minstens 1.024 tokens bij OpenAI)
statische_context = "Dit is een vaste achtergrondtekst over prompt caching. " * 250


def vraag_met_cache(vraag: str):
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            # 1. Zet statische tekst ALTIJD helemaal bovenaan
            {"role": "system", "content": statische_context},
            # 2. Zet de variabele vraag onderaan
            {"role": "user", "content": vraag},
        ],
        # Optioneel: dezelfde sleutel voor dezelfde prefix vergroot de kans op een cache hit
        prompt_cache_key="hello-prompt-caching",
    )

    details = response.usage.prompt_tokens_details
    gecached = getattr(details, "cached_tokens", 0)
    print(f"Vraag: '{vraag}'")
    print(f"Totaal input tokens: {response.usage.prompt_tokens} | Gecached: {gecached}\n")


# Eerste aanroep: vult de cache (gecached = 0, tenzij je het script net al draaide)
vraag_met_cache("Zeg kort: Hello World!")

# Tweede aanroep (binnen ~5 min): hergebruikt de cache (gecached > 0, in stappen van 128)
vraag_met_cache("Zeg opnieuw: Hello World, maar dan enthousiast!")
