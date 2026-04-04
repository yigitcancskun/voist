import asyncio
import base64
import contextlib
import math
import struct
import uuid

import websockets


WS_URL = "ws://localhost:8000/ws/live-session"


def build_pcm_chunk(sample_rate: int = 16000, seconds: float = 0.5, frequency: float = 440.0) -> str:
    total_samples = int(sample_rate * seconds)
    samples = bytearray()
    for index in range(total_samples):
        amplitude = int(16000 * math.sin(2 * math.pi * frequency * (index / sample_rate)))
        samples.extend(struct.pack("<h", amplitude))
    return base64.b64encode(bytes(samples)).decode("ascii")


async def listen(socket: websockets.WebSocketClientProtocol) -> None:
    try:
        async for message in socket:
            print(f"[server] {message}")
    except websockets.ConnectionClosed:
        return


async def main() -> None:
    audio_b64 = build_pcm_chunk()
    call_id = f"sim_{uuid.uuid4().hex[:8]}"
    print(f"[client] call_id={call_id}")
    async with websockets.connect(WS_URL, max_size=2**22) as socket:
        listener = asyncio.create_task(listen(socket))
        await socket.send(f'{{"event":"session.start","metadata":{{"call_id":"{call_id}"}}}}')
        await asyncio.sleep(0.1)
        await socket.send(f'{{"event":"audio.chunk","payload":{{"data":"{audio_b64}"}}}}')
        await asyncio.sleep(0.1)
        await socket.send('{"event":"transcript.partial","payload":{"text":"Kredi kartim"}}')
        await asyncio.sleep(0.1)
        await socket.send('{"event":"transcript.partial","payload":{"text":"Kredi kartim calindi"}}')
        await asyncio.sleep(0.1)
        await socket.send(
            '{"event":"transcript.final","payload":{"text":"Kredi kartim calindi, acil iptal edin!"}}'
        )
        await asyncio.sleep(4.0)
        await socket.send('{"event":"session.end"}')
        await asyncio.sleep(6.0)
        listener.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await listener


if __name__ == "__main__":
    asyncio.run(main())
