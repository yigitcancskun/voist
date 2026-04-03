from dataclasses import dataclass


@dataclass(slots=True)
class SynthesizedUtterance:
    text: str
    route: str


class TTSSimulator:
    async def synthesize(self, text: str, route: str) -> SynthesizedUtterance:
        return SynthesizedUtterance(text=text, route=route)

