
# Canonical capability required by this generated provider.
required_capability = "network"

import requests


def run(city):
    city = str(city).strip()

    if not city:
        return "[ERROR] No city provided"

    try:
        url = f"https://wttr.in/{city}?format=%C+%t"

        response = requests.get(
            url,
            timeout=10
        )

        if response.status_code != 200:
            return f"[ERROR] Weather unavailable for {city}"

        response.encoding = "utf-8"

        data = response.text.strip()

        if not data:
            return f"[ERROR] No weather data found for {city}"

        return f"{city.title()}: {data}"

    except Exception as e:
        return f"[ERROR] {str(e)}"