from typing import Literal, NamedTuple


class Voice(NamedTuple):
    gender: Literal["female", "male"]
    smallest: str
    sarvam: str


# Zuri's own voice names, and who speaks them at each speech service. All of them speak English and Hindi.
VOICES = {
    "priya": Voice("female", "meher", "priya"),
    "ishita": Voice("female", "rhea", "ishita"),
    "ritu": Voice("female", "mishka", "ritu"),
    "kavya": Voice("female", "zariya", "kavya"),
    "shubh": Voice("male", "ahan", "shubh"),
    "aditya": Voice("male", "vyom", "aditya"),
    "rahul": Voice("male", "aviraj", "rahul"),
    "kabir": Voice("male", "reyansh", "kabir"),
}
