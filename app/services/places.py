"""Matches the place a user asked for with the way a job board writes it."""
import re

# Boards use either name for these cities.
CITY_NAMES = [{"bengaluru", "bangalore"}, {"gurugram", "gurgaon"}, {"mumbai", "bombay"}, {"chennai", "madras"}]
INDIAN_CITIES = {"bengaluru", "bangalore", "hyderabad", "pune", "chennai", "mumbai", "delhi", "new delhi", "noida", "gurugram",
                 "gurgaon", "kolkata", "bhubaneswar", "ahmedabad", "kochi", "indore", "jaipur", "coimbatore"}


def has_phrase(phrase: str, text: str) -> bool:
    """True when every word of the phrase is a whole word in the text, in any order."""
    words = set(re.findall(r"[\w+#]+", text.lower()))
    return bool(phrase.strip()) and set(re.findall(r"[\w+#]+", phrase.lower())) <= words


def is_in(text: str, places: list[str]) -> bool:
    wanted = {name for place in places for name in [place, *next((c for c in CITY_NAMES if place.lower() in c), [])]}
    return any(has_phrase(place, text) for place in wanted)
